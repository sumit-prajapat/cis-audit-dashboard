"""
Two-factor sign-in with an authenticator app (TOTP, RFC 6238) and recovery codes.

The app's key is encrypted in the database, because the server needs to read it back.
Recovery codes are only ever compared, so they are stored as hashes.
"""
import base64
import hashlib
import logging
import secrets
import time
from datetime import datetime
from typing import List, Optional

import pyotp
import segno
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy.orm import Session

from config_env import PREVIOUS_SECRET_KEY, SECRET_KEY
from models import RecoveryCode, User

logger = logging.getLogger(__name__)

ISSUER = "CIS Audit"
STEP_SECONDS = 30
RECOVERY_CODE_COUNT = 10
RECOVERY_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # without characters that look alike


def _cipher(secret_key: str) -> Fernet:
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(b"two-factor:" + secret_key.encode()).digest()))


def _encrypt(value: str) -> str:
    return _cipher(SECRET_KEY).encrypt(value.encode()).decode()


def _read_key(user: User) -> Optional[str]:
    """The app's key. Moves it to the current SECRET_KEY when it was saved under the previous one."""
    for secret_key in filter(None, (SECRET_KEY, PREVIOUS_SECRET_KEY)):
        try:
            key = _cipher(secret_key).decrypt(user.totp_secret.encode()).decode()
        except InvalidToken:
            continue
        if secret_key != SECRET_KEY:
            user.totp_secret = _encrypt(key)
        return key
    logger.error(
        "Cannot read the two-factor key of user %s. SECRET_KEY was replaced without setting "
        "PREVIOUS_SECRET_KEY. Only recovery codes work for this account.", user.id,
    )
    return None


def _normalize(code: str) -> str:
    return "".join(char for char in code.lower() if char.isalnum())


def _hash(code: str) -> str:
    return hashlib.sha256(_normalize(code).encode()).hexdigest()


def begin_setup(user: User) -> dict:
    """Create a key for the app. It has no effect until enable() has seen a code made with it."""
    key = pyotp.random_base32()
    user.totp_secret = _encrypt(key)
    user.totp_last_step = None
    uri = pyotp.TOTP(key).provisioning_uri(name=user.email, issuer_name=ISSUER)
    return {"secret": key, "qr_code": segno.make(uri, error="m").svg_data_uri(scale=5, border=4, light="#fff")}


def _check_app_code(user: User, code: str) -> bool:
    """Accept the current code and its neighbors, for clocks that are a little off. Each works once."""
    key = _read_key(user)
    if not key:
        return False
    totp = pyotp.TOTP(key)
    now = int(time.time()) // STEP_SECONDS
    for step in (now, now - 1, now + 1):
        if secrets.compare_digest(totp.generate_otp(step), code):
            if user.totp_last_step is not None and step <= user.totp_last_step:
                return False
            user.totp_last_step = step
            return True
    return False


def check_code(db: Session, user: User, code: str) -> Optional[str]:
    """
    Return "app" or "recovery" when the code is right, else None. A right code is used up.
    Call it with the user's row locked (see AuthService.lock_user), or one code could work twice.
    """
    code = _normalize(code)
    if not user.totp_secret or not code:
        return None
    if len(code) == 6 and code.isascii() and code.isdigit():
        return "app" if _check_app_code(user, code) else None
    used = (
        db.query(RecoveryCode)
        .filter(RecoveryCode.user_id == user.id, RecoveryCode.code_hash == _hash(code), RecoveryCode.used_at.is_(None))
        .update({"used_at": datetime.utcnow()}, synchronize_session=False)
    )
    return "recovery" if used else None


def enable(db: Session, user: User, code: str) -> Optional[List[str]]:
    """Switch two-factor on when the app shows the right code. Returns the recovery codes."""
    code = _normalize(code)
    if not user.totp_secret or not _check_app_code(user, code):
        return None
    user.totp_enabled_at = datetime.utcnow()
    return replace_recovery_codes(db, user)


def disable(db: Session, user: User) -> None:
    user.totp_secret = user.totp_enabled_at = user.totp_last_step = None
    db.query(RecoveryCode).filter(RecoveryCode.user_id == user.id).delete(synchronize_session=False)


def replace_recovery_codes(db: Session, user: User) -> List[str]:
    db.query(RecoveryCode).filter(RecoveryCode.user_id == user.id).delete(synchronize_session=False)
    codes = [
        "-".join("".join(secrets.choice(RECOVERY_ALPHABET) for _ in range(4)) for _ in range(4))
        for _ in range(RECOVERY_CODE_COUNT)
    ]
    db.add_all(RecoveryCode(user_id=user.id, code_hash=_hash(code)) for code in codes)
    return codes


def recovery_codes_left(db: Session, user: User) -> int:
    return db.query(RecoveryCode).filter(RecoveryCode.user_id == user.id, RecoveryCode.used_at.is_(None)).count()

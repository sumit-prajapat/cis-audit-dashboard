"""Authentication routes for CIS Audit Dashboard."""
from __future__ import annotations

import logging
import os
import re
import secrets
from datetime import datetime, timedelta
from typing import Optional, Union

from fastapi import APIRouter, BackgroundTasks, Body, Depends, Form, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from config_env import FRONTEND_URL, IS_DEV
from database import get_db
from middleware.rate_limiter import client_ip, enforce_rate_limit
from models import (
    AuditLog,
    AuthSession,
    EmailVerificationToken,
    Organization,
    PasswordResetToken,
    User,
    OrgMember,
)
from services.auth_service import LOCKOUT_MINUTES, MAX_FAILED_LOGIN_ATTEMPTS, AuthService
from services import two_factor_service
from services.email_service import send_password_reset_email, send_security_notice, send_verification_email

logger = logging.getLogger(__name__)

router = APIRouter()

# For Vercel deployment on same domain, use standard cookie settings
SECURE_COOKIES = os.getenv("COOKIE_SECURE", "true").lower() in {"1", "true", "yes"}
COOKIE_SAMESITE = os.getenv("COOKIE_SAMESITE", "lax")  # "lax" for same-origin, "none" for cross-origin
REFRESH_TOKEN_COOKIE = "refresh_token"
CSRF_COOKIE = "csrf_token"
REMEMBER_ME_REFRESH_DAYS = int(os.getenv("REMEMBER_ME_REFRESH_DAYS", "30"))
REFRESH_TOKEN_EXPIRE_DAYS = int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "7"))
VERIFICATION_REQUIRED = os.getenv("EMAIL_VERIFICATION_REQUIRED", "false").lower() in {"1", "true", "yes"}

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")
oauth2_scheme_optional = OAuth2PasswordBearer(tokenUrl="/auth/login", auto_error=False)

ROLE_ALIASES = {
    "viewer": "read_only",
    "read-only": "read_only",
    "readonly": "read_only",
}


def get_password_hash(password: str) -> str:
    return AuthService.hash_password(password)


def verify_password(plain: str, hashed: str) -> bool:
    return AuthService.verify_password(plain, hashed)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    return AuthService.create_access_token(data, expires_delta=expires_delta)


def create_refresh_token(data: dict, remember_me: bool = False, expires_delta: Optional[timedelta] = None) -> str:
    return AuthService.create_refresh_token(data, remember_me=remember_me, expires_delta=expires_delta)


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(max_length=200)
    full_name: Optional[str] = Field(default=None, max_length=120)
    org_name: Optional[str] = Field(default=None, max_length=120)
    remember_me: bool = False


class RefreshRequest(BaseModel):
    refresh_token: Optional[str] = None


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirmRequest(BaseModel):
    token: str
    password: str


class EmailVerificationRequest(BaseModel):
    token: str


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(max_length=200)
    new_password: str = Field(max_length=200)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: Optional[str] = None
    token_type: str = "bearer"
    user_id: str
    email: str
    full_name: Optional[str]
    org_id: str
    org_name: str
    role: str
    plan: str
    session_id: str
    csrf_token: str
    email_verified: bool = False
    remember_me: bool = False


class TwoFactorChallenge(BaseModel):
    """The password was right. Send `challenge` and a code to /auth/login/two-factor."""
    two_factor_required: bool = True
    challenge: str


class TwoFactorLoginRequest(BaseModel):
    challenge: str = Field(max_length=2000)
    code: str = Field(max_length=40)


class TwoFactorPasswordRequest(BaseModel):
    password: str = Field(max_length=200)


class TwoFactorCodeRequest(BaseModel):
    code: str = Field(max_length=40)


class TwoFactorConfirmRequest(TwoFactorPasswordRequest, TwoFactorCodeRequest):
    pass


class SessionOut(BaseModel):
    session_id: str
    created_at: Optional[str]
    last_used_at: Optional[str]
    expires_at: Optional[str]
    remember_me: bool
    user_agent: Optional[str] = None
    ip_address: Optional[str] = None
    revoked: bool
    current: bool = False


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug[:50] if slug else "org"


def _unique_slug(base: str, db: Session) -> str:
    slug = base
    while db.query(Organization).filter(Organization.slug == slug).first():
        slug = f"{base}-{secrets.token_hex(3)}"
    return slug


def _normalize_role(role: Optional[str]) -> str:
    if not role:
        return "read_only"
    role = role.strip().lower()
    return ROLE_ALIASES.get(role, role)


def _client_info(request: Request) -> tuple[Optional[str], Optional[str]]:
    return client_ip(request), (request.headers.get("user-agent") or "")[:500]


def _audit(
    db: Session,
    *,
    action: str,
    resource_type: str,
    org_id: Optional[str],
    user_id: Optional[str] = None,
    resource_id: Optional[str] = None,
    status: str = "success",
    error_message: Optional[str] = None,
    request: Optional[Request] = None,
    details: Optional[dict] = None,
) -> None:
    """Add a line to the activity log. `details` holds names, because what they belong to may be deleted later."""
    ip_address, user_agent = _client_info(request) if request else (None, None)
    if org_id:
        db.add(
            AuditLog(
                org_id=org_id,
                user_id=user_id,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                ip_address=ip_address,
                user_agent=user_agent,
                status=status,
                error_message=error_message,
                new_values=details,
            )
        )


def _set_auth_cookies(response: Response, refresh_token: str, csrf_token: str, remember_me: bool = False) -> None:
    # Without "Keep me signed in", the cookies end when the browser closes.
    max_age = 60 * 60 * 24 * REMEMBER_ME_REFRESH_DAYS if remember_me else None
    response.set_cookie(
        REFRESH_TOKEN_COOKIE,
        refresh_token,
        httponly=True,
        secure=SECURE_COOKIES,
        samesite=COOKIE_SAMESITE,
        path="/auth",
        max_age=max_age,
    )
    response.set_cookie(
        CSRF_COOKIE,
        csrf_token,
        httponly=False,
        secure=SECURE_COOKIES,
        samesite=COOKIE_SAMESITE,
        path="/",
        max_age=max_age,
    )


def _refresh_token_for_body(request: Request, refresh_token: str) -> Optional[str]:
    """
    The website keeps its refresh token in a cookie that scripts cannot read, and says so with this
    header. Repeating the token in the answer would hand it to scripts after all.
    """
    return None if request.headers.get("X-Session-Cookie") else refresh_token


def _clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(REFRESH_TOKEN_COOKIE, path="/auth")
    response.delete_cookie(CSRF_COOKIE, path="/")


def _token_response(
    *,
    user: User,
    org: Organization,
    access_token: str,
    refresh_token: str,
    csrf_token: str,
    session_id: str,
    remember_me: bool,
    request: Request,
    response: Response,
) -> TokenResponse:
    _set_auth_cookies(response, refresh_token, csrf_token, remember_me=remember_me)
    return TokenResponse(
        access_token=access_token,
        refresh_token=_refresh_token_for_body(request, refresh_token),
        user_id=str(user.id),
        email=user.email,
        full_name=user.full_name,
        org_id=str(org.id),
        org_name=org.name,
        role=_normalize_role(user.role),
        plan=org.plan,
        session_id=session_id,
        csrf_token=csrf_token,
        email_verified=bool(user.email_verified),
        remember_me=remember_me,
    )


def _issue_session_tokens(
    db: Session,
    user: User,
    remember_me: bool,
    request: Optional[Request] = None,
) -> tuple[AuthSession, str, str, str]:
    ip_address, user_agent = _client_info(request) if request else (None, None)
    session, access_token, refresh_token, csrf_token = AuthService.create_auth_session(
        db,
        user,
        remember_me=remember_me,
        ip_address=ip_address,
        user_agent=user_agent,
    )
    return session, access_token, refresh_token, csrf_token


def _reject_if_locked(user: User) -> None:
    if user.locked_until and user.locked_until > datetime.utcnow():
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is locked due to too many failed login attempts. Please try again later.")
    if user.locked_until:  # the lock has expired, so start counting again
        user.failed_login_attempts = 0
        user.locked_until = None


def _record_failed_attempt(db: Session, user: User, request: Request, reason: str) -> None:
    user.failed_login_attempts = (user.failed_login_attempts or 0) + 1
    if user.failed_login_attempts >= MAX_FAILED_LOGIN_ATTEMPTS:
        user.locked_until = datetime.utcnow() + timedelta(minutes=LOCKOUT_MINUTES)
    _audit(db, action="auth.login_failed", resource_type="user", org_id=user.org_id, user_id=user.id, request=request, status="failure", error_message=reason)
    db.commit()


def check_password(db: Session, user: User, password: str, request: Request, error: str = "Invalid email or password") -> None:
    """Check the password of someone signing in. Too many wrong ones lock the account."""
    _reject_if_locked(user)
    if not AuthService.verify_password(password, user.hashed_password):
        _record_failed_attempt(db, user, request, "Invalid password")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=error)


def check_two_factor(db: Session, user: User, code: str, request: Request, background_tasks: BackgroundTasks) -> None:
    """
    Check the code of someone signing in. The caller holds the lock on the user's row.
    Wrong codes count together with wrong passwords, and a right password alone does not reset
    the count. Otherwise someone who knows the password could keep guessing codes.
    """
    _reject_if_locked(user)
    used = two_factor_service.check_code(db, user, code)
    if not used:
        _record_failed_attempt(db, user, request, "Invalid two-factor code")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="That code is not right. Codes change every 30 seconds and work once.")
    if used == "recovery":
        left = two_factor_service.recovery_codes_left(db, user)
        _audit(db, action="auth.recovery_code_used", resource_type="user", org_id=user.org_id, user_id=user.id, request=request)
        background_tasks.add_task(send_security_notice, user.email, "A recovery code was used", f"Someone signed in to your account with a recovery code. You have {left} left.")


def _complete_login(db: Session, user: User, org: Organization, remember_me: bool, request: Request, response: Response) -> TokenResponse:
    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = datetime.utcnow()
    session, access_token, refresh_token, csrf_token = _issue_session_tokens(db, user, remember_me, request)
    _audit(db, action="auth.login", resource_type="user", org_id=org.id, user_id=user.id, request=request)
    db.commit()
    return _token_response(
        user=user,
        org=org,
        access_token=access_token,
        refresh_token=refresh_token,
        csrf_token=csrf_token,
        session_id=session.session_id,
        remember_me=remember_me,
        request=request,
        response=response,
    )


def _issued_before_password_change(payload: dict, user: User) -> bool:
    if not user.password_changed_at or not payload.get("iat"):
        return False
    return datetime.utcfromtimestamp(payload["iat"]) + timedelta(seconds=1) < user.password_changed_at


def _decode_access_token(token: str, db: Session) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired token",
        headers={"WWW-Authenticate": "Bearer"},
    )

    payload = AuthService.decode_token(token)
    if not payload or payload.get("type") != "access":
        raise credentials_exception

    user_id = payload.get("sub")
    session_id = payload.get("sid")
    token_jti = payload.get("jti")
    if not user_id or not session_id or not token_jti:
        raise credentials_exception

    if AuthService.is_token_blacklisted(db, token_jti):
        raise credentials_exception

    user = db.query(User).filter(User.id == user_id).first()
    if not user or not user.is_active:
        raise credentials_exception

    session = db.query(AuthSession).filter(AuthSession.session_id == session_id).first()
    if not session or session.revoked_at or session.expires_at < datetime.utcnow():
        raise credentials_exception

    if session.user_id != user.id:
        raise credentials_exception

    if _issued_before_password_change(payload, user):
        raise credentials_exception

    return user


def requires_two_factor(org: Optional[Organization]) -> bool:
    return bool(org and (org.settings or {}).get("require_two_factor"))


def _require_org(user: User) -> User:
    """Every tenant query filters on org_id, so a user without one must not get through."""
    if not user.org_id:
        raise HTTPException(status_code=403, detail="You are not a member of an organization")
    return user


def get_account_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Whoever is signed in. Only for endpoints about the person's own account."""
    return _require_org(_decode_access_token(token, db))


def _require_two_factor_setup(user: User) -> User:
    if requires_two_factor(user.org) and not user.two_factor_enabled:
        raise HTTPException(status_code=403, detail="Your organization requires two-factor sign-in. Turn it on to continue.")
    return user


def get_current_user(current_user: User = Depends(get_account_user)) -> User:
    """Whoever is signed in, once they meet the sign-in rules of their organization."""
    return _require_two_factor_setup(current_user)


def get_scan_submitter(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Accept a scanner token or a normal session, for uploading scans only."""
    payload = AuthService.decode_token(token)
    if payload and payload.get("type") == "scanner":
        user = db.query(User).filter(User.id == payload.get("sub")).first()
        issued_at = datetime.utcfromtimestamp(payload["iat"])
        if (
            not user
            or not user.is_active
            or str(user.org_id) != payload.get("org_id")
            or (user.password_changed_at and issued_at + timedelta(seconds=1) < user.password_changed_at)
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="This scanner token is no longer valid. Create a new one on the Scan a device page.",
                headers={"WWW-Authenticate": "Bearer"},
            )
    else:
        user = _require_two_factor_setup(_require_org(_decode_access_token(token, db)))

    if _normalize_role(user.role) == "read_only":
        raise HTTPException(status_code=403, detail="Your role is read-only and cannot upload scans")
    return user


def _extract_refresh_token(request: Request, body: Optional[RefreshRequest]) -> Optional[str]:
    if body and body.refresh_token:
        return body.refresh_token
    return request.cookies.get(REFRESH_TOKEN_COOKIE)


@router.post("/register", response_model=TokenResponse)
def register(
    body: RegisterRequest,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    enforce_rate_limit(request, "register", limit=10, window_seconds=3600)

    if AuthService.find_user_by_email(db, body.email):
        raise HTTPException(status_code=400, detail="Email already registered")

    is_valid, message = AuthService.validate_password_strength(body.password)
    if not is_valid:
        raise HTTPException(status_code=400, detail=message)

    org_name = (body.org_name or "").strip() or body.email.split("@")[0].replace(".", " ").title()[:120]

    # Two customers may share a name. Only the slug has to be unique.
    org = Organization(name=org_name, slug=_unique_slug(_slugify(org_name), db), plan="free", device_limit=1)
    db.add(org)
    db.flush()

    user = User(
        email=body.email.lower(),
        hashed_password=AuthService.hash_password(body.password),
        full_name=body.full_name,
        org_id=org.id,
        role="owner",
        email_verified=not VERIFICATION_REQUIRED,
        email_verified_at=datetime.utcnow() if not VERIFICATION_REQUIRED else None,
        password_changed_at=datetime.utcnow(),
    )
    db.add(user)
    db.flush()

    db.add(OrgMember(org_id=org.id, user_id=user.id, role="owner"))

    if VERIFICATION_REQUIRED:
        verification_token = AuthService.create_email_verification_token(db, user)
        background_tasks.add_task(send_verification_email, user.email, verification_token, user.full_name)
    _audit(db, action="auth.register", resource_type="user", org_id=org.id, user_id=user.id, request=request)

    session, access_token, refresh_token, csrf_token = _issue_session_tokens(db, user, body.remember_me, request)

    db.commit()
    db.refresh(user)

    return _token_response(
        user=user,
        org=org,
        access_token=access_token,
        refresh_token=refresh_token,
        csrf_token=csrf_token,
        session_id=session.session_id,
        remember_me=body.remember_me,
        request=request,
        response=response,
    )


@router.post("/login", response_model=Union[TokenResponse, TwoFactorChallenge])
def login(
    request: Request,
    response: Response,
    username: str = Form(..., max_length=255),
    password: str = Form(..., max_length=200),
    remember_me: bool = Form(False),
    db: Session = Depends(get_db),
):
    enforce_rate_limit(request, "login", limit=10, subject=username)
    enforce_rate_limit(request, "login-ip", limit=100)

    user = AuthService.find_user_by_email(db, username)
    if not user:
        AuthService.burn_password_check(password)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    check_password(db, user, password, request)

    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is disabled")

    if not user.org_id:
        raise HTTPException(status_code=403, detail="You are no longer a member of an organization. Ask an admin for a new invite.")

    org = db.query(Organization).filter(Organization.id == user.org_id).first()
    if not org:
        raise HTTPException(status_code=500, detail="Organization not found")

    if user.two_factor_enabled:
        db.commit()
        return TwoFactorChallenge(challenge=AuthService.create_two_factor_challenge(user, remember_me))
    return _complete_login(db, user, org, remember_me, request, response)


@router.post("/login/two-factor", response_model=TokenResponse)
def login_two_factor(
    body: TwoFactorLoginRequest,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """Second step of signing in, for accounts with two-factor."""
    enforce_rate_limit(request, "login-ip", limit=100)
    expired = HTTPException(status_code=410, detail="That took too long. Enter your password again.")

    payload = AuthService.decode_token(body.challenge)
    if not payload or payload.get("type") != "two_factor" or AuthService.is_token_blacklisted(db, payload.get("jti")):
        raise expired
    user = AuthService.lock_user(db, payload["sub"])
    if not user or not user.two_factor_enabled or _issued_before_password_change(payload, user):
        raise expired
    org = db.query(Organization).filter(Organization.id == user.org_id).first()
    if not user.is_active or not org:
        raise HTTPException(status_code=403, detail="Account is disabled")

    check_two_factor(db, user, body.code, request, background_tasks)
    AuthService.blacklist_token(db, payload["jti"], "two_factor", datetime.utcfromtimestamp(payload["exp"]), "used")
    return _complete_login(db, user, org, bool(payload.get("remember_me")), request, response)


@router.post("/refresh", response_model=TokenResponse)
def refresh_access_token(
    request: Request,
    response: Response,
    body: Optional[RefreshRequest] = Body(default=None),
    db: Session = Depends(get_db),
):
    refresh_token = _extract_refresh_token(request, body)
    if not refresh_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing refresh token")

    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired refresh token",
        headers={"WWW-Authenticate": "Bearer"},
    )

    payload = AuthService.decode_token(refresh_token)
    if not payload or payload.get("type") != "refresh":
        raise credentials_exception

    refresh_jti = payload.get("jti")
    session_id = payload.get("sid")
    user_id = payload.get("sub")
    if not refresh_jti or not session_id or not user_id:
        raise credentials_exception

    # Locked, so that two requests with the same token are handled one after the other
    session = db.query(AuthSession).filter(AuthSession.session_id == session_id).with_for_update().first()
    if not session or session.revoked_at or session.expires_at < datetime.utcnow():
        raise credentials_exception
    state = AuthService.refresh_token_state(db, session, refresh_jti)
    if state == "reused":
        AuthService.revoke_session(db, session, reason="refresh_token_reused")
        _audit(db, action="auth.session_revoked", resource_type="session", org_id=session.org_id, user_id=session.user_id, resource_id=session.session_id, status="failure", error_message="An old refresh token was used again", request=request)
        db.commit()
    if state not in ("current", "just_replaced"):
        raise credentials_exception

    user = db.query(User).filter(User.id == user_id).first()
    if not user or not user.is_active or str(user.id) != str(session.user_id):
        raise credentials_exception

    org = db.query(Organization).filter(Organization.id == user.org_id).first()
    if not org:
        raise HTTPException(status_code=500, detail="Organization not found")

    access_token, new_refresh_token, csrf_token = AuthService.rotate_refresh_session(db, session, keep_refresh_token=state == "just_replaced")
    if state == "current":
        AuthService.blacklist_token(db, refresh_jti, "refresh", session.expires_at, "rotated")
    db.commit()
    _set_auth_cookies(response, new_refresh_token, csrf_token, remember_me=session.remember_me)

    return TokenResponse(
        access_token=access_token,
        refresh_token=_refresh_token_for_body(request, new_refresh_token),
        user_id=str(user.id),
        email=user.email,
        full_name=user.full_name,
        org_id=str(org.id),
        org_name=org.name,
        role=_normalize_role(user.role),
        plan=org.plan,
        session_id=session.session_id,
        csrf_token=csrf_token,
        email_verified=bool(user.email_verified),
        remember_me=session.remember_me,
    )


def get_optional_current_user(
    token: Optional[str] = Depends(oauth2_scheme_optional),
    db: Session = Depends(get_db),
) -> Optional[User]:
    if not token:
        return None
    try:
        return _decode_access_token(token, db)
    except HTTPException:
        return None


@router.post("/scanner-token")
def create_scanner_token(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Issue a short-lived token that can upload scans and do nothing else."""
    if _normalize_role(current_user.role) == "read_only":
        raise HTTPException(status_code=403, detail="Your role is read-only and cannot upload scans")
    token, expires_at = AuthService.create_scanner_token(current_user)
    _audit(db, action="auth.scanner_token_created", resource_type="user", org_id=current_user.org_id, user_id=current_user.id, request=request)
    db.commit()
    return {"token": token, "expires_at": expires_at.isoformat()}


@router.post("/change-password")
def change_password(
    body: ChangePasswordRequest,
    request: Request,
    response: Response,
    token: str = Depends(oauth2_scheme),
    current_user: User = Depends(get_account_user),
    db: Session = Depends(get_db),
):
    """Change the password, keep this session, and sign out every other one."""
    enforce_rate_limit(request, "change-password", limit=10, subject=str(current_user.id))
    if not AuthService.verify_password(body.current_password, current_user.hashed_password):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    is_valid, message = AuthService.validate_password_strength(body.new_password)
    if not is_valid:
        raise HTTPException(status_code=400, detail=message)
    if body.new_password == body.current_password:
        raise HTTPException(status_code=400, detail="Choose a password you are not already using")

    payload = AuthService.decode_token(token)
    session = db.query(AuthSession).filter(AuthSession.session_id == payload["sid"]).first()

    current_user.hashed_password = AuthService.hash_password(body.new_password)
    current_user.password_changed_at = datetime.utcnow()
    AuthService.revoke_user_sessions(db, current_user.id, "password_changed", keep_session_id=session.session_id)
    _audit(db, action="auth.password_changed", resource_type="user", org_id=current_user.org_id, user_id=current_user.id, request=request)

    # Tokens issued before the change stop working, so this session needs fresh ones.
    access_token, refresh_token, csrf_token = AuthService.rotate_refresh_session(db, session)
    db.commit()
    _set_auth_cookies(response, refresh_token, csrf_token, remember_me=session.remember_me)
    return {
        "message": "Password changed. Other devices have been signed out.",
        "access_token": access_token,
        "refresh_token": _refresh_token_for_body(request, refresh_token),
        "csrf_token": csrf_token,
    }


# ── Two-factor ───────────────────────────────────────────
def _confirm_password(request: Request, user: User, password: str) -> None:
    """Ask for the password again, so that an unlocked computer is not enough to change sign-in."""
    enforce_rate_limit(request, "two-factor", limit=10, subject=str(user.id))
    if not AuthService.verify_password(password, user.hashed_password):
        raise HTTPException(status_code=400, detail="Password is incorrect")


def _confirm_password_and_code(request: Request, db: Session, user: User, body: TwoFactorConfirmRequest) -> User:
    _confirm_password(request, user, body.password)
    user = AuthService.lock_user(db, user.id)
    if not user.two_factor_enabled:
        raise HTTPException(status_code=400, detail="Two-factor sign-in is off")
    if not two_factor_service.check_code(db, user, body.code):
        raise HTTPException(status_code=400, detail="That code is not right. Codes change every 30 seconds and work once.")
    return user


@router.get("/two-factor")
def two_factor_status(current_user: User = Depends(get_account_user), db: Session = Depends(get_db)):
    return {
        "enabled": current_user.two_factor_enabled,
        "enabled_at": current_user.totp_enabled_at.isoformat() if current_user.totp_enabled_at else None,
        "recovery_codes_left": two_factor_service.recovery_codes_left(db, current_user),
        "required": requires_two_factor(current_user.org),
    }


@router.post("/two-factor/setup")
def set_up_two_factor(
    body: TwoFactorPasswordRequest,
    request: Request,
    current_user: User = Depends(get_account_user),
    db: Session = Depends(get_db),
):
    """Return a key for the authenticator app. Nothing changes until /two-factor/enable."""
    _confirm_password(request, current_user, body.password)
    user = AuthService.lock_user(db, current_user.id)
    if user.two_factor_enabled:
        raise HTTPException(status_code=400, detail="Two-factor sign-in is already on")
    setup = two_factor_service.begin_setup(user)
    db.commit()
    return setup


@router.post("/two-factor/enable")
def enable_two_factor(
    body: TwoFactorCodeRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    token: str = Depends(oauth2_scheme),
    current_user: User = Depends(get_account_user),
    db: Session = Depends(get_db),
):
    """Switch two-factor on and sign out other devices, which were signed in without it."""
    enforce_rate_limit(request, "two-factor", limit=10, subject=str(current_user.id))
    user = AuthService.lock_user(db, current_user.id)
    if user.two_factor_enabled:
        raise HTTPException(status_code=400, detail="Two-factor sign-in is already on")
    codes = two_factor_service.enable(db, user, body.code)
    if not codes:
        raise HTTPException(status_code=400, detail="That code is not right. Check that the time on your phone is set automatically.")
    AuthService.revoke_user_sessions(db, user.id, "two_factor_enabled", keep_session_id=AuthService.decode_token(token)["sid"])
    _audit(db, action="auth.two_factor_enabled", resource_type="user", org_id=user.org_id, user_id=user.id, request=request)
    db.commit()
    background_tasks.add_task(send_security_notice, user.email, "Two-factor sign-in is on", "Signing in to your account now needs a code from your authenticator app.")
    return {"recovery_codes": codes}


@router.post("/two-factor/recovery-codes")
def replace_recovery_codes(
    body: TwoFactorConfirmRequest,
    request: Request,
    current_user: User = Depends(get_account_user),
    db: Session = Depends(get_db),
):
    user = _confirm_password_and_code(request, db, current_user, body)
    codes = two_factor_service.replace_recovery_codes(db, user)
    _audit(db, action="auth.recovery_codes_replaced", resource_type="user", org_id=user.org_id, user_id=user.id, request=request)
    db.commit()
    return {"recovery_codes": codes}


@router.post("/two-factor/disable")
def disable_two_factor(
    body: TwoFactorConfirmRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_account_user),
    db: Session = Depends(get_db),
):
    if requires_two_factor(current_user.org):
        raise HTTPException(status_code=403, detail="Your organization requires two-factor sign-in, so it cannot be turned off")
    user = _confirm_password_and_code(request, db, current_user, body)
    two_factor_service.disable(db, user)
    _audit(db, action="auth.two_factor_disabled", resource_type="user", org_id=user.org_id, user_id=user.id, request=request)
    db.commit()
    background_tasks.add_task(send_security_notice, user.email, "Two-factor sign-in is off", "Your account now opens with only your password.")
    return {"message": "Two-factor sign-in is off"}


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    body: Optional[RefreshRequest] = Body(default=None),
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    refresh_token = _extract_refresh_token(request, body)
    session = None
    if refresh_token:
        payload = AuthService.decode_token(refresh_token)
        if payload and payload.get("sid"):
            session = db.query(AuthSession).filter(AuthSession.session_id == payload["sid"]).first()

    if current_user and current_user.org_id:
        _audit(db, action="auth.logout", resource_type="user", org_id=current_user.org_id, user_id=current_user.id, request=request)

    if session and not session.revoked_at:
        AuthService.revoke_session(db, session, reason="logout")

    access_token = None
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        access_token = auth_header.split(" ", 1)[1]
        access_payload = AuthService.decode_token(access_token)
        if access_payload and access_payload.get("jti"):
            AuthService.blacklist_token(db, access_payload["jti"], "access", datetime.utcfromtimestamp(access_payload["exp"]), "logout")

    db.commit()
    _clear_auth_cookies(response)
    return {"message": "Logged out"}


@router.get("/me")
def get_profile(
    current_user: User = Depends(get_account_user),
    db: Session = Depends(get_db),
):
    org = db.query(Organization).filter(Organization.id == current_user.org_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    return {
        "id": str(current_user.id),
        "email": current_user.email,
        "full_name": current_user.full_name,
        "org_id": str(org.id),
        "org_name": org.name,
        "role": _normalize_role(current_user.role),
        "plan": org.plan,
        "email_verified": bool(current_user.email_verified),
        "is_active": current_user.is_active,
        "created_at": current_user.created_at.isoformat() if current_user.created_at else None,
        "last_login_at": current_user.last_login_at.isoformat() if current_user.last_login_at else None,
        # The website then offers nothing but the setup, because every other request is refused
        "must_set_up_two_factor": requires_two_factor(org) and not current_user.two_factor_enabled,
    }


def require_role(*roles: str):
    normalized_roles = {_normalize_role(role) for role in roles}

    def _check(current_user: User = Depends(get_current_user)):
        if _normalize_role(current_user.role) not in normalized_roles:
            raise HTTPException(status_code=403, detail=f"Access denied. Required role(s): {', '.join(sorted(normalized_roles))}")
        return current_user

    return _check


@router.get("/sessions", response_model=list[SessionOut])
def list_sessions(
    request: Request,
    current_user: User = Depends(get_account_user),
    db: Session = Depends(get_db),
):
    sessions = (
        db.query(AuthSession)
        .filter(
            AuthSession.user_id == current_user.id,
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > datetime.utcnow(),
        )
        .order_by(AuthSession.last_used_at.desc())
        .limit(50)
        .all()
    )
    current_session_id = None
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        payload = AuthService.decode_token(auth_header.split(" ", 1)[1])
        if payload:
            current_session_id = payload.get("sid")

    return [
        SessionOut(
            session_id=session.session_id,
            created_at=session.created_at.isoformat() if session.created_at else None,
            last_used_at=session.last_used_at.isoformat() if session.last_used_at else None,
            expires_at=session.expires_at.isoformat() if session.expires_at else None,
            remember_me=bool(session.remember_me),
            user_agent=session.user_agent,
            ip_address=session.ip_address,
            revoked=bool(session.revoked_at),
            current=current_session_id == session.session_id,
        )
        for session in sessions
    ]


@router.post("/sessions/{session_id}/revoke")
def revoke_session(
    session_id: str,
    current_user: User = Depends(get_account_user),
    db: Session = Depends(get_db),
):
    session = db.query(AuthSession).filter(AuthSession.session_id == session_id, AuthSession.user_id == current_user.id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    AuthService.revoke_session(db, session, reason="manual_revocation")
    db.commit()
    return {"message": "Session revoked"}


@router.post("/logout-all")
def logout_all(
    current_user: User = Depends(get_account_user),
    db: Session = Depends(get_db),
):
    AuthService.revoke_user_sessions(db, current_user.id, "logout_all")
    current_user.failed_login_attempts = 0
    current_user.locked_until = None
    db.commit()
    return {"message": "Logged out of all sessions"}


@router.post("/password-reset/request")
def request_password_reset(
    body: PasswordResetRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    enforce_rate_limit(request, "password-reset", limit=5, subject=body.email)
    enforce_rate_limit(request, "password-reset-ip", limit=30)

    # Same answer either way, so this cannot be used to find out who has an account.
    answer = {"message": "If that email has an account, a reset link is on its way."}
    user = AuthService.find_user_by_email(db, body.email)
    if not user or not user.is_active:
        return answer

    token = AuthService.create_password_reset_token(db, user)
    _audit(db, action="auth.password_reset_requested", resource_type="user", org_id=user.org_id, user_id=user.id, request=request)
    db.commit()

    # Sent after the response, which also keeps response times equal.
    background_tasks.add_task(send_password_reset_email, user.email, token, user.full_name)

    # The link is the key to the account. Only ever return it on a developer's machine.
    if IS_DEV and not os.getenv("RESEND_API_KEY"):
        return {**answer, "reset_url": f"{FRONTEND_URL}/reset-password/{token}"}
    return answer


@router.post("/password-reset/confirm")
def confirm_password_reset(
    body: PasswordResetConfirmRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    enforce_rate_limit(request, "password-reset-confirm", limit=20)
    token_hash = AuthService.hash_token(body.token)
    reset_record = db.query(PasswordResetToken).filter(PasswordResetToken.token_hash == token_hash).first()
    if not reset_record or reset_record.used_at or reset_record.expires_at < datetime.utcnow():
        raise HTTPException(status_code=400, detail="Invalid or expired reset token")

    user = db.query(User).filter(User.id == reset_record.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    is_valid, message = AuthService.validate_password_strength(body.password)
    if not is_valid:
        raise HTTPException(status_code=400, detail=message)

    user.hashed_password = AuthService.hash_password(body.password)
    user.password_changed_at = datetime.utcnow()
    if not user.two_factor_enabled:  # else someone who can read the emails could keep guessing codes
        user.failed_login_attempts = 0
        user.locked_until = None
    reset_record.used_at = datetime.utcnow()

    AuthService.revoke_user_sessions(db, user.id, "password_reset")

    _audit(db, action="auth.password_reset_completed", resource_type="user", org_id=user.org_id, user_id=user.id, request=request)
    db.commit()
    return {"message": "Password reset successful"}


@router.post("/verify-email/request")
def request_email_verification(
    request: Request,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_account_user),
    db: Session = Depends(get_db),
):
    if current_user.email_verified:
        return {"message": "Your email is already verified"}
    enforce_rate_limit(request, "verify-email", limit=5, subject=str(current_user.id))
    token = AuthService.create_email_verification_token(db, current_user)
    db.commit()
    background_tasks.add_task(send_verification_email, current_user.email, token, current_user.full_name)

    # Returning the link would let anyone "verify" an address they do not own.
    answer = {"message": f"Verification link sent to {current_user.email}"}
    if IS_DEV and not os.getenv("RESEND_API_KEY"):
        answer["verification_url"] = f"{FRONTEND_URL}/verify-email/{token}"
    return answer


@router.post("/verify-email")
def verify_email(
    body: EmailVerificationRequest,
    db: Session = Depends(get_db),
):
    token_hash = AuthService.hash_token(body.token)
    record = db.query(EmailVerificationToken).filter(EmailVerificationToken.token_hash == token_hash).first()
    if not record or record.verified_at or record.expires_at < datetime.utcnow():
        raise HTTPException(status_code=400, detail="Invalid or expired verification token")

    user = db.query(User).filter(User.id == record.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user.email_verified = True
    user.email_verified_at = datetime.utcnow()
    record.verified_at = datetime.utcnow()
    db.commit()
    return {"message": "Email verified"}

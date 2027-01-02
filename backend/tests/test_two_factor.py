"""Two-factor sign-in, and the ways someone might try to get around it"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import pyotp
import pytest

from middleware.rate_limiter import rate_limiter
from models import AuditLog, User
from services import two_factor_service
from tests.conftest import PASSWORD, engine


@pytest.fixture
def clock(monkeypatch):
    """A clock that tests can move. Codes depend on the time and work once."""
    now = [1_800_000_000]
    monkeypatch.setattr(two_factor_service.time, "time", lambda: now[0])
    return now


@pytest.fixture
def app_code(clock):
    """The next code an authenticator app would show."""
    def _code(secret):
        clock[0] += 30
        return pyotp.TOTP(secret).at(clock[0])
    return _code


@pytest.fixture
def turn_on(app_code):
    def _turn_on(account):
        secret = account.post("/auth/two-factor/setup", json={"password": PASSWORD}).json()["secret"]
        answer = account.post("/auth/two-factor/enable", json={"code": app_code(secret)})
        assert answer.status_code == 200, answer.text
        return secret, answer.json()["recovery_codes"]
    return _turn_on


@pytest.fixture
def second_step(client):
    def _second_step(challenge, code):
        response = client.post("/auth/login/two-factor", json={"challenge": challenge, "code": code})
        client.cookies.clear()
        return response
    return _second_step


def test_code_matches_the_published_standard(monkeypatch):
    """RFC 6238, appendix B, so that every authenticator app agrees with the server."""
    user = User(id="1", email="a@example.com", totp_secret=two_factor_service._encrypt("GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"))
    monkeypatch.setattr(two_factor_service.time, "time", lambda: 1111111109)
    assert two_factor_service._check_app_code(user, "081804")


def test_sign_in_needs_password_and_code(client, register, login, turn_on, app_code, second_step):
    owner = register()
    other_device = {"Authorization": f"Bearer {login(owner.email).json()['access_token']}"}
    secret, _ = turn_on(owner)
    assert client.get("/auth/me", headers=other_device).status_code == 401  # signed in without a code
    assert owner.get("/auth/me").status_code == 200

    first = login(owner.email)
    assert first.status_code == 200
    assert set(first.json()) == {"two_factor_required", "challenge"}
    assert "set-cookie" not in first.headers

    done = second_step(first.json()["challenge"], app_code(secret))
    assert done.status_code == 200
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {done.json()['access_token']}"}).status_code == 200


def test_challenge_opens_nothing_by_itself(client, register, login, turn_on):
    owner = register()
    turn_on(owner)
    challenge = login(owner.email).json()["challenge"]
    headers = {"Authorization": f"Bearer {challenge}"}
    assert client.get("/auth/me", headers=headers).status_code == 401
    assert client.post("/api/scans", headers=headers, json={}).status_code == 401
    assert client.post("/auth/refresh", json={"refresh_token": challenge}).status_code == 401


def test_other_tokens_are_not_challenges(register, turn_on, app_code, second_step):
    owner = register()
    secret, _ = turn_on(owner)
    scanner = owner.post("/auth/scanner-token").json()["token"]
    for token in (owner.data["access_token"], owner.data["refresh_token"], scanner, "nonsense"):
        assert second_step(token, app_code(secret)).status_code == 410


def test_codes_work_once(register, login, turn_on, app_code, second_step):
    owner = register()
    secret, recovery = turn_on(owner)
    code = app_code(secret)
    challenge = login(owner.email).json()["challenge"]
    assert second_step(challenge, code).status_code == 200
    assert second_step(challenge, app_code(secret)).status_code == 410  # so does the challenge
    assert second_step(login(owner.email).json()["challenge"], code).status_code == 401

    typed_by_hand = recovery[0].upper().replace("-", " ")
    assert second_step(login(owner.email).json()["challenge"], typed_by_hand).status_code == 200
    assert second_step(login(owner.email).json()["challenge"], recovery[0]).status_code == 401
    assert owner.get("/auth/two-factor").json()["recovery_codes_left"] == 9


def test_old_codes_are_refused(register, login, turn_on, app_code, clock, second_step):
    owner = register()
    secret, _ = turn_on(owner)
    code = app_code(secret)
    clock[0] += 90
    assert second_step(login(owner.email).json()["challenge"], code).status_code == 401


def test_guessing_locks_the_account_even_with_the_right_password(register, login, turn_on, app_code, second_step, db_session):
    """The right password must not reset the count between guesses."""
    owner = register()
    secret, _ = turn_on(owner)
    for _ in range(5):
        assert second_step(login(owner.email).json()["challenge"], "000000").status_code == 401
    assert login(owner.email).status_code == 403

    db_session.query(User).update({"locked_until": datetime.utcnow() - timedelta(seconds=1)})
    db_session.commit()
    assert second_step(login(owner.email).json()["challenge"], app_code(secret)).status_code == 200


def test_locked_account_refuses_a_right_code(register, login, turn_on, app_code, second_step):
    owner = register()
    secret, _ = turn_on(owner)
    challenge = login(owner.email).json()["challenge"]
    for _ in range(5):
        second_step(challenge, "000000")
    assert second_step(challenge, app_code(secret)).status_code == 403


def test_password_reset_does_not_skip_the_code(client, register, login, turn_on, second_step, app_code):
    owner = register()
    secret, _ = turn_on(owner)
    old_challenge = login(owner.email).json()["challenge"]
    for _ in range(5):
        second_step(old_challenge, "000000")
    url = client.post("/auth/password-reset/request", json={"email": owner.email}).json()["reset_url"]
    new = "An0ther!Passw0rd"
    answer = client.post("/auth/password-reset/confirm", json={"token": url.rsplit("/", 1)[-1], "password": new})
    assert answer.status_code == 200
    assert "access_token" not in answer.json()
    assert login(owner.email, new).status_code == 403  # and it does not lift the lock


def test_invite_does_not_skip_the_code(client, register, set_plan, turn_on, app_code):
    boss, member = register(), register("member@other.example.com", "Other")
    set_plan(boss, "starter", 5)
    secret, _ = turn_on(member)
    token = boss.post("/orgs/invite", json={"email": member.email, "role": "auditor"}).json()["invite_url"].rsplit("/", 1)[-1]

    def accept(**body):
        response = client.post(f"/orgs/invite/{token}/accept", json={"password": PASSWORD, **body})
        client.cookies.clear()
        return response

    assert accept().json() == {"two_factor_required": True}
    assert member.get("/auth/me").json()["org_name"] == "Other"  # nothing has changed yet
    assert accept(code="000000").status_code == 401
    joined = accept(code=app_code(secret))
    assert joined.status_code == 200
    assert joined.json()["org_name"] == "Acme"


def test_invite_password_guesses_lock_the_account(client, register, set_plan, login):
    boss, member = register(), register("member@other.example.com", "Other")
    set_plan(boss, "starter", 5)
    token = boss.post("/orgs/invite", json={"email": member.email, "role": "auditor"}).json()["invite_url"].rsplit("/", 1)[-1]
    for _ in range(5):
        assert client.post(f"/orgs/invite/{token}/accept", json={"password": "wrong"}).status_code == 401
    assert login(member.email).status_code == 403


def test_changes_need_the_password_and_a_code(register, login, turn_on, app_code):
    owner = register()
    assert owner.post("/auth/two-factor/setup", json={"password": "wrong"}).status_code == 400
    secret, recovery = turn_on(owner)
    assert owner.post("/auth/two-factor/setup", json={"password": PASSWORD}).status_code == 400  # cannot swap the key

    for action in ("disable", "recovery-codes"):
        url = f"/auth/two-factor/{action}"
        assert owner.post(url, json={"password": "wrong", "code": app_code(secret)}).status_code == 400
        assert owner.post(url, json={"password": PASSWORD, "code": "000000"}).status_code == 400

    rate_limiter.reset()
    new = owner.post("/auth/two-factor/recovery-codes", json={"password": PASSWORD, "code": app_code(secret)}).json()["recovery_codes"]
    assert not set(new) & set(recovery)
    assert owner.post("/auth/two-factor/disable", json={"password": PASSWORD, "code": recovery[0]}).status_code == 400
    assert owner.post("/auth/two-factor/disable", json={"password": PASSWORD, "code": new[0]}).status_code == 200
    assert "access_token" in login(owner.email).json()


def test_unfinished_setup_changes_nothing(register, login):
    owner = register()
    setup = owner.post("/auth/two-factor/setup", json={"password": PASSWORD}).json()
    assert setup["qr_code"].startswith("data:image/svg+xml")
    assert owner.post("/auth/two-factor/enable", json={"code": "000000"}).status_code == 400
    assert owner.get("/auth/two-factor").json()["enabled"] is False
    assert "access_token" in login(owner.email).json()


def test_managers_can_reset_a_member_who_is_locked_out(register, add_member, turn_on, login):
    owner = register()
    admin = add_member(owner, "admin@acme.example.com", "admin")
    auditor = add_member(owner, "auditor@acme.example.com", "auditor")
    stranger = register("x@other.example.com", "Other")
    for account in (admin, auditor):
        turn_on(account)
    url = f"/orgs/members/{auditor.user_id}/two-factor"

    assert auditor.request("DELETE", f"/orgs/members/{admin.user_id}/two-factor").status_code == 403
    assert admin.request("DELETE", f"/orgs/members/{owner.user_id}/two-factor").status_code == 403
    assert admin.request("DELETE", f"/orgs/members/{admin.user_id}/two-factor").status_code == 400
    assert stranger.request("DELETE", url).status_code == 404

    assert admin.request("DELETE", url).status_code == 200
    assert auditor.get("/auth/me").status_code == 401
    assert "access_token" in login(auditor.email).json()


def test_only_managers_see_who_uses_two_factor(register, add_member, turn_on):
    owner = register()
    turn_on(owner)
    viewer = add_member(owner, "viewer@acme.example.com", "read_only")
    assert [m["two_factor"] for m in owner.get("/orgs/me").json()["members"]] == [True, False]
    assert all("two_factor" not in m for m in viewer.get("/orgs/me").json()["members"])


def test_secrets_are_not_stored_in_plain_text(register, turn_on, db_session):
    owner = register()
    secret, recovery = turn_on(owner)
    user = db_session.query(User).one()
    assert secret not in user.totp_secret
    stored = {row.code_hash for row in db_session.query(two_factor_service.RecoveryCode)}
    assert len(stored) == 10 and not stored & set(recovery)
    assert {"auth.two_factor_enabled"} <= {row.action for row in db_session.query(AuditLog)}


def test_replacing_the_secret_key(register, login, turn_on, app_code, second_step, monkeypatch):
    owner = register()
    secret, recovery = turn_on(owner)
    old = two_factor_service.SECRET_KEY
    monkeypatch.setattr(two_factor_service, "SECRET_KEY", "a-completely-new-key")
    sign_in = lambda code: second_step(login(owner.email).json()["challenge"], code).status_code

    assert sign_in(app_code(secret)) == 401
    assert sign_in(recovery[0]) == 200  # recovery codes do not depend on the key
    monkeypatch.setattr(two_factor_service, "PREVIOUS_SECRET_KEY", old)
    assert sign_in(app_code(secret)) == 200
    monkeypatch.setattr(two_factor_service, "PREVIOUS_SECRET_KEY", "")
    assert sign_in(app_code(secret)) == 200  # saved again under the new key


@pytest.mark.skipif(engine.dialect.name == "sqlite", reason="needs row locks")
@pytest.mark.parametrize("kind", ["app", "recovery"])
def test_one_code_cannot_sign_in_twice_at_once(client, register, login, turn_on, app_code, db_session, kind):
    owner = register()
    secret, recovery = turn_on(owner)
    code = app_code(secret) if kind == "app" else recovery[0]
    challenges = [login(owner.email).json()["challenge"] for _ in range(4)]
    send = lambda challenge: client.post("/auth/login/two-factor", json={"challenge": challenge, "code": code}).status_code
    with ThreadPoolExecutor(4) as pool:
        assert sorted(pool.map(send, challenges)) == [200, 401, 401, 401]
    assert db_session.query(AuditLog).filter(AuditLog.action == "auth.login_failed").count() == 3

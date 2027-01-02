"""How a sign-in is kept alive, and what happens when its token leaks"""
from datetime import datetime, timedelta

import pytest

from middleware.rate_limiter import rate_limiter
from models import AuditLog, TokenBlacklist
from tests.conftest import PASSWORD

WEBSITE = {"X-Session-Cookie": "1"}


@pytest.fixture
def refresh(client):
    def _refresh(token):
        response = client.post("/auth/refresh", json={"refresh_token": token})
        client.cookies.clear()
        return response
    return _refresh


def age_replaced_tokens(db_session, seconds):
    db_session.query(TokenBlacklist).update({"created_at": datetime.utcnow() - timedelta(seconds=seconds)})
    db_session.commit()


def test_two_tabs_refreshing_at_once_both_stay_signed_in(register, refresh):
    token = register().data["refresh_token"]
    first, second = refresh(token), refresh(token)
    assert first.status_code == second.status_code == 200
    # Both got a token that works, whichever answer arrived last.
    assert refresh(first.json()["refresh_token"]).status_code == 200
    assert refresh(second.json()["refresh_token"]).status_code == 200


def test_reusing_an_old_token_ends_the_session(client, register, refresh, db_session):
    owner = register()
    stolen = owner.data["refresh_token"]
    newest = refresh(stolen).json()
    age_replaced_tokens(db_session, 61)
    assert refresh(stolen).status_code == 401
    # Nobody can tell the owner from the thief, so neither goes on without the password.
    assert refresh(newest["refresh_token"]).status_code == 401
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {newest['access_token']}"}).status_code == 401
    assert db_session.query(AuditLog).filter(AuditLog.action == "auth.session_revoked").count() == 1


def test_token_is_dead_after_signing_out_even_within_the_grace_period(client, register, refresh):
    owner = register()
    first = owner.data["refresh_token"]
    second = refresh(first).json()["refresh_token"]
    client.post("/auth/logout", json={"refresh_token": second})
    assert refresh(first).status_code == refresh(second).status_code == 401


def test_website_never_sees_its_refresh_token(client, register):
    register()
    client.cookies.clear()
    form = {"username": "owner@acme.example.com", "password": PASSWORD}
    answer = client.post("/auth/login", data=form, headers=WEBSITE)
    cookie = next(c for c in answer.headers.get_list("set-cookie") if c.startswith("refresh_token="))
    assert answer.json()["refresh_token"] is None
    assert all(flag in cookie for flag in ("HttpOnly", "Secure", "SameSite=lax", "Path=/auth"))
    assert "Max-Age" not in cookie  # ends with the browser

    token = cookie.split("=", 1)[1].split(";")[0]
    client.cookies.clear()
    refreshed = client.post("/auth/refresh", headers={**WEBSITE, "Cookie": f"refresh_token={token}"})
    assert refreshed.status_code == 200
    assert refreshed.json()["refresh_token"] is None
    assert refreshed.json()["access_token"]


def test_keep_me_signed_in_outlives_the_browser(client, register):
    register()
    form = {"username": "owner@acme.example.com", "password": PASSWORD, "remember_me": "true"}
    cookies = client.post("/auth/login", data=form, headers=WEBSITE).headers.get_list("set-cookie")
    assert any(c.startswith("refresh_token=") and "Max-Age=2592000" in c for c in cookies)


def test_visitors_behind_the_website_are_counted_one_by_one(client, register):
    register()

    def attempt(address):
        form = {"username": "owner@acme.example.com", "password": "x"}
        return client.post("/auth/login", data=form, headers={"X-Vercel-Forwarded-For": address}).status_code

    assert [attempt("198.51.100.1") for _ in range(11)][-1] == 429
    assert attempt("198.51.100.2") != 429


def test_made_up_addresses_do_not_lift_the_limit(client):
    rate_limiter.reset()
    form = {"username": "nobody@acme.example.com", "password": "x"}
    statuses = [
        client.post("/auth/login", data=form, headers={"X-Vercel-Forwarded-For": f"203.0.113.{n}"}).status_code
        for n in range(51)
    ]
    assert statuses[49] == 401
    assert statuses[50] == 429

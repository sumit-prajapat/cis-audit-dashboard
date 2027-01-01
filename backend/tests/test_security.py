"""Each test here locks a hole that used to be open."""
import json
from datetime import datetime, timedelta

from tests.conftest import PASSWORD, scan_payload
from models import User


def test_password_reset_link_is_not_returned_outside_development(client, register, monkeypatch):
    register()
    monkeypatch.setattr("routes.auth.IS_DEV", False)
    known = client.post("/auth/password-reset/request", json={"email": "owner@acme.example.com"})
    unknown = client.post("/auth/password-reset/request", json={"email": "nobody@acme.example.com"})
    assert known.status_code == unknown.status_code == 200
    assert known.json() == unknown.json()
    assert "reset_url" not in known.json()


def test_verification_link_is_not_returned_outside_development(register, db_session, monkeypatch):
    owner = register()
    db_session.query(User).update({"email_verified": False})
    db_session.commit()
    monkeypatch.setattr("routes.auth.IS_DEV", False)
    response = owner.post("/auth/verify-email/request")
    assert response.status_code == 200
    assert "token" not in response.text.replace("verification link", "")
    assert set(response.json()) == {"message"}


def test_invite_link_alone_cannot_open_an_existing_account(client, register, set_plan):
    victim = register("victim@corp.example.com", "Victim Corp")
    attacker = register("attacker@evil.example.com", "Evil")
    set_plan(attacker, "team", 50)
    invite = attacker.post("/orgs/invite", json={"email": victim.email, "role": "read_only"})
    token = invite.json()["invite_url"].rsplit("/", 1)[-1]

    response = client.post(f"/orgs/invite/{token}/accept", json={"full_name": "x", "password": "Wrong!Passw0rd1"})
    assert response.status_code == 401
    assert "access_token" not in response.json()
    assert victim.get("/auth/me").json()["org_id"] == victim.org_id


def test_invited_existing_user_joins_with_their_own_password(client, register, set_plan):
    owner, guest = register(), register("guest@corp.example.com", "Guest Corp")
    set_plan(owner, "team", 50)
    invite = owner.post("/orgs/invite", json={"email": guest.email, "role": "auditor"}).json()
    token = invite["invite_url"].rsplit("/", 1)[-1]
    assert client.get(f"/orgs/invite/{token}").json()["has_account"] is True
    response = client.post(f"/orgs/invite/{token}/accept", json={"password": PASSWORD})
    assert response.status_code == 200
    assert response.json()["role"] == "auditor"
    assert guest.get("/auth/me").status_code == 401  # the old organization's session is over


def test_invited_new_user_needs_a_strong_password(client, register, set_plan):
    owner = register()
    set_plan(owner, "team", 50)
    invite = owner.post("/orgs/invite", json={"email": "new@acme.example.com", "role": "read_only"}).json()
    url = f"/orgs/invite/{invite['invite_url'].rsplit('/', 1)[-1]}/accept"
    assert client.post(url, json={"full_name": "New", "password": "weak"}).status_code == 400
    assert client.post(url, json={"full_name": "New", "password": PASSWORD}).status_code == 200


def test_only_managers_see_invite_links(register, add_member, set_plan):
    owner = register()
    set_plan(owner, "team", 50)
    owner.post("/orgs/invite", json={"email": "admin2@acme.example.com", "role": "admin"})
    viewer = add_member(owner, "viewer@acme.example.com", "read_only")
    assert len(owner.get("/orgs/me").json()["pending_invites"]) == 1
    assert viewer.get("/orgs/me").json()["pending_invites"] == []


def test_compliance_scores_cannot_be_read_across_organizations(register):
    victim, attacker = register("a@a.example.com", "A"), register("b@b.example.com", "B")
    victim.post("/api/scans", json=scan_payload(WIN_FW_001="PASS"))
    assert victim.get("/api/compliance/scores").json()["PCI DSS"] == 100
    response = attacker.get("/api/compliance/scores", params={"org_id": victim.org_id})
    assert set(response.json().values()) == {0.0}


def test_tenants_cannot_reach_each_others_data(register):
    victim, attacker = register("a@a.example.com", "A"), register("b@b.example.com", "B")
    scan = victim.post("/api/scans", json=scan_payload()).json()
    for url in (
        f"/api/scans/{scan['id']}", f"/api/devices/{scan['device_id']}", f"/api/devices/{scan['device_id']}/scans",
        f"/api/reports/{scan['id']}/pdf", f"/api/exports/scan/{scan['id']}/pdf",
    ):
        assert attacker.get(url).status_code == 404, url
    assert attacker.request("DELETE", f"/api/devices/{scan['device_id']}").status_code == 404
    assert attacker.post("/api/reports", json={"title": "x", "scan_id": scan["id"]}).status_code == 404
    assert attacker.get("/api/scans").json() == attacker.get("/api/devices").json() == []
    assert attacker.get("/api/analytics/overview").json()["devices"]["total"] == 0


def test_unsigned_stripe_webhook_is_rejected(client, register, db_session, monkeypatch):
    owner = register()
    monkeypatch.setattr("routes.billing.IS_DEV", False)
    event = {"id": "evt_1", "object": "event", "type": "customer.subscription.updated", "data": {"object": {
        "id": "sub_1", "object": "subscription", "status": "active", "customer": "cus_1",
        "metadata": {"org_id": owner.org_id}, "items": {"data": [{"price": {"id": "price_team_monthly"}}]},
    }}}
    assert client.post("/billing/webhook", content=json.dumps(event)).status_code == 503
    assert owner.get("/billing/status").json()["plan"] == "free"


def test_unpaid_subscription_does_not_unlock_a_plan(client, register):
    owner = register()

    def send(status):
        event = {"id": "evt_1", "object": "event", "type": "customer.subscription.updated", "data": {"object": {
            "id": "sub_1", "object": "subscription", "status": status, "customer": "cus_1",
            "metadata": {"org_id": owner.org_id}, "items": {"data": [{"price": {"id": "price_team_monthly"}}]},
        }}}
        assert client.post("/billing/webhook", content=json.dumps(event)).status_code == 200
        return owner.get("/billing/status").json()["plan"]

    assert send("incomplete") == "free"
    assert send("active") == "team"
    assert send("unpaid") == "free"


def test_only_the_owner_manages_billing(register, add_member):
    admin = add_member(register(), "admin@acme.example.com", "admin")
    assert admin.post("/billing/checkout?plan=team").status_code == 403
    assert admin.post("/billing/portal").status_code == 403


def test_read_only_members_cannot_upload_or_remove(register, add_member):
    owner = register()
    viewer = add_member(owner, "viewer@acme.example.com", "read_only")
    device_id = owner.post("/api/scans", json=scan_payload()).json()["device_id"]
    assert viewer.get("/api/scans").status_code == 200
    assert viewer.post("/api/scans", json=scan_payload()).status_code == 403
    assert viewer.post("/auth/scanner-token").status_code == 403
    assert viewer.request("DELETE", f"/api/devices/{device_id}").status_code == 403


def test_scanner_token_can_only_upload_scans(client, register):
    owner = register()
    token = owner.post("/auth/scanner-token").json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert client.post("/api/scans", json=scan_payload(), headers=headers).status_code == 201
    for method, url in (("GET", "/auth/me"), ("GET", "/api/scans"), ("GET", "/orgs/me"), ("POST", "/auth/scanner-token")):
        assert client.request(method, url, headers=headers).status_code == 401, url


def test_removed_member_is_signed_out(register, add_member, login):
    owner = register()
    member = add_member(owner, "member@acme.example.com", "admin")
    assert owner.request("DELETE", f"/orgs/members/{member.user_id}").status_code == 200
    assert member.get("/api/scans").status_code == 401
    assert login("member@acme.example.com").status_code == 403


def test_login_is_rate_limited_per_account(login, register):
    register()
    statuses = [login("nobody@acme.example.com", "x").status_code for _ in range(11)]
    assert statuses[:10] == [401] * 10
    assert statuses[10] == 429
    assert login("owner@acme.example.com").status_code == 200


def test_account_locks_after_failed_logins_then_recovers(login, register, db_session):
    register()
    for _ in range(5):
        assert login("owner@acme.example.com", "wrong").status_code == 401
    assert login("owner@acme.example.com").status_code == 403
    db_session.query(User).update({"locked_until": datetime.utcnow() - timedelta(seconds=1)})
    db_session.commit()
    assert login("owner@acme.example.com").status_code == 200


def test_slack_webhook_only_accepts_slack(register, monkeypatch):
    owner = register()
    called = []
    monkeypatch.setattr("routes.orgs.send_slack_notification", lambda url, *a: called.append(url) or True)
    for url in (
        "http://169.254.169.254/latest", "https://hooks.slack.com.evil.test/services/x",
        "https://user@evil.example.com/services/x", "http://hooks.slack.com/services/x",
    ):
        assert owner.request("PUT", "/orgs/me/slack", json={"webhook_url": url}).status_code == 400, url
    assert called == []
    good = "https://hooks.slack.com/services/T/B/x"
    assert owner.request("PUT", "/orgs/me/slack", json={"webhook_url": good}).json()["slack_connected"] is True
    assert owner.get("/orgs/me").json()["slack_connected"] is True
    assert good not in owner.get("/orgs/me").text


def test_error_responses_keep_cors_headers(client, register, monkeypatch):
    owner = register()

    def boom(*_):
        raise RuntimeError("secret internals")

    monkeypatch.setattr("routes.analytics.build_overview", boom)
    response = client.get("/api/analytics/overview", headers={**owner.headers, "Origin": "http://localhost:5173"})
    assert response.status_code == 500
    assert "secret internals" not in response.text
    from config_env import FRONTEND_URL
    response = client.get("/api/analytics/overview", headers={**owner.headers, "Origin": FRONTEND_URL})
    assert response.headers["access-control-allow-origin"] == FRONTEND_URL


def test_unknown_origins_get_no_cors_access(client):
    response = client.get("/health", headers={"Origin": "https://evil.test"})
    assert "access-control-allow-origin" not in response.headers


def test_stripe_library_exposes_the_modules_billing_uses():
    """stripe 7.8.0 silently resolved these to None, so every checkout crashed."""
    import stripe

    assert stripe.checkout.Session
    assert stripe.billing_portal.Session

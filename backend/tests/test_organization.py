"""Settings that affect a whole organization: activity log, alerts, required two-factor"""
import pytest
import requests

from models import AuditLog, User
from services import email_service, notification_service
from tests.conftest import scan_payload


@pytest.fixture
def emails(monkeypatch):
    sent = []
    monkeypatch.setattr(email_service, "send_email", lambda to, subject, html: sent.append((to, subject, html)) or True)
    return sent


@pytest.fixture
def slack(monkeypatch):
    posts = []

    class Answer:
        def raise_for_status(self):
            pass

    monkeypatch.setattr(notification_service.requests, "post", lambda url, json, timeout: posts.append(json["attachments"][0]) or Answer())
    return posts


@pytest.fixture
def has_two_factor(db_session):
    """Mark an account as using two-factor, without going through the setup."""
    def _set(account):
        db_session.query(User).filter(User.id == account.user_id).update({"totp_enabled_at": User.created_at, "totp_secret": "x"})
        db_session.commit()
    return _set


def entries(account, **params):
    return account.get("/orgs/activity", params=params).json()["entries"]


# ── Activity log ─────────────────────────────────────────
def test_activity_says_who_did_what(register, add_member):
    owner = register()
    member = add_member(owner, "member@acme.example.com", "auditor")
    owner.post("/api/scans", json=scan_payload("LAPTOP-1"))
    owner.request("PUT", f"/orgs/members/{member.user_id}/role", json={"role": "admin"})
    owner.request("PUT", "/orgs/me", json={"name": "Acme Ltd"})

    renamed, role, scan = entries(owner)[:3]
    assert (renamed["action"], renamed["actor"], renamed["target"]) == ("org.renamed", "Test User", "Acme Ltd")
    assert (role["action"], role["target"], role["role"]) == ("org.role_changed", "member@acme.example.com", "admin")
    assert (scan["action"], scan["target"]) == ("scan.submitted", "LAPTOP-1")


def test_activity_can_be_filtered_and_paged(register):
    owner = register()
    for number in range(5):
        owner.post("/api/scans", json=scan_payload(f"PC-{number}" if number == 0 else "PC-0"))
    assert {entry["action"] for entry in entries(owner, kind="scans")} == {"scan.submitted"}
    assert all(entry["action"].startswith("auth.") for entry in entries(owner, kind="sign-in"))

    everything = [entry["id"] for entry in entries(owner)]
    seen, before = [], None
    while True:
        page = owner.get("/orgs/activity", params={"limit": 2, **({"before": before} if before else {})}).json()
        seen += [entry["id"] for entry in page["entries"]]
        if not page["has_more"]:
            break
        before = seen[-1]
    assert seen == everything
    assert owner.get("/orgs/activity", params={"before": "nope"}).status_code == 422
    assert owner.get("/orgs/activity", params={"kind": "nope"}).status_code == 422


def test_activity_is_only_for_managers_of_that_organization(register, add_member):
    owner, stranger = register(), register("owner@other.example.com", "Other")
    auditor = add_member(owner, "auditor@acme.example.com", "auditor")
    assert auditor.get("/orgs/activity").status_code == 403
    theirs = entries(stranger)
    assert {entry["id"] for entry in theirs}.isdisjoint(entry["id"] for entry in entries(owner))
    assert owner.get("/orgs/activity", params={"before": theirs[0]["id"]}).status_code == 404


def test_slack_address_stays_out_of_the_log(register, slack, db_session):
    owner = register()
    owner.request("PUT", "/orgs/me/slack", json={"webhook_url": "https://hooks.slack.com/services/T/B/secret"})
    assert entries(owner)[0]["action"] == "org.slack_connected"
    assert all("secret" not in str(row.new_values) for row in db_session.query(AuditLog))


# ── Alerts ───────────────────────────────────────────────
def test_managers_hear_about_a_device_that_got_worse(register, add_member, emails):
    owner = register()
    add_member(owner, "admin@acme.example.com", "admin")
    add_member(owner, "viewer@acme.example.com", "read_only")
    register("owner@other.example.com", "Other")
    emails.clear()

    owner.post("/api/scans", json=scan_payload("PC-1", WIN_FW_001="PASS", WIN_UAC_001="FAIL"))
    assert emails == []  # nothing to compare the first scan with
    owner.post("/api/scans", json=scan_payload("PC-1", WIN_FW_001="FAIL", WIN_UAC_001="FAIL"))
    assert sorted(to for to, _, _ in emails) == ["admin@acme.example.com", "owner@acme.example.com"]
    assert emails[0][1] == "PC-1: 1 check that passed before now fails"
    assert "WIN-FW-001" in emails[0][2] and "WIN-UAC-001" not in emails[0][2]

    emails.clear()
    owner.post("/api/scans", json=scan_payload("PC-1", WIN_FW_001="FAIL", WIN_UAC_001="FAIL"))
    assert emails == []  # told them already


def test_alerts_can_be_switched_off(register, add_member, emails):
    owner = register()
    auditor = add_member(owner, "auditor@acme.example.com", "auditor")
    assert auditor.request("PUT", "/orgs/me/alerts", json={"enabled": False}).status_code == 403
    assert owner.get("/orgs/me").json()["email_alerts"] is True
    assert owner.request("PUT", "/orgs/me/alerts", json={"enabled": False}).status_code == 200
    assert owner.get("/orgs/me").json()["email_alerts"] is False
    owner.post("/api/scans", json=scan_payload("PC-1", WIN_FW_001="PASS"))
    owner.post("/api/scans", json=scan_payload("PC-1", WIN_FW_001="FAIL"))
    assert emails == []


def test_device_names_cannot_inject_into_messages(register, emails, slack):
    owner = register()
    owner.request("PUT", "/orgs/me/slack", json={"webhook_url": "https://hooks.slack.com/services/T/B/x"})
    name = "<!channel><b>PC</b>"
    owner.post("/api/scans", json=scan_payload(name, WIN_FW_001="PASS"))
    owner.post("/api/scans", json=scan_payload(name, WIN_FW_001="FAIL:critical"))
    assert len(slack) == 3  # the test message and two scans
    assert "<!channel>" not in slack[-1]["text"] and "&lt;!channel&gt;" in slack[-1]["text"]
    assert "1 critical problem\n" in slack[-1]["text"]
    assert "<b>PC" not in emails[-1][2]


def test_a_slack_failure_does_not_log_the_address(monkeypatch, caplog):
    def fail(url, **_):
        raise requests.ConnectionError(f"cannot reach {url}")
    monkeypatch.setattr(notification_service.requests, "post", fail)
    assert not notification_service.send_slack_notification("https://hooks.slack.com/services/T/B/secret", "hi")
    assert "secret" not in caplog.text


# ── Required two-factor ──────────────────────────────────
def test_required_two_factor_blocks_members_without_it(register, add_member, has_two_factor):
    owner = register()
    admin = add_member(owner, "admin@acme.example.com", "admin")
    scanner = {"Authorization": f"Bearer {admin.post('/auth/scanner-token').json()['token']}"}

    def require(account, enabled):
        return account.request("PUT", "/orgs/me/two-factor", json={"enabled": enabled}).status_code

    assert require(owner, True) == 400  # would lock out whoever switches it on
    has_two_factor(owner)
    assert require(admin, True) == 403
    assert require(owner, True) == 200

    assert owner.get("/api/scans").status_code == 200
    for path in ("/api/scans", "/api/devices", "/orgs/me", "/orgs/activity", "/api/reports"):
        assert admin.get(path).status_code == 403, path
    assert admin.post("/api/scans", json=scan_payload()).status_code == 403
    # Setting it up, and everything else about their own account, still works.
    assert admin.get("/auth/me").json()["must_set_up_two_factor"] is True
    assert admin.get("/auth/two-factor").json()["required"] is True
    assert admin.post("/auth/two-factor/setup", json={"password": "wrong"}).status_code == 400
    # A scanner that is already on a device goes on reporting until its token runs out.
    assert admin.client.post("/api/scans", json=scan_payload(), headers=scanner).status_code in (200, 201)

    has_two_factor(admin)
    assert admin.get("/api/scans").status_code == 200
    assert admin.post("/auth/two-factor/disable", json={"password": "x", "code": "1"}).status_code == 403
    assert require(owner, False) == 200
    assert admin.get("/auth/two-factor").json()["required"] is False


# ── Overview ─────────────────────────────────────────────
def test_sheet_lists_every_check_of_each_device(register, set_plan):
    owner = register()
    set_plan(owner, "pro", 10)
    owner.post("/api/scans", json=scan_payload("GOOD", WIN_FW_001="PASS"))
    owner.post("/api/scans", json=scan_payload("BAD", WIN_FW_001="FAIL:critical", WIN_UAC_001="SKIP"))
    sheet = owner.get("/api/analytics/overview").json()["sheet"]
    assert [row["hostname"] for row in sheet["rows"]] == ["BAD", "GOOD"]  # worst first
    assert sheet["rows"][0]["checks"] == [
        {"check_id": "WIN-FW-001", "status": "FAIL"}, {"check_id": "WIN-UAC-001", "status": "SKIP"},
    ]
    assert set(sheet["titles"]) == {"WIN-FW-001", "WIN-UAC-001"}

"""End-to-end behavior of the API through HTTP"""
import io
import zipfile
from datetime import datetime, timedelta

from openpyxl import load_workbook
from sqlalchemy import event

from tests.conftest import PASSWORD, engine, scan_payload
from models import Scan


# ── Accounts ─────────────────────────────────────────────
def test_register_login_refresh_logout(client, register, login):
    register()
    session = login("OWNER@acme.example.com").json()  # email is not case-sensitive
    refreshed = client.post("/auth/refresh", json={"refresh_token": session["refresh_token"]}).json()
    client.cookies.clear()
    # A refresh token works once.
    assert client.post("/auth/refresh", json={"refresh_token": session["refresh_token"]}).status_code == 401
    headers = {"Authorization": f"Bearer {refreshed['access_token']}"}
    assert client.get("/auth/me", headers=headers).json()["email"] == "owner@acme.example.com"
    assert client.post("/auth/logout", headers=headers, json={"refresh_token": refreshed["refresh_token"]}).status_code == 200
    assert client.get("/auth/me", headers=headers).status_code == 401


def test_two_customers_may_share_a_company_name(register):
    assert register("a@a.example.com", "Acme").org_id != register("b@b.example.com", "Acme").org_id


def test_duplicate_email_is_rejected(client, register):
    register()
    body = {"email": "Owner@acme.example.com", "password": PASSWORD}
    assert client.post("/auth/register", json=body).status_code == 400


def test_password_reset_flow(client, register, login):
    owner = register()
    first = client.post("/auth/password-reset/request", json={"email": owner.email}).json()["reset_url"]
    second = client.post("/auth/password-reset/request", json={"email": owner.email}).json()["reset_url"]
    assert "/reset-password/" in second  # must match the frontend route

    def confirm(url):
        body = {"token": url.rsplit("/", 1)[-1], "password": "An0ther!Passw0rd"}
        return client.post("/auth/password-reset/confirm", json=body).status_code

    assert confirm(first) == 400  # replaced by the newer link
    assert confirm(second) == 200
    assert confirm(second) == 400
    assert owner.get("/auth/me").status_code == 401
    assert login(owner.email, "An0ther!Passw0rd").status_code == 200


def test_change_password_keeps_this_session_only(client, register, login):
    owner = register()
    other = {"Authorization": f"Bearer {login(owner.email).json()['access_token']}"}
    body = {"current_password": PASSWORD, "new_password": "An0ther!Passw0rd"}
    assert owner.post("/auth/change-password", json={**body, "current_password": "nope"}).status_code == 400
    tokens = owner.post("/auth/change-password", json=body).json()
    client.cookies.clear()
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"}).status_code == 200
    assert client.get("/auth/me", headers=other).status_code == 401
    assert client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]}).status_code == 200


def test_sessions_can_be_listed_and_revoked_twice(register, login):
    owner = register()
    login(owner.email)
    sessions = owner.get("/auth/sessions").json()
    assert len(sessions) == 2
    other = next(s for s in sessions if not s["current"])
    for _ in range(2):
        assert owner.post(f"/auth/sessions/{other['session_id']}/revoke").status_code == 200
    assert len(owner.get("/auth/sessions").json()) == 1


# ── Scans and devices ────────────────────────────────────
def test_scan_upload_scores_and_reads_back(register):
    owner = register()
    scan = owner.post("/api/scans", json=scan_payload(
        WIN_FW_001="PASS:critical", WIN_FW_002="FAIL:critical", WIN_ACC_001="WARN:high",
        WIN_ACC_002="PASS:low", WIN_SVC_001="SKIP:medium",
    ))
    assert scan.status_code == 201, scan.text
    data = owner.get(f"/api/scans/{scan.json()['id']}").json()
    assert data["score"] == 50.0  # 2 of 4, because the skipped check does not count
    assert (data["passed"], data["failed"], data["warnings"], data["critical_count"]) == (2, 1, 1, 1)
    assert data["hostname"] == "PC-1" and len(data["results"]) == 5
    device = owner.get("/api/devices").json()[0]
    assert device["last_scan_id"] == data["id"] and device["last_score"] == 50.0


def test_oversized_agent_text_is_clipped_not_rejected(register):
    payload = scan_payload(hostname="h" * 400)
    payload["results"][0]["actual_value"] = "x" * 5000 + "\x00"
    scan = register().post("/api/scans", json=payload)
    assert scan.status_code == 201
    assert len(scan.json()["hostname"]) == 255 and len(scan.json()["results"][0]["actual_value"]) == 500


def test_empty_scan_is_rejected(register):
    payload = {**scan_payload(), "results": []}
    assert register().post("/api/scans", json=payload).status_code == 422


def test_device_limit_and_freeing_a_slot(register):
    owner = register()
    first = owner.post("/api/scans", json=scan_payload("PC-1")).json()
    assert owner.post("/api/scans", json=scan_payload("PC-1")).status_code == 201  # a rescan uses no new slot
    blocked = owner.post("/api/scans", json=scan_payload("PC-2"))
    assert blocked.status_code == 402 and "1 device" in blocked.json()["detail"]

    assert owner.request("DELETE", f"/api/devices/{first['device_id']}").status_code == 200
    assert owner.get("/api/devices").json() == []
    assert len(owner.get("/api/scans").json()) == 2  # history stays
    assert owner.post("/api/scans", json=scan_payload("PC-2")).status_code == 201
    assert owner.post("/api/scans", json=scan_payload("PC-1")).status_code == 402


def test_listing_devices_does_not_query_per_device(register, set_plan):
    owner = register()
    set_plan(owner, "team", 50)

    def count_queries():
        statements = []
        listener = lambda *args: statements.append(args[2])
        event.listen(engine, "before_cursor_execute", listener)
        owner.get("/api/devices"), owner.get("/api/scans"), owner.get("/api/analytics/overview")
        event.remove(engine, "before_cursor_execute", listener)
        return len(statements)

    owner.post("/api/scans", json=scan_payload("PC-0"))
    few = count_queries()
    for index in range(1, 8):
        owner.post("/api/scans", json=scan_payload(f"PC-{index}"))
    assert count_queries() == few


# ── Analytics and compliance ─────────────────────────────
def test_overview_of_an_empty_organization(register):
    data = register().get("/api/analytics/overview").json()
    assert data["score"] is None and data["trend"] == [] and data["findings"] == []


def test_overview_uses_the_newest_scan_of_each_device(register, set_plan, db_session):
    owner = register()
    set_plan(owner, "team", 50)
    old = owner.post("/api/scans", json=scan_payload("PC-1", WIN_FW_001="FAIL:critical")).json()
    db_session.query(Scan).filter(Scan.id == old["id"]).update({"created_at": datetime.utcnow() - timedelta(days=3)})
    db_session.commit()
    owner.post("/api/scans", json=scan_payload("PC-1", WIN_FW_001="PASS:critical", WIN_ACC_001="FAIL:low"))
    owner.post("/api/scans", json=scan_payload("PC-2", WIN_FW_001="FAIL:critical", WIN_ACC_001="FAIL:low"))

    data = owner.get("/api/analytics/overview?days=7").json()
    assert data["score"] == 25.0
    assert data["severity"] == {"critical": 1, "high": 0, "medium": 0, "low": 2}
    assert [point["score"] for point in data["trend"]] == [0.0, 0.0, 0.0, 25.0]
    assert data["score_change"] == 25.0
    assert [(f["check_id"], f["failing_devices"]) for f in data["findings"]] == [("WIN-FW-001", 1), ("WIN-ACC-001", 2)]
    assert [d["hostname"] for d in data["device_posture"]] == ["PC-2", "PC-1"]
    assert data["device_posture"][0]["risk"] == 100.0


def test_trend_carries_scores_from_before_the_window(register, db_session):
    owner = register()
    scan = owner.post("/api/scans", json=scan_payload()).json()
    db_session.query(Scan).filter(Scan.id == scan["id"]).update({"created_at": datetime.utcnow() - timedelta(days=60)})
    db_session.commit()
    data = owner.get("/api/analytics/overview?days=7").json()
    assert len(data["trend"]) == 7 and {point["score"] for point in data["trend"]} == {100.0}
    assert data["devices"]["stale"] == 1


def test_controls_without_evidence_are_not_failures(register):
    owner = register()
    owner.post("/api/scans", json=scan_payload(WIN_FW_001="PASS", WIN_AV_001="FAIL"))
    frameworks = {f["framework"]: f for f in owner.get("/api/compliance/overview").json()["frameworks"]}
    states = {c["control"]: c["status"] for c in frameworks["PCI DSS"]["controls"]}
    assert states["Req 1"] == "Compliant" and states["Req 5"] == "Non-Compliant" and states["Req 10"] == "Not assessed"
    assert frameworks["PCI DSS"]["score"] == 50.0 and frameworks["PCI DSS"]["controls_assessed"] == 2


def test_every_mapped_check_exists_in_the_agent():
    import re
    from pathlib import Path
    from routes.compliance import FRAMEWORKS

    source = "".join(p.read_text(encoding="utf-8") for p in (Path(__file__).parent.parent / "agent/checks").glob("*.py"))
    known = set(re.findall(r'"((?:WIN|LNX)-[A-Z]+-\d{3})"', source))
    mapped = {check for controls in FRAMEWORKS.values() for _, checks in controls.values() for check in checks}
    assert mapped <= known, mapped - known
    assert known <= mapped, known - mapped


# ── Reports, exports and downloads ───────────────────────
def test_pdf_reports_survive_markup_in_results(register):
    owner = register()
    scan = owner.post("/api/scans", json=scan_payload('srv"<b>&\r\n', WIN_FW_001="FAIL", WIN_FW_002="WARN")).json()
    for url in (f"/api/reports/{scan['id']}/pdf", f"/api/exports/scan/{scan['id']}/pdf"):
        response = owner.get(url)
        assert response.status_code == 200 and response.content.startswith(b"%PDF"), url
    assert 'filename="cis-report-srv-b-' in owner.get(f"/api/reports/{scan['id']}/pdf").headers["content-disposition"]


def test_report_archive(register):
    owner = register()
    assert owner.post("/api/reports", json={"title": "Q1"}).status_code == 409
    scan = owner.post("/api/scans", json=scan_payload()).json()
    report = owner.post("/api/reports", json={"title": "Q1", "scan_id": scan["id"]}).json()["report"]
    assert report["status"] == "completed"
    assert owner.get(f"/api/reports/archive/{report['id']}/pdf").content.startswith(b"%PDF")


def test_exports_neutralize_formulas(register):
    owner = register()
    empty = load_workbook(io.BytesIO(owner.get("/api/exports/scans/excel").content))
    assert empty.active["A1"].value == "Scan Id"
    owner.post("/api/scans", json=scan_payload('=HYPERLINK("http://evil.test")'))
    assert "'=HYPERLINK" in owner.get("/api/exports/scans/csv").text
    sheet = load_workbook(io.BytesIO(owner.get("/api/exports/scans/excel").content)).active
    assert sheet["B2"].value.startswith("'=")


def test_python_scanner_download(client):
    archive = zipfile.ZipFile(io.BytesIO(client.get("/downloads/cis-scanner.zip").content))
    assert "cis-scanner/launcher.py" in archive.namelist()

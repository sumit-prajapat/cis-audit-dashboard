"""
routes/compliance.py — Compliance Mapping API
Maps CIS scan results onto NIST CSF, ISO 27001, PCI DSS and SOC 2 controls.

The mapping covers only the controls these checks give evidence for. A score here
describes that subset. It is not a certification result for the whole framework.
"""
from collections import defaultdict
from typing import Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from models import ScanCheck
from routes.auth import get_current_user
from services.posture_service import latest_scans

router = APIRouter()

ACCOUNT_POLICY = ["WIN-ACC-001", "WIN-ACC-002", "WIN-ACC-003", "WIN-ACC-004", "LNX-PWD-001", "LNX-PWD-002", "LNX-PWD-003"]
PRIVILEGED_ACCESS = ["WIN-USR-001", "WIN-USR-002", "WIN-USR-003", "WIN-SEC-002", "LNX-SSH-001", "LNX-SSH-003"]
REMOTE_ACCESS = ["WIN-RDP-001", "WIN-RDP-002", "LNX-SSH-001", "LNX-SSH-002", "LNX-SSH-003", "LNX-SSH-004", "LNX-SSH-005"]
FIREWALL = ["WIN-FW-001", "WIN-FW-002", "WIN-FW-003", "LNX-FW-001", "LNX-FW-002"]
MALWARE = ["WIN-AV-001", "WIN-AV-002"]
PATCHING = ["WIN-UPD-001"]
LOGGING = ["WIN-AUD-001", "WIN-AUD-002", "WIN-AUD-003"]
UNNEEDED_SERVICES = [
    "WIN-SVC-001", "WIN-SVC-002", "WIN-SVC-003", "WIN-SEC-003",
    "LNX-SVC-001", "LNX-SVC-002", "LNX-SVC-003", "LNX-SVC-004",
]
DISK_ENCRYPTION = ["WIN-SEC-001"]
SESSION_LOCK = ["WIN-SEC-004"]
SYSTEM_INTEGRITY = ["LNX-SYS-001", "LNX-SYS-002", "LNX-SYS-003", "LNX-SYS-004", "LNX-CRON-001"]

# framework -> control -> (what the control asks for, checks that give evidence)
FRAMEWORKS = {
    "NIST CSF": {
        "PR.AC-1": ("Identities and credentials are managed", ACCOUNT_POLICY),
        "PR.AC-3": ("Remote access is managed", REMOTE_ACCESS),
        "PR.AC-4": ("Access permissions follow least privilege", PRIVILEGED_ACCESS),
        "PR.DS-1": ("Data at rest is protected", DISK_ENCRYPTION),
        "PR.IP-1": ("A secure configuration baseline is maintained", SYSTEM_INTEGRITY + PATCHING),
        "PR.PT-1": ("Audit logs are recorded", LOGGING),
        "PR.PT-3": ("Systems provide only essential functions", UNNEEDED_SERVICES),
        "PR.PT-4": ("Networks are protected", FIREWALL),
        "DE.CM-4": ("Malicious code is detected", MALWARE),
    },
    "ISO 27001": {
        "A.9.2.3": ("Privileged access rights are managed", PRIVILEGED_ACCESS),
        "A.9.4.3": ("Passwords are managed", ACCOUNT_POLICY),
        "A.10.1.1": ("Cryptographic controls are used", DISK_ENCRYPTION),
        "A.11.2.8": ("Unattended equipment is protected", SESSION_LOCK),
        "A.12.2.1": ("Controls against malware are in place", MALWARE),
        "A.12.4.1": ("Events are logged", LOGGING),
        "A.12.6.1": ("Technical vulnerabilities are managed", PATCHING),
        "A.13.1.1": ("Networks are controlled", FIREWALL),
    },
    "PCI DSS": {
        "Req 1": ("Network security controls are in place", FIREWALL),
        "Req 2": ("Secure configurations are applied", UNNEEDED_SERVICES + SYSTEM_INTEGRITY),
        "Req 5": ("Systems are protected from malware", MALWARE),
        "Req 6": ("Systems are kept patched", PATCHING),
        "Req 8": ("Users are identified and authenticated", ACCOUNT_POLICY + ["LNX-SSH-002", "WIN-SEC-004"]),
        "Req 10": ("Access is logged and monitored", LOGGING),
    },
    "SOC 2": {
        "CC6.1": ("Logical access is restricted", ACCOUNT_POLICY + DISK_ENCRYPTION),
        "CC6.3": ("Access follows least privilege", PRIVILEGED_ACCESS),
        "CC6.6": ("Boundaries are protected from outside threats", FIREWALL + REMOTE_ACCESS),
        "CC6.8": ("Malicious software is prevented or detected", MALWARE),
        "CC7.1": ("Vulnerabilities and configuration changes are detected", PATCHING + SYSTEM_INTEGRITY),
        "CC7.2": ("System components are monitored", LOGGING),
    },
}


def _status_by_check(db: Session, org_id: str) -> Dict[str, list]:
    """check_id -> status on each device, from every device's newest scan."""
    scan_ids = [scan.id for scan in latest_scans(db, org_id)]
    statuses = defaultdict(list)
    if scan_ids:
        rows = db.query(ScanCheck.check_id, ScanCheck.status).filter(ScanCheck.scan_id.in_(scan_ids))
        for check_id, status in rows:
            if status != "SKIP":
                statuses[check_id].append(status)
    return statuses


def _percentage(passed: int, total: int) -> Optional[float]:
    return round(passed / total * 100, 2) if total else None


def _evaluate(framework: str, statuses: Dict[str, list]) -> Dict:
    controls = []
    for control, (title, check_ids) in FRAMEWORKS[framework].items():
        evidence = [status for check_id in check_ids for status in statuses.get(check_id, [])]
        passed = evidence.count("PASS")
        score = _percentage(passed, len(evidence))
        if score is None:
            state = "Not assessed"
        elif score == 100:
            state = "Compliant"
        elif score >= 50:
            state = "Partial"
        else:
            state = "Non-Compliant"
        controls.append({
            "control": control,
            "title": title,
            "mapped_checks": check_ids,
            "failing_checks": [
                check_id for check_id in check_ids if any(status != "PASS" for status in statuses.get(check_id, []))
            ],
            "score": score,
            "status": state,
            "passed": passed,
            "total": len(evidence),
        })
    assessed = [control for control in controls if control["score"] is not None]
    return {
        "framework": framework,
        "score": _percentage(sum(c["passed"] for c in assessed), sum(c["total"] for c in assessed)),
        "controls_compliant": sum(control["status"] == "Compliant" for control in assessed),
        "controls_assessed": len(assessed),
        "controls_mapped": len(controls),
        "controls": controls,
    }


@router.get("/compliance/overview")
def get_compliance_overview(current_user=Depends(get_current_user), db: Session = Depends(get_db)):
    """Every framework with its controls and the evidence behind each score."""
    statuses = _status_by_check(db, current_user.org_id)
    return {"frameworks": [_evaluate(framework, statuses) for framework in FRAMEWORKS]}


@router.get("/compliance/scores", response_model=Dict[str, float])
def get_compliance_scores(current_user=Depends(get_current_user), db: Session = Depends(get_db)):
    """One score per framework for the caller's organization."""
    statuses = _status_by_check(db, current_user.org_id)
    return {framework: _evaluate(framework, statuses)["score"] or 0.0 for framework in FRAMEWORKS}


@router.get("/compliance/{framework}/details")
def get_compliance_framework_details(
    framework: str,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Control-by-control breakdown of one framework."""
    if framework not in FRAMEWORKS:
        raise HTTPException(status_code=404, detail="Framework not found")
    return _evaluate(framework, _status_by_check(db, current_user.org_id))

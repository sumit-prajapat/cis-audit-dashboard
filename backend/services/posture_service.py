"""
Fleet posture: what the newest scan of each device says, and how that changed over time.

Every number shown on the dashboards comes from here, so pages cannot disagree.
"""
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Dict, List, Optional

from sqlalchemy import and_, func
from sqlalchemy.orm import Session, contains_eager

from models import Device, Scan, ScanCheck

SEVERITIES = ("critical", "high", "medium", "low")
SEVERITY_WEIGHTS = {"critical": 10, "high": 5, "medium": 2, "low": 1}
STALE_AFTER_DAYS = 30
SHEET_DEVICES = 15  # devices on the overview sheet, which shows every single check


def visible_devices(db: Session, org_id: str):
    return db.query(Device).filter(Device.org_id == org_id, Device.is_deleted.isnot(True))


def latest_scans(db: Session, org_id: str, before: Optional[datetime] = None) -> List[Scan]:
    """The newest scan of every device, in one query, with the device loaded."""
    ranked = (
        db.query(
            Scan.id.label("scan_id"),
            func.row_number()
            .over(partition_by=Scan.device_id, order_by=(Scan.created_at.desc(), Scan.id.desc()))
            .label("position"),
        )
        .join(Device, Device.id == Scan.device_id)
        .filter(Device.org_id == org_id, Device.is_deleted.isnot(True))
    )
    if before is not None:
        ranked = ranked.filter(Scan.created_at < before)
    ranked = ranked.subquery()
    return (
        db.query(Scan)
        .join(ranked, and_(ranked.c.scan_id == Scan.id, ranked.c.position == 1))
        .join(Device, Device.id == Scan.device_id)
        .options(contains_eager(Scan.device))
        .all()
    )


def scan_score(scan) -> float:
    return scan.compliance_score if scan.compliance_score is not None else (scan.score or 0.0)


def average(values) -> Optional[float]:
    values = list(values)
    return round(sum(values) / len(values), 1) if values else None


def risk_score(checks) -> float:
    """
    0 (nothing failing) to 100 (everything failing), weighted by severity.
    A warning counts half as much as a failure.
    """
    exposure = possible = 0.0
    for status, severity in checks:
        if status == "SKIP":
            continue
        weight = SEVERITY_WEIGHTS.get((severity or "").lower(), 0)
        possible += weight
        exposure += weight * {"FAIL": 1.0, "WARN": 0.5}.get(status, 0.0)
    return round(exposure / possible * 100, 1) if possible else 0.0


def build_trend(db: Session, org_id: str, days: int, now: datetime) -> List[Dict]:
    """
    Daily fleet posture. Each day uses the newest scan each device had by the end of that day,
    so a device that is not rescanned keeps counting. Days before the first scan are left out.
    """
    first_day = (now - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    current = {scan.device_id: scan for scan in latest_scans(db, org_id, before=first_day)}

    scans = (
        db.query(Scan)
        .join(Device)
        .filter(Device.org_id == org_id, Device.is_deleted.isnot(True), Scan.created_at >= first_day)
        .order_by(Scan.created_at, Scan.id)
        .all()
    )

    trend, position = [], 0
    for offset in range(days):
        day = first_day + timedelta(days=offset)
        day_end = day + timedelta(days=1)
        scans_today = 0
        while position < len(scans) and scans[position].created_at < day_end:
            current[scans[position].device_id] = scans[position]
            position += 1
            scans_today += 1
        if not current:
            continue
        fleet = current.values()
        trend.append({
            "date": day.date().isoformat(),
            "score": average(scan_score(scan) for scan in fleet),
            **{severity: sum(getattr(scan, f"{severity}_count") or 0 for scan in fleet) for severity in SEVERITIES},
            "devices": len(current),
            "scans": scans_today,
        })
    return trend


def build_findings(db: Session, scans: List[Scan]) -> Dict:
    """Group the open issues of the newest scans by check."""
    by_scan = {scan.id: scan for scan in scans}
    status_counts = dict.fromkeys(("PASS", "FAIL", "WARN", "SKIP"), 0)
    severity_counts = dict.fromkeys(SEVERITIES, 0)
    checks_by_device = defaultdict(list)
    results_by_device = defaultdict(dict)
    titles: Dict[str, str] = {}
    findings: Dict[str, Dict] = {}

    rows = (
        db.query(
            ScanCheck.scan_id, ScanCheck.check_id, ScanCheck.title, ScanCheck.status,
            ScanCheck.severity, ScanCheck.remediation,
        )
        .filter(ScanCheck.scan_id.in_(list(by_scan)))
        .all()
        if by_scan else []
    )
    for row in rows:
        scan = by_scan[row.scan_id]
        severity = (row.severity or "").lower()
        checks_by_device[scan.device_id].append((row.status, severity))
        results_by_device[scan.device_id][row.check_id] = row.status
        titles[row.check_id] = row.title
        if row.status in status_counts:
            status_counts[row.status] += 1
        if row.status == "FAIL" and severity in severity_counts:
            severity_counts[severity] += 1
        if row.status not in ("FAIL", "WARN"):
            continue
        finding = findings.setdefault(row.check_id, {
            "check_id": row.check_id,
            "title": row.title,
            "severity": severity,
            "remediation": row.remediation,
            "failing_devices": 0,
            "warning_devices": 0,
            "devices": [],
        })
        finding["failing_devices" if row.status == "FAIL" else "warning_devices"] += 1
        finding["devices"].append({
            "device_id": scan.device_id, "hostname": scan.hostname, "scan_id": scan.id, "status": row.status,
        })

    def priority(finding):
        weight = SEVERITY_WEIGHTS.get(finding["severity"], 0)
        return (-(finding["failing_devices"] > 0), -weight, -finding["failing_devices"], finding["check_id"])

    return {
        "status_counts": status_counts,
        "severity_counts": severity_counts,
        "findings": sorted(findings.values(), key=priority),
        "risk_by_device": {device_id: risk_score(checks) for device_id, checks in checks_by_device.items()},
        "results_by_device": results_by_device,
        "titles": titles,
    }


def build_sheet(device_rows: List[Dict], issues: Dict) -> Dict:
    """Every check of the devices most at risk, for the sheet on the overview."""
    rows = [
        {
            **{key: row[key] for key in ("device_id", "scan_id", "hostname", "os_type", "score", "scanned_at")},
            "checks": [
                {"check_id": check_id, "status": status}
                for check_id, status in sorted(issues["results_by_device"][row["device_id"]].items())
            ],
        }
        for row in device_rows[:SHEET_DEVICES]
    ]
    shown = {check["check_id"] for row in rows for check in row["checks"]}
    return {"rows": rows, "titles": {check_id: issues["titles"][check_id] for check_id in sorted(shown)}}


def build_overview(db: Session, org_id: str, days: int) -> Dict:
    now = datetime.utcnow()
    devices = visible_devices(db, org_id).all()
    scans = latest_scans(db, org_id)
    issues = build_findings(db, scans)
    trend = build_trend(db, org_id, days, now)
    stale_cutoff = now - timedelta(days=STALE_AFTER_DAYS)

    os_counts: Dict[str, int] = defaultdict(int)
    for device in devices:
        os_counts[device.os_type or "unknown"] += 1

    device_rows = [
        {
            "device_id": scan.device_id,
            "hostname": scan.hostname,
            "os_type": scan.os_type,
            "scan_id": scan.id,
            "score": scan_score(scan),
            "risk": issues["risk_by_device"].get(scan.device_id, 0.0),
            "failed": scan.failed_checks or 0,
            **{severity: getattr(scan, f"{severity}_count") or 0 for severity in SEVERITIES},
            "scanned_at": scan.created_at.isoformat(),
            "stale": scan.created_at < stale_cutoff,
        }
        for scan in scans
    ]
    device_rows.sort(key=lambda row: (-row["risk"], row["hostname"] or ""))

    score = average(scan_score(scan) for scan in scans)
    return {
        "generated_at": now.isoformat(),
        "days": days,
        "score": score,
        "score_change": round(score - trend[0]["score"], 1) if score is not None and len(trend) > 1 else None,
        "score_change_since": trend[0]["date"] if len(trend) > 1 else None,
        "devices": {
            "total": len(devices),
            "scanned": len(scans),
            "never_scanned": len(devices) - len(scans),
            "stale": sum(row["stale"] for row in device_rows),
            "stale_after_days": STALE_AFTER_DAYS,
            "by_os": [{"os_type": name, "count": count} for name, count in sorted(os_counts.items())],
        },
        "severity": issues["severity_counts"],
        "checks": issues["status_counts"],
        "trend": trend,
        "findings": issues["findings"],
        "device_posture": device_rows,
        "sheet": build_sheet(device_rows, issues),
    }

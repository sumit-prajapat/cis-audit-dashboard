from datetime import datetime, timedelta
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session, joinedload, selectinload

from config_env import ENFORCE_DEVICE_LIMITS
from database import get_db
from models import Device, Organization, Scan, ScanCheck, User
from routes.auth import _audit, get_current_user, get_scan_submitter
from schemas import ScanCreate, ScanOut, ScanSummary
from services.notification_service import notify_scan
from services.posture_service import (
    SEVERITIES, average, latest_scans, risk_score, scan_score, visible_devices,
)

router = APIRouter()


def _get_device_or_404(db: Session, device_id: str, org_id: str) -> Device:
    device = visible_devices(db, org_id).filter(Device.id == device_id).first()
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
    return device


@router.post("/scans", response_model=ScanOut, status_code=201)
def submit_scan(
    payload: ScanCreate,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_scan_submitter),
):
    """Receive scan results from the scanner agent."""
    now = datetime.utcnow()
    org = db.query(Organization).filter(Organization.id == current_user.org_id).first()
    device = (
        db.query(Device)
        .filter(Device.hostname == payload.device.hostname, Device.org_id == org.id)
        .first()
    )

    uses_new_slot = device is None or not device.is_active or device.is_deleted
    if ENFORCE_DEVICE_LIMITS and uses_new_slot and org.is_at_device_limit():
        raise HTTPException(
            status_code=402,
            detail=(
                f"Your {org.get_plan_label()} plan covers {org.device_limit} "
                f"device{'s' if org.device_limit != 1 else ''}. Remove a device or upgrade to scan another."
            ),
        )

    if device is None:
        device = Device(hostname=payload.device.hostname, org_id=org.id, first_seen=now)
        db.add(device)
    device.os_type = payload.device.os_type or device.os_type
    device.os_version = payload.device.os_version or device.os_version
    device.ip_address = payload.device.ip_address or device.ip_address
    device.agent_status = "active"
    device.is_active = True
    device.is_deleted = False
    device.last_seen = now
    db.flush()

    previous = db.query(Scan).filter(Scan.device_id == device.id).order_by(Scan.created_at.desc(), Scan.id.desc()).first()
    passed_before = {
        check_id for check_id, in db.query(ScanCheck.check_id).filter(ScanCheck.scan_id == previous.id, ScanCheck.status == "PASS")
    } if previous else set()
    new_problems = [r.title for r in payload.results if r.status.value == "FAIL" and r.check_id in passed_before]

    statuses = [result.status.value for result in payload.results]
    passed, failed, warnings, skipped = (statuses.count(s) for s in ("PASS", "FAIL", "WARN", "SKIP"))
    total = len(statuses)
    applicable = total - skipped  # a check that does not apply should not lower the score
    score = round(passed / applicable * 100, 2) if applicable else 0.0
    failures = {
        severity: sum(
            1 for result in payload.results
            if result.status.value == "FAIL" and result.severity.value == severity
        )
        for severity in SEVERITIES
    }

    scan = Scan(
        device_id=device.id,
        compliance_score=score,
        score=score,
        total_checks=total,
        passed_checks=passed,
        failed_checks=failed,
        warned_checks=warnings,
        skipped_checks=skipped,
        passed=passed,
        failed=failed,
        warnings=warnings,
        status="completed",
        **{f"{severity}_count": count for severity, count in failures.items()},
        checks=[
            ScanCheck(
                check_id=result.check_id,
                title=result.title,
                description=result.description,
                status=result.status.value,
                severity=result.severity.value,
                actual_value=result.actual_value,
                expected_value=result.expected_value,
                remediation=result.remediation,
            )
            for result in payload.results
        ],
    )
    db.add(scan)

    device.compliance_score = score
    device.risk_score = risk_score((r.status.value, r.severity.value) for r in payload.results)
    for severity, count in failures.items():
        setattr(device, f"{severity}_findings", count)
    device.last_scan_timestamp = now
    device.last_scan_status = "completed"

    db.flush()
    _audit(db, action="scan.submitted", resource_type="scan", org_id=org.id, user_id=current_user.id, resource_id=scan.id, request=request, details={"name": device.hostname, "score": score})
    db.commit()
    db.refresh(scan)

    managers = [
        email for email, in db.query(User.email).filter(User.org_id == org.id, User.role.in_(("owner", "admin")), User.is_active.is_(True))
    ] if new_problems else []
    # After the response, so a slow webhook cannot hold up or fail the upload.
    background_tasks.add_task(
        notify_scan, dict(org.settings or {}), managers, device.hostname, scan.id, score, failures["critical"], new_problems
    )
    return scan


@router.get("/scans", response_model=List[ScanSummary])
def list_scans(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return (
        db.query(Scan)
        .join(Device)
        .options(joinedload(Scan.device))
        .filter(Device.org_id == current_user.org_id)
        .order_by(Scan.created_at.desc(), Scan.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get("/scans/compliance-metrics")
def get_org_compliance_metrics(
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scans = latest_scans(db, current_user.org_id)
    recent_scans = (
        db.query(Scan)
        .join(Device)
        .filter(Device.org_id == current_user.org_id)
        .order_by(Scan.created_at.desc())
        .limit(5)
        .all()
    )
    return {
        "org_compliance_score": average(scan_score(scan) for scan in scans) or 0.0,
        "passed_checks": sum(scan.passed_checks or 0 for scan in scans),
        "failed_checks": sum(scan.failed_checks or 0 for scan in scans),
        **{f"{severity}_findings": sum(getattr(scan, f"{severity}_count") or 0 for scan in scans) for severity in SEVERITIES},
        "total_devices": visible_devices(db, current_user.org_id).count(),
        "total_scans": len(scans),
        "recent_scans": [
            {
                "id": scan.id,
                "device_id": scan.device_id,
                "score": scan_score(scan),
                "compliance_score": scan_score(scan),
                "passed_checks": scan.passed_checks,
                "failed_checks": scan.failed_checks,
                "scanned_at": scan.created_at.isoformat(),
            }
            for scan in recent_scans
        ],
    }


@router.get("/scans/{scan_id}", response_model=ScanOut)
def get_scan(scan_id: str, current_user=Depends(get_current_user), db: Session = Depends(get_db)):
    scan = (
        db.query(Scan)
        .join(Device)
        .options(joinedload(Scan.device), selectinload(Scan.checks))
        .filter(Scan.id == scan_id, Device.org_id == current_user.org_id)
        .first()
    )
    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found")
    return scan


def _serialize_device(device: Device, last_scan: Optional[Scan]) -> dict:
    return {
        "id": device.id,
        "hostname": device.hostname,
        "os_type": device.os_type,
        "os_version": device.os_version,
        "ip_address": device.ip_address,
        "mac_address": device.mac_address,
        "is_active": device.is_active,
        "agent_status": device.agent_status,
        "compliance_score": device.compliance_score,
        "risk_score": device.risk_score,
        "critical_findings": device.critical_findings or 0,
        "high_findings": device.high_findings or 0,
        "medium_findings": device.medium_findings or 0,
        "low_findings": device.low_findings or 0,
        "last_score": scan_score(last_scan) if last_scan else None,
        "last_scan": last_scan.created_at.isoformat() if last_scan else None,
        "last_scan_id": last_scan.id if last_scan else None,
        "last_scan_status": device.last_scan_status,
        "last_seen": device.last_seen.isoformat() if device.last_seen else None,
    }


@router.get("/devices")
def list_devices(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    os_type: Optional[str] = None,
    is_active: Optional[str] = None,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = visible_devices(db, current_user.org_id)
    if os_type:
        query = query.filter(Device.os_type == os_type)
    if is_active not in (None, ""):
        active_filter = is_active.lower()
        if active_filter not in {"true", "false"}:
            raise HTTPException(status_code=400, detail="is_active must be true or false")
        query = query.filter(Device.is_active == (active_filter == "true"))

    devices = query.order_by(Device.created_at.desc()).offset(skip).limit(limit).all()
    newest = {scan.device_id: scan for scan in latest_scans(db, current_user.org_id)}
    return [_serialize_device(device, newest.get(device.id)) for device in devices]


@router.get("/devices/stats")
def device_stats(
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    devices = visible_devices(db, current_user.org_id).all()
    active_devices = sum(1 for device in devices if device.is_active)

    breakdown = {}
    for device in devices:
        breakdown[device.os_type] = breakdown.get(device.os_type, 0) + 1

    return {
        "total_devices": len(devices),
        "active_devices": active_devices,
        "offline_devices": len(devices) - active_devices,
        "os_breakdown": [{"os_type": os_type, "count": count} for os_type, count in sorted(breakdown.items())],
    }


@router.get("/devices/{device_id}")
def get_device(
    device_id: str,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    device = _get_device_or_404(db, device_id, current_user.org_id)
    last_scan = db.query(Scan).filter(Scan.device_id == device.id).order_by(Scan.created_at.desc()).first()
    return _serialize_device(device, last_scan)


@router.delete("/devices/{device_id}")
def remove_device(
    device_id: str,
    request: Request,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Take a device out of the fleet and free its plan slot.
    Its scans stay in the history, and scanning it again brings it back.
    """
    if current_user.role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Only owners and admins can remove devices")
    device = _get_device_or_404(db, device_id, current_user.org_id)
    device.is_deleted = True
    device.is_active = False
    _audit(db, action="device.removed", resource_type="device", org_id=current_user.org_id, user_id=current_user.id, resource_id=device.id, request=request, details={"name": device.hostname})
    db.commit()
    return {"message": f"{device.hostname} removed"}


@router.get("/devices/{device_id}/scans", response_model=List[ScanSummary])
def get_device_scans(
    device_id: str,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    device = _get_device_or_404(db, device_id, current_user.org_id)
    return (
        db.query(Scan)
        .options(joinedload(Scan.device))
        .filter(Scan.device_id == device.id)
        .order_by(Scan.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get("/devices/{device_id}/compliance-trend")
def get_compliance_trend(
    device_id: str,
    days: int = Query(30, ge=1, le=365),
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    device = _get_device_or_404(db, device_id, current_user.org_id)
    cutoff = datetime.utcnow() - timedelta(days=days)
    scans = (
        db.query(Scan)
        .filter(Scan.device_id == device.id, Scan.created_at >= cutoff)
        .order_by(Scan.created_at.asc())
        .all()
    )
    return [
        {
            "date": scan.created_at.isoformat(),
            "score": scan_score(scan),
            "passed": scan.passed_checks,
            "failed": scan.failed_checks,
        }
        for scan in scans
    ]

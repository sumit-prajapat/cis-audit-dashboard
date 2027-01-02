"""
Export Routes - API endpoints for generating and downloading reports
"""
from datetime import datetime
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session, joinedload

from database import get_db
from models import Scan, Device
from routes.auth import get_current_user
from services.export_service import ExportService

router = APIRouter()

EXCEL_COLUMNS = [
    "Scan ID", "Device", "OS Type", "Date", "Score", "Total", "Passed", "Failed",
    "Critical", "High", "Medium", "Low", "Status",
]


@router.get("/exports/scans/csv")
def export_scans_csv(
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Export all organization scans as CSV"""
    
    # Get all scans for organization
    scans = (
        db.query(Scan)
        .join(Device)
        .options(joinedload(Scan.device))
        .filter(Device.org_id == current_user.org_id)
        .order_by(Scan.created_at.desc())
        .limit(1000)  # Limit to prevent huge files
        .all()
    )
    
    # Format scan data
    scan_data = []
    for scan in scans:
        device = scan.device
        scan_data.append({
            'id': str(scan.id),
            'device': {'hostname': device.hostname if device else '', 'os_type': device.os_type if device else ''},
            'created_at': scan.created_at.isoformat() if scan.created_at else '',
            'compliance_score': scan.compliance_score or scan.score or 0,
            'total_checks': scan.total_checks,
            'passed_checks': scan.passed_checks or scan.passed,
            'failed_checks': scan.failed_checks or scan.failed,
            'critical_count': scan.critical_count or 0,
            'high_count': scan.high_count or 0,
            'medium_count': scan.medium_count or 0,
            'low_count': scan.low_count or 0,
            'status': scan.status,
        })
    
    # Generate CSV
    csv_output = ExportService.generate_compliance_report_csv(scan_data)
    
    # Return as downloadable file
    filename = f"scans_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    return StreamingResponse(
        iter([csv_output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


@router.get("/exports/scans/excel")
def export_scans_excel(
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Export all organization scans as Excel"""
    
    # Get all scans for organization
    scans = (
        db.query(Scan)
        .join(Device)
        .options(joinedload(Scan.device))
        .filter(Device.org_id == current_user.org_id)
        .order_by(Scan.created_at.desc())
        .limit(1000)
        .all()
    )
    
    # Format scan data
    scan_data = []
    for scan in scans:
        device = scan.device
        scan_data.append({
            'Scan ID': str(scan.id)[:8],
            'Device': device.hostname if device else '',
            'OS Type': device.os_type if device else '',
            'Date': scan.created_at.strftime('%Y-%m-%d %H:%M') if scan.created_at else '',
            'Score': f"{scan.compliance_score or scan.score or 0}%",
            'Total': scan.total_checks,
            'Passed': scan.passed_checks or scan.passed,
            'Failed': scan.failed_checks or scan.failed,
            'Critical': scan.critical_count or 0,
            'High': scan.high_count or 0,
            'Medium': scan.medium_count or 0,
            'Low': scan.low_count or 0,
            'Status': scan.status,
        })
    
    # Generate Excel
    excel_output = ExportService.generate_excel(scan_data, sheet_name="Compliance Scans", headers=EXCEL_COLUMNS)
    
    # Return as downloadable file
    filename = f"scans_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    return StreamingResponse(
        iter([excel_output.getvalue()]),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

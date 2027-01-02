"""
Export Service - CSV and Excel files
"""
import csv
import io
from datetime import datetime
from typing import List, Dict, Any
from openpyxl import Workbook
from openpyxl.styles import Font


def spreadsheet_safe(value: Any) -> Any:
    """
    Stop a spreadsheet from running text as a formula.
    Hostnames come from scanned machines, so "=HYPERLINK(...)" is a possible value.
    """
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


class ExportService:
    """Service for exporting data in various formats"""
    
    @staticmethod
    def generate_csv(data: List[Dict[str, Any]], headers: List[str]) -> io.StringIO:
        """Generate CSV file from data"""
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=headers)
        writer.writeheader()
        writer.writerows({key: spreadsheet_safe(value) for key, value in row.items()} for row in data)
        output.seek(0)
        return output
    
    @staticmethod
    def generate_excel(data: List[Dict[str, Any]], sheet_name: str = "Report", headers: List[str] = None) -> io.BytesIO:
        """Generate Excel file from data"""
        wb = Workbook()
        ws = wb.active
        ws.title = sheet_name
        
        # Add headers
        headers = headers or (list(data[0].keys()) if data else [])
        for col_idx, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col_idx, value=header.replace('_', ' ').title())
            cell.font = Font(bold=True)
        
        # Add data
        for row_idx, row_data in enumerate(data, 2):
            for col_idx, header in enumerate(headers, 1):
                value = row_data.get(header, "")
                # Format datetime objects
                if isinstance(value, datetime):
                    value = value.strftime("%Y-%m-%d %H:%M:%S")
                ws.cell(row=row_idx, column=col_idx, value=spreadsheet_safe(value))
        
        # Auto-adjust column widths
        for column in ws.columns:
            column_letter = column[0].column_letter
            max_length = max(len(str(cell.value or "")) for cell in column)
            adjusted_width = min(max_length + 2, 50)
            ws.column_dimensions[column_letter].width = adjusted_width
        
        ws.freeze_panes = "A2"  # the header stays in view
        ws.auto_filter.ref = ws.dimensions

        # Save to bytes
        output = io.BytesIO()
        wb.save(output)
        output.seek(0)
        return output
    
    @staticmethod
    def generate_compliance_report_csv(scans: List[Dict[str, Any]]) -> io.StringIO:
        """Generate CSV report for compliance data"""
        headers = [
            'scan_id', 'device_hostname', 'device_os_type', 'scan_date',
            'compliance_score', 'total_checks', 'passed_checks', 'failed_checks',
            'critical_count', 'high_count', 'medium_count', 'low_count', 'status'
        ]
        
        # Format data
        formatted_data = []
        for scan in scans:
            formatted_data.append({
                'scan_id': scan.get('id', ''),
                'device_hostname': scan.get('device', {}).get('hostname', ''),
                'device_os_type': scan.get('device', {}).get('os_type', ''),
                'scan_date': scan.get('created_at', ''),
                'compliance_score': scan.get('compliance_score', 0),
                'total_checks': scan.get('total_checks', 0),
                'passed_checks': scan.get('passed_checks', 0),
                'failed_checks': scan.get('failed_checks', 0),
                'critical_count': scan.get('critical_count', 0),
                'high_count': scan.get('high_count', 0),
                'medium_count': scan.get('medium_count', 0),
                'low_count': scan.get('low_count', 0),
                'status': scan.get('status', ''),
            })
        
        return ExportService.generate_csv(formatted_data, headers)

"""
Download routes for CIS scanner launchers.
Serves portable executables for Windows and Linux.
"""

import io
import zipfile
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, Response
from pathlib import Path

router = APIRouter()

# Path to downloads directory
DOWNLOADS_DIR = Path(__file__).parent.parent / "downloads"
AGENT_DIR = Path(__file__).parent.parent / "agent"
AGENT_FILES = ("launcher.py", "checks/__init__.py", "checks/linux.py", "checks/windows.py")


@router.get("/downloads/cis-scanner.zip")
def download_python_scanner():
    """The scanner as Python source, for Linux and for anyone who wants to read it before running it."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in AGENT_FILES:
            archive.write(AGENT_DIR / name, f"cis-scanner/{name}")
    return Response(
        buffer.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": "attachment; filename=cis-scanner.zip"},
    )


@router.get("/downloads/cis-scanner-windows.exe")
async def download_windows_launcher():
    """Download Windows launcher executable."""
    file_path = DOWNLOADS_DIR / "cis-scanner-windows.exe"
    
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Windows launcher not found. Please build it first.")
    
    return FileResponse(
        path=str(file_path),
        media_type="application/octet-stream",
        filename="cis-scanner-windows.exe",
        headers={
            "Content-Disposition": "attachment; filename=cis-scanner-windows.exe",
            "X-Content-Type-Options": "nosniff",
        }
    )


@router.get("/downloads/cis-scanner-linux")
async def download_linux_launcher():
    """Download Linux launcher executable."""
    file_path = DOWNLOADS_DIR / "cis-scanner-linux"
    
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Linux launcher not found. Build on Linux system.")
    
    return FileResponse(
        path=str(file_path),
        media_type="application/octet-stream",
        filename="cis-scanner-linux",
        headers={
            "Content-Disposition": "attachment; filename=cis-scanner-linux",
            "X-Content-Type-Options": "nosniff",
        }
    )


@router.get("/downloads/info")
async def get_download_info():
    """
    Get information about available downloads.
    """
    windows_exists = (DOWNLOADS_DIR / "cis-scanner-windows.exe").exists()
    linux_exists = (DOWNLOADS_DIR / "cis-scanner-linux").exists()
    
    windows_size = 0
    linux_size = 0
    
    if windows_exists:
        windows_size = (DOWNLOADS_DIR / "cis-scanner-windows.exe").stat().st_size
    
    if linux_exists:
        linux_size = (DOWNLOADS_DIR / "cis-scanner-linux").stat().st_size
    
    return {
        "windows": {
            "available": windows_exists,
            "filename": "cis-scanner-windows.exe",
            "size_bytes": windows_size,
            "size_mb": round(windows_size / 1024 / 1024, 2) if windows_size > 0 else 0,
            "download_url": "/downloads/cis-scanner-windows.exe"
        },
        "linux": {
            "available": linux_exists,
            "filename": "cis-scanner-linux",
            "size_bytes": linux_size,
            "size_mb": round(linux_size / 1024 / 1024, 2) if linux_size > 0 else 0,
            "download_url": "/downloads/cis-scanner-linux"
        },
        "python": {
            "available": True,
            "filename": "cis-scanner.zip",
            "download_url": "/downloads/cis-scanner.zip"
        }
    }

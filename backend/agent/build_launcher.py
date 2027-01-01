"""
Build the scanner program for the system this runs on, and publish it in backend/downloads.

    pip install -r requirements.txt pyinstaller
    python build_launcher.py

PyInstaller cannot build for another system: build the Windows program on Windows and the
Linux program on Linux.
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

AGENT_DIR = Path(__file__).resolve().parent
DOWNLOADS_DIR = AGENT_DIR.parent / "downloads"

if sys.platform == "win32":
    NAME, FILE_NAME, CHECKS = "cis-scanner-windows", "cis-scanner-windows.exe", "checks.windows"
elif sys.platform.startswith("linux"):
    NAME = FILE_NAME = "cis-scanner-linux"
    CHECKS = "checks.linux"
else:
    sys.exit("The scanner supports Windows and Linux only.")


def main() -> None:
    with tempfile.TemporaryDirectory() as work:
        subprocess.run(
            [
                sys.executable, "-m", "PyInstaller", "--onefile", "--console", "--noconfirm",
                "--name", NAME, "--hidden-import", CHECKS, "--paths", str(AGENT_DIR),
                "--distpath", f"{work}/dist", "--workpath", f"{work}/build", "--specpath", work,
                str(AGENT_DIR / "launcher.py"),
            ],
            check=True,
        )
        built = Path(work, "dist", FILE_NAME)
        subprocess.run([str(built), "--help"], check=True, timeout=60)  # never publish one that cannot start
        DOWNLOADS_DIR.mkdir(exist_ok=True)
        shutil.copy2(built, DOWNLOADS_DIR / FILE_NAME)
    print(f"Published {DOWNLOADS_DIR / FILE_NAME}")


if __name__ == "__main__":
    main()

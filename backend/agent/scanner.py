"""
CIS Audit Agent — scanner.py
Entry point. Detects the OS, runs the right checks, and sends results to the API.
Run this script on any machine you want to audit.
"""

import platform
import socket
import json
import argparse
import os
import sys
from datetime import datetime
from reporter import login_for_token, send_results

DASHBOARD_URL = os.getenv("CIS_DASHBOARD_URL", "https://cis-audit-dashboard.vercel.app").rstrip("/")

# Keep going when the console cannot show an emoji, for example when output goes to a file
for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(errors="replace")


def ask(question):
    """Like input(), but returns "" when nobody can answer, for example in a scheduled task."""
    try:
        return input(question).strip()
    except (EOFError, RuntimeError):
        return ""


def finish(code=0):
    """Keep the window open for people who started the scanner with a double click, then exit."""
    ask("Press Enter to exit...")
    sys.exit(code)


def parse_args():
    parser = argparse.ArgumentParser(description="Run CIS checks and upload results to the dashboard.")
    parser.add_argument("--email", help="Dashboard account email. Used to log in before uploading.")
    parser.add_argument("--password", help="Dashboard account password. Used to log in before uploading.")
    parser.add_argument("--token", help="Dashboard access token. Alternative to --email/--password.")
    parser.add_argument("--api-url", help="Dashboard API URL, for example http://localhost:8000.")
    parser.add_argument("--interactive", "-i", action="store_true", help="Prompt for token interactively")
    return parser.parse_args()


def get_ip_address():
    """Return the address this machine uses on its network, or None when it is offline."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 80))  # A UDP connect only picks a route. Nothing is sent.
            return s.getsockname()[0]
    except OSError:
        return None


def get_os_version():
    """Return a readable version such as "11 (10.0.26100)" or "Ubuntu 24.04 LTS"."""
    if platform.system() == "Windows":
        # Windows 11 still calls itself version 10. Only the build number tells them apart.
        build = sys.getwindowsversion().build
        release = "11" if platform.release() == "10" and build >= 22000 else platform.release()
        return f"{release} ({platform.version()})"
    try:
        return platform.freedesktop_os_release()["PRETTY_NAME"]
    except (OSError, KeyError, AttributeError):
        return platform.release()


def get_device_info():
    """Collect basic info about the machine being scanned."""
    return {
        "hostname": socket.gethostname(),
        "os_type": "windows" if platform.system() == "Windows" else "linux",
        "os_version": get_os_version(),
        "ip_address": get_ip_address(),
    }


def calculate_score(results):
    """Calculate overall compliance score as a percentage."""
    # Skipped checks do not apply to this device. The dashboard leaves them out as well.
    total = sum(1 for r in results if r["status"] != "SKIP")
    if total == 0:
        return 0.0
    passed = sum(1 for r in results if r["status"] == "PASS")
    return round((passed / total) * 100, 2)


def save_backup(device, score, results):
    """Save scan results locally when upload cannot complete."""
    backup = {
        "device": device,
        "score": score,
        "scanned_at": datetime.now().isoformat(),
        "results": results,
    }
    with open("scan_backup.json", "w") as f:
        json.dump(backup, f, indent=2)
    print("Backup saved to scan_backup.json\n")


def print_summary(results, score):
    """Print a nice summary table to the terminal."""
    passed  = sum(1 for r in results if r["status"] == "PASS")
    failed  = sum(1 for r in results if r["status"] == "FAIL")
    warned  = sum(1 for r in results if r["status"] == "WARN")

    print("\n" + "=" * 60)
    print("         CIS BENCHMARK AUDIT RESULTS")
    print("=" * 60)
    print(f"  Total Checks : {len(results)}")
    print(f"  ✅ Passed    : {passed}")
    print(f"  ❌ Failed    : {failed}")
    print(f"  ⚠️  Warnings  : {warned}")
    print(f"  📊 Score     : {score}%")
    print("=" * 60)

    print("\n  FAILED / WARNING CHECKS:")
    print("-" * 60)
    for r in results:
        if r["status"] in ("FAIL", "WARN"):
            icon = "❌" if r["status"] == "FAIL" else "⚠️ "
            print(f"  {icon} [{r['severity'].upper()}] {r['title']}")
            print(f"       Expected : {r['expected_value']}")
            print(f"       Found    : {r['actual_value']}")
            print()


def get_token_interactive():
    """Prompt user for authentication token."""
    print("\n" + "=" * 60)
    print("        CIS AUDIT QUICK SCAN")
    print("=" * 60)
    print(f"  Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"  Host: {socket.gethostname()}")
    print(f"  OS:   {platform.system()} — {get_os_version()}")
    print(f"  IP:   {get_ip_address() or 'Offline'}")
    print("=" * 60)
    print()
    print("❌ No authentication token found!")
    print()
    print("To authenticate, either:")
    print("  1. Set the CIS_TOKEN environment variable")
    print("  2. Pass --token YOUR_TOKEN")
    print()
    print(f"Get a token from: {DASHBOARD_URL}/quick-scan")
    print()
    
    # Ask if user wants to enter token now
    response = ask("Would you like to enter your token now? (y/n): ").lower()
    if response == 'y' or response == 'yes':
        token = ask("\nPaste your authentication token: ")
        if token:
            return token
        else:
            print("❌ No token entered.")
            return None
    else:
        return None


def main():
    args = parse_args()
    if args.api_url:
        os.environ["CIS_API_URL"] = args.api_url.rstrip("/")

    # Set default API URL if not set
    if not os.getenv("CIS_API_URL"):
        os.environ["CIS_API_URL"] = "https://cis-audit-api.onrender.com"

    # Step 1: Get authentication token
    # Try multiple sources: --token flag, CIS_TOKEN env, CIS_AUTH_TOKEN env
    token = (
        args.token 
        or os.getenv("CIS_TOKEN")  # Check CIS_TOKEN (used by web UI)
        or os.getenv("CIS_AUTH_TOKEN")  # Check CIS_AUTH_TOKEN (legacy)
    )
    
    # If no token and email/password provided, try login
    if not token and args.email and args.password:
        print("\n🔐 Logging in to dashboard API...")
        token = login_for_token(args.email, args.password)
        if not token:
            print("❌ Login failed. Check your credentials.")
            finish(1)
    
    # If still no token and interactive mode OR no token at all, prompt
    if not token:
        token = get_token_interactive()
        if not token:
            print("\n❌ Cannot proceed without authentication token.")
            finish(1)

    print("\n🛡️  CIS Audit Agent Starting...")
    print(f"   Time     : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    # Step 2 — Get device info
    device = get_device_info()
    print(f"   Hostname : {device['hostname']}")
    print(f"   OS       : {device['os_type']} — {device['os_version']}")
    print(f"   IP       : {device['ip_address'] or 'Offline'}")
    print("\n🔍 Running CIS checks...\n")

    # Step 3 — Run the right checks based on OS
    try:
        if device["os_type"] == "windows":
            from checks.windows import run_windows_checks
            results = run_windows_checks()
        else:
            from checks.linux import run_linux_checks
            results = run_linux_checks()
    except Exception as e:
        print(f"❌ Error running checks: {e}")
        finish(1)

    # Step 4 — Calculate score
    score = calculate_score(results)

    # Step 5 — Print summary to terminal
    print_summary(results, score)

    # Step 6 — Send results to the API
    print("\n📤 Sending results to dashboard API...")
    success = send_results(device, results, token=token)

    if success:
        print(f"✅ Results saved! View your dashboard: {DASHBOARD_URL}/scans\n")
    else:
        print("⚠️  Could not upload results.\n")
        save_backup(device, score, results)
    
    finish(0 if success else 1)


if __name__ == "__main__":
    main()

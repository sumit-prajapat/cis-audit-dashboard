"""
The downloadable scanner: one file that build_launcher.py turns into a program.
The token comes from --token, CIS_TOKEN, a .cis-token file next to the program, or a question.
"""

import argparse
import platform
import socket
import json
import sys
import os
import webbrowser
from datetime import datetime

# Keep going when the console cannot show an emoji, for example when output goes to a file
for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(errors="replace")

# Try to import requests, if not available, provide installation instructions
try:
    import requests
except ImportError:
    print("❌ Missing 'requests' library.")
    print("Please install: pip install requests")
    sys.exit(1)


def ask(question):
    """Like input(), but returns "" when nobody can answer, for example in a scheduled task."""
    try:
        return input(question).strip()
    except (EOFError, RuntimeError):
        return ""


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


def run_checks():
    """Run CIS checks based on detected OS."""
    device = get_device_info()
    
    if device["os_type"] == "windows":
        from checks.windows import run_windows_checks
        return run_windows_checks()
    else:
        from checks.linux import run_linux_checks
        return run_linux_checks()


def calculate_score(results):
    """Calculate overall compliance score as a percentage."""
    # Skipped checks do not apply to this device. The dashboard leaves them out as well.
    total = sum(1 for r in results if r["status"] != "SKIP")
    if total == 0:
        return 0.0
    passed = sum(1 for r in results if r["status"] == "PASS")
    return round((passed / total) * 100, 2)


def find_token():
    """Return the token from the environment or a .cis-token file, or None."""
    # Check environment first
    token = os.getenv("CIS_TOKEN") or os.getenv("CIS_AUTH_TOKEN")
    if token:
        return token
    
    # Check for token file (created by dashboard download)
    # In the packaged .exe, __file__ is in a temporary folder, so look next to the .exe itself
    program = sys.executable if getattr(sys, "frozen", False) else __file__
    token_file = os.path.join(os.path.dirname(os.path.abspath(program)), ".cis-token")
    if os.path.exists(token_file):
        with open(token_file, "r") as f:
            return f.read().strip()
    
    return None


def send_results(device, results, api_url, token):
    """POST scan results to the backend API."""
    payload = {
        "device": device,
        "results": results,
    }
    
    headers = {"Authorization": f"Bearer {token}"}
    
    try:
        # A sleeping Render server can take about a minute to answer the first request
        response = requests.post(
            f"{api_url}/api/scans",
            json=payload,
            headers=headers,
            timeout=(15, 120),
        )
        if response.status_code == 201:
            data = response.json()
            return True, data
        else:
            return False, f"API returned {response.status_code}: {response.text}"
    except Exception as e:
        return False, f"Error: {e}"


def get_token_interactive():
    """Prompt user for token if not found."""
    print("\n❌ No authentication token found!")
    print("\nTo authenticate, either:")
    print("  1. Save the token as .cis-token next to this program")
    print("  2. Set CIS_TOKEN environment variable")
    print("  3. Pass --token flag")
    print("\nExample:")
    print("  cis-scanner-windows.exe --token YOUR_TOKEN")
    print()
    
    response = ask("Would you like to enter your token now? (y/n): ").lower()
    if response in ['y', 'yes']:
        print("\n📋 Paste your authentication token below:")
        print('   (Get it from "Scan a device" in the dashboard)')
        print()
        token = ask("Token: ")
        if token:
            return token
        else:
            print("❌ No token entered.")
            return None
    return None


def main():
    """Main launcher entry point."""
    
    # Configuration
    API_URL = os.getenv("CIS_API_URL", "https://cis-audit-api.onrender.com").rstrip("/")
    DASHBOARD_URL = os.getenv("CIS_DASHBOARD_URL", "https://cis-audit-dashboard.vercel.app")
    
    print("\n" + "="*60)
    print("  🛡️  CIS AUDIT QUICK SCAN")
    print("="*60)
    print(f"  Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    # Get device info
    device = get_device_info()
    print(f"  Host: {device['hostname']}")
    print(f"  OS:   {device['os_type']} — {device['os_version']}")
    print(f"  IP:   {device['ip_address'] or 'Offline'}")
    print("="*60)
    
    # Get authentication token
    token = find_token()
    
    # If no token found, prompt user
    if not token:
        token = get_token_interactive()
        if not token:
            print("\n⚠️  Cannot proceed without authentication.")
            print(f"\n🌐 Get your token from: {DASHBOARD_URL}/quick-scan")
            print("\n" + "="*60)
            ask("\nPress Enter to exit...")
            sys.exit(1)
    
    print("\n✅ Authentication token found")
    
    # Run checks
    print("\n🔍 Running CIS checks...")
    print("   This may take 30-60 seconds...\n")
    try:
        results = run_checks()
    except Exception as e:
        print(f"\n❌ Error running checks: {e}")
        import traceback
        traceback.print_exc()
        ask("\nPress Enter to exit...")
        sys.exit(1)
    
    # Calculate score
    score = calculate_score(results)
    total = len(results)
    passed = sum(1 for r in results if r["status"] == "PASS")
    failed = sum(1 for r in results if r["status"] == "FAIL")
    warned = sum(1 for r in results if r["status"] == "WARN")
    
    # Print summary
    print("\n" + "="*60)
    print("  📊 SCAN COMPLETE")
    print("="*60)
    print(f"  Total Checks: {total}")
    print(f"  ✅ Passed:    {passed}")
    print(f"  ❌ Failed:    {failed}")
    print(f"  ⚠️  Warnings:  {warned}")
    print(f"  📈 Score:     {score}%")
    print("="*60)
    
    # Send to API
    print("\n📤 Uploading results to dashboard...")
    success, result = send_results(device, results, API_URL, token)
    
    if success:
        scan_id = result.get('id', 'unknown')
        scan_score = result.get('score', score)
        print(f"✅ Success! Scan ID: {scan_id}")
        print("\n🌐 View results:")
        print(f"   {DASHBOARD_URL}/scans")
        print(f"\n📊 Your Score: {scan_score}%")
        print(f"   Passed: {passed} | Failed: {failed} | Warnings: {warned}")
        
        print("\n⚠️  IMPORTANT:")
        print("   • Make sure you're LOGGED IN to the dashboard")
        print("   • Use the SAME account that you got this scanner token from")
        print("   • If dashboard shows 0 devices, check you're logged in correctly")
        
        # Only when someone is watching, not in a scheduled task. Output decides this as well,
        # because Windows calls an empty input (NUL) a terminal.
        watched = all(stream and stream.isatty() for stream in (sys.stdin, sys.stdout))
        if watched and webbrowser.open(f"{DASHBOARD_URL}/scans"):
            print("\n✅ Dashboard opened in your browser")
    else:
        print(f"❌ Upload failed: {result}")
        try:
            backup = os.path.abspath("scan_backup.json")
            with open(backup, "w", encoding="utf-8") as f:
                json.dump({"device": device, "score": score, "results": results}, f, indent=2)
            print(f"\nThe results are not in the dashboard. A copy was saved to {backup}")
        except OSError as e:
            print(f"\nThe results are not in the dashboard, and a copy could not be saved: {e}")
        print("\nTroubleshooting:")
        print("  • Check your internet connection")
        print("  • Verify the token is still valid")
        print(f"  • Try getting a new token from: {DASHBOARD_URL}/quick-scan")
    
    print("\n" + "="*60)
    ask("\nPress Enter to exit...")
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Check this device and upload the results to the dashboard.")
    parser.add_argument("--token", help='from the "Scan a device" page (or set CIS_TOKEN)')
    parser.add_argument("--api-url", help="address of the API, when you host your own (or set CIS_API_URL)")
    args = parser.parse_args()
    if args.token:
        os.environ["CIS_TOKEN"] = args.token
    if args.api_url:
        os.environ["CIS_API_URL"] = args.api_url

    try:
        main()
    except KeyboardInterrupt:
        print("\n\n⚠️  Scan cancelled by user.")
        sys.exit(0)
    except Exception as e:
        print(f"\n\n❌ Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        ask("\nPress Enter to exit...")
        sys.exit(1)

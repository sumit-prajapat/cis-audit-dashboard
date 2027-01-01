"""
CIS Benchmark Checks — Windows 11
Each function checks ONE setting and returns a result dict.
We cover the most important Level 1 CIS controls.
"""

import subprocess
import winreg  # built-in — Windows registry access
import ctypes
import sys


# ── Helper ────────────────────────────────────────────────────────────

def result(check_id, title, description, status, severity, actual, expected, remediation):
    """Build a standard result dictionary."""
    return {
        "check_id":       check_id,
        "title":          title,
        "description":    description,
        "status":         status,       # PASS / FAIL / WARN / SKIP
        "severity":       severity,     # critical / high / medium / low
        "actual_value":   str(actual),
        "expected_value": str(expected),
        "remediation":    remediation,
    }


def run_powershell(command):
    """Run a PowerShell command and return the output string."""
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", command],
            stderr=subprocess.DEVNULL,
            timeout=45
        )
        return out.decode(errors="ignore").strip()
    except Exception:
        return ""


# A setting that could not be read is never reported as passed or failed.
UNREADABLE = "Could not be read (run the scanner as Administrator)"


def is_admin():
    """True when the scanner runs with administrator rights."""
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def get_registry_value(hive, path, name):
    """Read a Windows Registry value. Returns None if not found."""
    try:
        # The 64-bit view, so that a 32-bit Python does not read redirected keys.
        key = winreg.OpenKey(hive, path, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY)
        value, _ = winreg.QueryValueEx(key, name)
        winreg.CloseKey(key)
        return value
    except Exception:
        return None


# ── Account Policy Checks ─────────────────────────────────────────────

def check_password_min_length():
    """CIS 1.1.4 — Minimum password length should be 14+"""
    out = run_powershell("net accounts | Select-String 'Minimum password length'")
    try:
        length = int(out.split()[-1])
        status = "PASS" if length >= 14 else "FAIL"
    except Exception:
        length = "Unknown"
        status = "WARN"

    return result(
        "WIN-ACC-001",
        "Minimum Password Length",
        "Ensures users must create passwords of at least 14 characters.",
        status, "high",
        f"{length} characters", "14 or more characters",
        "Run: net accounts /minpwlen:14"
    )


def check_password_max_age():
    """CIS 1.1.2 — Maximum password age should be 365 days or less"""
    out = run_powershell("net accounts | Select-String 'Maximum password age'")
    try:
        age = out.split()[-1]
        age_int = int(age) if age != "Unlimited" else 9999
        status = "PASS" if age_int <= 365 else "FAIL"
    except Exception:
        age = "Unknown"
        status = "WARN"

    return result(
        "WIN-ACC-002",
        "Maximum Password Age",
        "Passwords should expire within 365 days to limit exposure.",
        status, "medium",
        f"{age} days", "365 days or fewer",
        "Run: net accounts /maxpwage:365"
    )


def check_account_lockout_threshold():
    """CIS 1.2.1 — Account lockout after 5 or fewer invalid attempts"""
    out = run_powershell("net accounts | Select-String 'Lockout threshold'")
    try:
        val = out.split()[-1]
        threshold = int(val) if val != "Never" else 9999
        status = "PASS" if 1 <= threshold <= 5 else "FAIL"
    except Exception:
        threshold = "Unknown"
        status = "WARN"

    return result(
        "WIN-ACC-003",
        "Account Lockout Threshold",
        "Accounts should lock after 5 or fewer failed login attempts.",
        status, "high",
        f"{threshold} attempts", "1–5 attempts",
        "Run: net accounts /lockoutthreshold:5"
    )


def check_account_lockout_duration():
    """CIS 1.2.2 — Lockout duration should be 15+ minutes"""
    out = run_powershell("net accounts | Select-String 'Lockout duration'")
    try:
        duration = int(out.split()[-1])
        status = "PASS" if duration >= 15 else "FAIL"
    except Exception:
        duration = "Unknown"
        status = "WARN"

    return result(
        "WIN-ACC-004",
        "Account Lockout Duration",
        "Locked accounts should remain locked for at least 15 minutes.",
        status, "medium",
        f"{duration} minutes", "15 minutes or more",
        "Run: net accounts /lockoutduration:15"
    )


# ── User Account Checks ───────────────────────────────────────────────

def check_guest_account_disabled():
    """CIS 2.3.1 — Guest account should be disabled"""
    # The account is found by its SID because its name can be translated or changed.
    out = run_powershell("Get-LocalUser | Where-Object {$_.SID -like '*-501'} | Select-Object -ExpandProperty Enabled")
    status, actual = {
        "true": ("FAIL", "Enabled"),
        "false": ("PASS", "Disabled"),
    }.get(out.lower(), ("WARN", UNREADABLE))

    return result(
        "WIN-USR-001",
        "Guest Account Disabled",
        "The built-in Guest account provides unauthenticated access and should be disabled.",
        status, "critical",
        actual, "Disabled",
        "Run: Disable-LocalUser -Name 'Guest'"
    )


def check_administrator_renamed():
    """CIS 2.3.2 — Built-in Administrator should be renamed"""
    out = run_powershell("Get-LocalUser | Where-Object {$_.SID -like '*-500'} | Select-Object -ExpandProperty Name")
    name = out.strip()
    if not name:
        status = "WARN"
    else:
        status = "FAIL" if name.lower() == "administrator" else "PASS"

    return result(
        "WIN-USR-002",
        "Administrator Account Renamed",
        "The built-in Administrator account (SID *-500) should be renamed to reduce attack surface.",
        status, "medium",
        name or UNREADABLE, "Any name except 'Administrator'",
        "Rename via: Local Users and Groups → Users → Right-click Administrator → Rename"
    )


# ── Windows Firewall Checks ────────────────────────────────────────────

def firewall_state(local_profile, policy_profile):
    """Return (status, text) for one firewall profile. Group Policy overrides the local setting."""
    value = get_registry_value(
        winreg.HKEY_LOCAL_MACHINE,
        rf"SOFTWARE\Policies\Microsoft\WindowsFirewall\{policy_profile}",
        "EnableFirewall"
    )
    if value is None:
        value = get_registry_value(
            winreg.HKEY_LOCAL_MACHINE,
            rf"SYSTEM\CurrentControlSet\Services\SharedAccess\Parameters\FirewallPolicy\{local_profile}",
            "EnableFirewall"
        )
    if value is None:
        return "WARN", UNREADABLE
    return ("PASS", "Enabled") if value == 1 else ("FAIL", "Disabled")


def check_firewall_domain():
    """CIS 9.1.1 — Windows Firewall should be ON for Domain profile"""
    status, actual = firewall_state("DomainProfile", "DomainProfile")
    return result(
        "WIN-FW-001", "Windows Firewall — Domain Profile",
        "Firewall must be enabled for the Domain network profile.",
        status, "critical",
        actual, "Enabled",
        "Enable via: Windows Defender Firewall → Turn Windows Defender Firewall on"
    )


def check_firewall_private():
    """CIS 9.2.1 — Windows Firewall should be ON for Private profile"""
    status, actual = firewall_state("StandardProfile", "PrivateProfile")
    return result(
        "WIN-FW-002", "Windows Firewall — Private Profile",
        "Firewall must be enabled for Private network profile.",
        status, "critical",
        actual, "Enabled",
        "Enable via: Windows Defender Firewall settings"
    )


def check_firewall_public():
    """CIS 9.3.1 — Windows Firewall should be ON for Public profile"""
    status, actual = firewall_state("PublicProfile", "PublicProfile")
    return result(
        "WIN-FW-003", "Windows Firewall — Public Profile",
        "Firewall must be enabled for Public network profile (most important — untrusted networks).",
        status, "critical",
        actual, "Enabled",
        "Enable via: Windows Defender Firewall settings"
    )


# ── Remote Access Checks ──────────────────────────────────────────────

def check_rdp_nla():
    """CIS 18.9.1 — RDP must require Network Level Authentication"""
    val = get_registry_value(
        winreg.HKEY_LOCAL_MACHINE,
        r"SYSTEM\CurrentControlSet\Control\Terminal Server\WinStations\RDP-Tcp",
        "UserAuthentication"
    )
    status = "WARN" if val is None else "PASS" if val == 1 else "FAIL"
    return result(
        "WIN-RDP-001", "RDP Network Level Authentication",
        "RDP connections must use NLA to verify user identity before a full session is established.",
        status, "high",
        UNREADABLE if val is None else "NLA Enabled" if val == 1 else "NLA Disabled", "NLA Enabled",
        "Enable NLA: System Properties → Remote → 'Allow connections only from computers running Remote Desktop with NLA'"
    )


def check_rdp_disabled_if_unused():
    """Check if RDP is enabled — warn if it is (should only be on if needed)"""
    val = get_registry_value(
        winreg.HKEY_LOCAL_MACHINE,
        r"SYSTEM\CurrentControlSet\Control\Terminal Server",
        "fDenyTSConnections"
    )
    # fDenyTSConnections = 1 means RDP is OFF (good if not needed)
    rdp_on = val == 0
    status = "WARN" if rdp_on else "PASS"
    return result(
        "WIN-RDP-002", "RDP Disabled If Unused",
        "Remote Desktop should be disabled if not actively needed.",
        status, "medium",
        "RDP Enabled" if rdp_on else "RDP Disabled",
        "RDP Disabled (or enabled with NLA + firewall rules)",
        "Disable RDP: System Properties → Remote → Uncheck 'Allow remote connections'"
    )


# ── Windows Update / Defender Checks ─────────────────────────────────

def check_windows_update_enabled():
    """CIS — Automatic Updates should be enabled"""
    val = get_registry_value(
        winreg.HKEY_LOCAL_MACHINE,
        r"SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU",
        "NoAutoUpdate"
    )
    # NoAutoUpdate = 0 or missing → updates ON
    status = "FAIL" if val == 1 else "PASS"
    return result(
        "WIN-UPD-001", "Automatic Windows Updates Enabled",
        "Windows Update should be enabled to receive security patches automatically.",
        status, "high",
        "Updates Disabled" if val == 1 else "Updates Enabled", "Updates Enabled",
        "Enable via: Settings → Windows Update → Advanced options → Automatic updates"
    )


def check_defender_realtime():
    """Check Windows Defender real-time protection is ON"""
    out = run_powershell(
        "$s = Get-MpComputerStatus -ErrorAction Stop; \"$($s.RealTimeProtectionEnabled)|$($s.AMRunningMode)\""
    ).lower()
    enabled, _, mode = out.partition("|")
    if enabled == "true":
        status, actual = "PASS", "Enabled"
    elif enabled == "false" and mode in ("", "normal"):
        status, actual = "FAIL", "Disabled"
    else:
        # Defender steps aside when another antivirus product is installed.
        status, actual = "WARN", "Defender is not active. Check that another antivirus product is running."
    return result(
        "WIN-AV-001", "Windows Defender Real-Time Protection",
        "Real-time antivirus protection should always be active.",
        status, "critical",
        actual, "Enabled",
        "Enable via: Windows Security → Virus & threat protection → Real-time protection"
    )


# ── Audit Policy Checks ───────────────────────────────────────────────

def audit_state(subcategory_guid):
    """Return (status, text) for one audit subcategory. The benchmark asks for success and failure."""
    # Subcategories are addressed by GUID because their names are translated.
    out = run_powershell(f"auditpol /get /subcategory:'{subcategory_guid}' /r | ConvertFrom-Csv | "
                         "ForEach-Object { $_.'Inclusion Setting' }")
    if not out:
        return "WARN", UNREADABLE
    both = "success" in out.lower() and "failure" in out.lower()
    return ("PASS" if both else "FAIL"), out


def check_audit_logon_events():
    """CIS — Logon events should be audited"""
    status, actual = audit_state("{0CCE9215-69AE-11D9-BED3-505054503030}")
    return result(
        "WIN-AUD-001", "Audit Logon Events",
        "Windows should log both successful and failed logon attempts.",
        status, "high",
        actual, "Success and Failure",
        "Run as Administrator: auditpol /set /subcategory:\"Logon\" /success:enable /failure:enable"
    )


def check_audit_account_logon():
    """CIS — Account logon events should be audited"""
    status, actual = audit_state("{0CCE923F-69AE-11D9-BED3-505054503030}")
    return result(
        "WIN-AUD-002", "Audit Account Logon Events",
        "Credential validation events should be logged.",
        status, "high",
        actual, "Success and Failure",
        "Run as Administrator: auditpol /set /subcategory:\"Credential Validation\" /success:enable /failure:enable"
    )


# ── Unnecessary Services Checks ───────────────────────────────────────

def check_service_disabled(service_name, check_id, title, description):
    """Generic helper to check if a risky service is disabled."""
    start = get_registry_value(
        winreg.HKEY_LOCAL_MACHINE, rf"SYSTEM\CurrentControlSet\Services\{service_name}", "Start"
    )
    status = "PASS" if start in (None, 4) else "WARN"
    actual = {None: "Not installed", 2: "Starts automatically", 3: "Starts on demand", 4: "Disabled"}.get(start, str(start))
    return result(
        check_id, title, description,
        status, "medium",
        actual,
        "Disabled or not installed",
        f"Disable via: services.msc → find '{service_name}' → Properties → Startup type: Disabled"
    )


# ── Additional Security Checks (More Device-Specific) ────────────────

def check_bitlocker_status():
    """Check if BitLocker encryption is enabled on system drive"""
    out = run_powershell("Get-BitLockerVolume -MountPoint C: | Select-Object -ExpandProperty VolumeStatus")
    encrypted = "FullyEncrypted" in out or "EncryptionInProgress" in out
    status = "WARN" if not out else "PASS" if encrypted else "FAIL"
    return result(
        "WIN-SEC-001", "BitLocker Drive Encryption",
        "System drive should be encrypted with BitLocker to protect data at rest.",
        status, "high",
        out or UNREADABLE, "FullyEncrypted",
        "Enable BitLocker: Control Panel → System and Security → BitLocker Drive Encryption"
    )


def check_uac_enabled():
    """Check if User Account Control is enabled"""
    val = get_registry_value(
        winreg.HKEY_LOCAL_MACHINE,
        r"SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System",
        "EnableLUA"
    )
    status = "WARN" if val is None else "PASS" if val == 1 else "FAIL"
    return result(
        "WIN-SEC-002", "User Account Control (UAC) Enabled",
        "UAC should be enabled to prevent unauthorized system changes.",
        status, "critical",
        UNREADABLE if val is None else "Enabled" if val == 1 else "Disabled", "Enabled",
        "Enable UAC: Control Panel → User Accounts → Change User Account Control settings"
    )


def check_smb_v1_disabled():
    """Check if SMBv1 protocol is disabled (known vulnerability)"""
    out = run_powershell("Get-WindowsOptionalFeature -Online -FeatureName SMB1Protocol | Select-Object -ExpandProperty State")
    disabled = "Disabled" in out
    status = "WARN" if not out else "PASS" if disabled else "FAIL"
    return result(
        "WIN-SEC-003", "SMBv1 Protocol Disabled",
        "SMBv1 has critical vulnerabilities (WannaCry, NotPetya) and must be disabled.",
        status, "critical",
        out or UNREADABLE, "Disabled",
        "Disable SMBv1: PowerShell as Admin → Disable-WindowsOptionalFeature -Online -FeatureName SMB1Protocol"
    )


def check_windows_defender_signatures():
    """Check if Windows Defender signatures are up to date"""
    out = run_powershell("Get-MpComputerStatus | Select-Object -ExpandProperty AntivirusSignatureAge")
    try:
        age = int(out)
        status = "PASS" if age <= 7 else "FAIL"
        age_str = f"{age} days old"
    except:
        age_str = "Unknown"
        status = "WARN"
    
    return result(
        "WIN-AV-002", "Windows Defender Signatures Up-to-Date",
        "Antivirus signatures should be updated at least weekly.",
        status, "high",
        age_str, "Less than 7 days old",
        "Update signatures: Windows Security → Virus & threat protection → Check for updates"
    )


def check_powershell_logging():
    """Check if PowerShell script block logging is enabled"""
    val = get_registry_value(
        winreg.HKEY_LOCAL_MACHINE,
        r"SOFTWARE\Policies\Microsoft\Windows\PowerShell\ScriptBlockLogging",
        "EnableScriptBlockLogging"
    )
    status = "PASS" if val == 1 else "FAIL"
    return result(
        "WIN-AUD-003", "PowerShell Script Block Logging",
        "PowerShell commands should be logged for security monitoring.",
        status, "medium",
        "Enabled" if val == 1 else "Disabled", "Enabled",
        "Enable via Group Policy: Administrative Templates → Windows Components → Windows PowerShell"
    )


def check_local_admin_count():
    """Check number of local administrators (should be minimal)"""
    out = run_powershell("Get-LocalGroupMember -SID 'S-1-5-32-544' -ErrorAction Stop | Measure-Object | Select-Object -ExpandProperty Count")
    try:
        count = int(out)
        status = "PASS" if count <= 2 else "WARN"
    except:
        count = "Unknown"
        status = "WARN"
    
    return result(
        "WIN-USR-003", "Local Administrator Count",
        "Minimize number of users with local administrator privileges.",
        status, "medium",
        UNREADABLE if count == "Unknown" else f"{count} administrators", "2 or fewer",
        "Remove unnecessary admin users: Computer Management → Local Users and Groups"
    )


def check_screensaver_timeout():
    """Check if screensaver is configured with timeout"""
    val = get_registry_value(
        winreg.HKEY_CURRENT_USER,
        r"Control Panel\Desktop",
        "ScreenSaveTimeOut"
    )
    try:
        timeout = int(val) if val else 0
        # Timeout in seconds, should be 900 or less (15 minutes)
        status = "PASS" if 0 < timeout <= 900 else "FAIL"
        timeout_str = f"{timeout // 60} minutes" if timeout > 0 else "Disabled"
    except:
        timeout_str = "Unknown"
        status = "WARN"
    
    return result(
        "WIN-SEC-004", "Screensaver Timeout Configured",
        "Screen should lock automatically after inactivity (max 15 minutes).",
        status, "low",
        timeout_str, "15 minutes or less",
        "Configure: Settings → Personalization → Lock screen → Screen timeout settings"
    )


import concurrent.futures

# ── Main Entry Point ──────────────────────────────────────────────────

def run_windows_checks():
    """Run all Windows CIS checks and return a list of results."""
    print("  Running Windows 11 CIS Benchmark checks (Parallel Execution)...")
    print("  These checks read YOUR actual system configuration...\n")
    if not is_admin():
        print("  ⚠️  Not running as Administrator. Some settings cannot be read and will show as warnings.\n")

    checks = [
        # Account policy
        check_password_min_length,
        check_password_max_age,
        check_account_lockout_threshold,
        check_account_lockout_duration,
        # User accounts
        check_guest_account_disabled,
        check_administrator_renamed,
        check_local_admin_count,
        # Firewall
        check_firewall_domain,
        check_firewall_private,
        check_firewall_public,
        # Remote access
        check_rdp_nla,
        check_rdp_disabled_if_unused,
        # Updates & AV
        check_windows_update_enabled,
        check_defender_realtime,
        check_windows_defender_signatures,
        # Security features
        check_bitlocker_status,
        check_uac_enabled,
        check_smb_v1_disabled,
        check_screensaver_timeout,
        # Auditing
        check_audit_logon_events,
        check_audit_account_logon,
        check_powershell_logging,
    ]

    # Unnecessary services
    risky_services = [
        ("TlntSvr",  "WIN-SVC-001", "Telnet Service Disabled",   "Telnet transmits data in plaintext — must be disabled."),
        ("RemoteRegistry", "WIN-SVC-002", "Remote Registry Disabled", "Remote Registry allows remote editing of the registry."),
        ("SNMP",     "WIN-SVC-003", "SNMP Service Disabled",     "SNMP v1/v2 have known vulnerabilities."),
    ]

    results = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        future_to_check = {executor.submit(check_fn): check_fn.__name__ for check_fn in checks}
        for future in concurrent.futures.as_completed(future_to_check):
            try:
                res = future.result()
                icon = "✅" if res["status"] == "PASS" else ("❌" if res["status"] == "FAIL" else "⚠️ ")
                print(f"    {icon} {res['check_id']} — {res['title']}")
                results.append(res)
            except Exception as e:
                print(f"    ⚠️  Check failed with error: {e}")

        future_to_svc = {executor.submit(check_service_disabled, *svc): svc[1] for svc in risky_services}
        for future in concurrent.futures.as_completed(future_to_svc):
            try:
                res = future.result()
                icon = "✅" if res["status"] == "PASS" else "⚠️ "
                print(f"    {icon} {res['check_id']} — {res['title']}")
                results.append(res)
            except Exception as e:
                print(f"    ⚠️  Service check failed: {e}")

    print(f"\n  ✔ {len(results)} checks completed.")
    print(f"  📊 These results are specific to THIS device's configuration.")
    return results


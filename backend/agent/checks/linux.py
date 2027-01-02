"""
CIS Benchmark Checks — Linux (Ubuntu / Kali)
Each function checks ONE setting and returns a result dict.
Covers the most important Level 1 CIS controls for Linux.
"""

import functools
import glob
import os
import re
import shutil
import subprocess


# ── Helper ────────────────────────────────────────────────────────────

def result(check_id, title, description, status, severity, actual, expected, remediation):
    """Build a standard result dictionary."""
    return {
        "check_id":       check_id,
        "title":          title,
        "description":    description,
        "status":         status,
        "severity":       severity,
        "actual_value":   str(actual),
        "expected_value": str(expected),
        "remediation":    remediation,
    }


# A setting that could not be read is never reported as passed or failed.
UNREADABLE = "Could not be read (run the scanner with sudo)"


def run_cmd(command, timeout=10):
    """Run a shell command and return output. Returns '' on failure."""
    try:
        out = subprocess.check_output(
            command, shell=True, stderr=subprocess.DEVNULL, timeout=timeout,
            # Translated output would not match. System tools live in sbin, which users may not have in PATH.
            env={**os.environ, "LC_ALL": "C", "PATH": os.environ.get("PATH", "") + ":/usr/local/sbin:/usr/sbin:/sbin"},
        )
        return out.decode(errors="ignore").strip()
    except Exception:
        return ""


def file_contains(filepath, pattern):
    """Check if a file contains a line matching a regex pattern."""
    try:
        with open(filepath, "r") as f:
            for line in f:
                line = line.strip()
                if line.startswith("#"):
                    continue
                if re.search(pattern, line):
                    return True
    except Exception:
        pass
    return False


def get_file_value(filepath, key):
    """Get the value of a key=value pair from a config file."""
    try:
        with open(filepath, "r") as f:
            for line in f:
                line = line.strip()
                if line.startswith("#"):
                    continue
                parts = re.split(r"[\s=]+", line)
                if parts[0] == key and len(parts) > 1:
                    return parts[1]
    except Exception:
        pass
    return None


# ── SSH Configuration Checks ──────────────────────────────────────────

SSHD_CONFIG = "/etc/ssh/sshd_config"
SSHD_DEFAULTS = {
    "permitrootlogin": "prohibit-password",
    "maxauthtries": "6",
    "permitemptypasswords": "no",
    "clientaliveinterval": "0",
}


def read_sshd_file(path, settings, depth=0):
    """Collect global sshd settings. As in sshd, the first value of each setting wins."""
    with open(path, "r", errors="ignore") as f:
        for line in f:
            parts = re.split(r"[\s=]+", line.strip(), maxsplit=1)
            if len(parts) < 2 or parts[0].startswith("#"):
                continue
            key, value = parts[0].lower(), parts[1].strip().strip('"')
            if key == "match":
                return  # Everything below applies to some connections only
            if key == "include" and depth < 5:
                for pattern in value.split():
                    for included in sorted(glob.glob(os.path.join("/etc/ssh", pattern))):
                        read_sshd_file(included, settings, depth + 1)
            else:
                settings.setdefault(key, value.split("#")[0].strip())


@functools.lru_cache(maxsize=1)
def sshd_settings():
    """Return the SSH server settings, None if it is not installed, or {} if they cannot be read."""
    if not os.path.exists(SSHD_CONFIG):
        return None
    effective = run_cmd("sshd -T")  # Needs root
    if effective:
        pairs = (line.split(None, 1) for line in effective.splitlines())
        return {pair[0].lower(): pair[1] for pair in pairs if len(pair) == 2}
    settings = {}
    try:
        read_sshd_file(SSHD_CONFIG, settings)
    except OSError:
        return {}
    return {**SSHD_DEFAULTS, **settings}


def ssh_result(check_id, title, description, severity, key, expected, remediation, judge):
    """Judge one SSH server setting. `judge` turns its value into PASS, WARN or FAIL."""
    settings = sshd_settings()
    if settings is None:
        status, actual = "SKIP", "SSH server is not installed"
    elif key not in settings:
        status, actual = "WARN", UNREADABLE
    else:
        actual = settings[key]
        try:
            status = judge(actual.lower())
        except ValueError:
            status = "WARN"
    return result(check_id, title, description, status, severity, actual, expected, remediation)


def check_ssh_root_login():
    """CIS 5.2.8 — SSH must not allow root login"""
    return ssh_result(
        "LNX-SSH-001", "SSH Root Login Disabled",
        "Allowing SSH root login is dangerous — attackers can directly brute-force root.",
        "critical", "permitrootlogin", "no",
        "Edit /etc/ssh/sshd_config: set 'PermitRootLogin no', then run: sudo systemctl restart sshd",
        # Root login with a key only is safer than with a password, but the benchmark asks for "no".
        lambda v: "PASS" if v == "no" else "FAIL" if v == "yes" else "WARN",
    )


def check_ssh_max_auth_tries():
    """CIS 5.2.7 — SSH MaxAuthTries should be 4 or less"""
    return ssh_result(
        "LNX-SSH-002", "SSH MaxAuthTries",
        "Limiting SSH authentication attempts reduces brute-force risk.",
        "high", "maxauthtries", "4 or fewer",
        "Edit /etc/ssh/sshd_config: set 'MaxAuthTries 4', then: sudo systemctl restart sshd",
        lambda v: "PASS" if int(v) <= 4 else "FAIL",
    )


def check_ssh_empty_passwords():
    """CIS 5.2.9 — SSH must not allow empty passwords"""
    return ssh_result(
        "LNX-SSH-003", "SSH Empty Passwords Disabled",
        "Accounts with empty passwords must not be allowed SSH access.",
        "critical", "permitemptypasswords", "no",
        "Edit /etc/ssh/sshd_config: set 'PermitEmptyPasswords no', then: sudo systemctl restart sshd",
        lambda v: "PASS" if v == "no" else "FAIL",
    )


def check_ssh_protocol():
    """SSH must use Protocol 2 only (Protocol 1 is broken)"""
    settings = sshd_settings()
    # OpenSSH removed protocol 1 in version 7.6, so the setting is normally absent
    val = (settings or {}).get("protocol")
    status = "SKIP" if settings is None else "PASS" if val in ("2", None) else "FAIL"
    return result(
        "LNX-SSH-004", "SSH Protocol Version 2",
        "SSH Protocol 1 has critical vulnerabilities and must not be used.",
        status, "critical",
        "SSH server is not installed" if settings is None else val or "Not set (default: 2)", "2",
        "Edit /etc/ssh/sshd_config: set 'Protocol 2'"
    )


def check_ssh_idle_timeout():
    """CIS 5.2.13 — SSH sessions should time out after inactivity"""
    return ssh_result(
        "LNX-SSH-005", "SSH Idle Timeout",
        "Idle SSH sessions should be terminated after 300 seconds (5 minutes).",
        "medium", "clientaliveinterval", "1 to 300 seconds",
        # ClientAliveCountMax 0 would switch the timeout off in OpenSSH 8.2 and later.
        "Edit /etc/ssh/sshd_config: set 'ClientAliveInterval 300' and 'ClientAliveCountMax 1', "
        "then: sudo systemctl restart sshd",
        lambda v: "PASS" if 1 <= int(v) <= 300 else "FAIL",
    )


# ── Firewall Checks ───────────────────────────────────────────────────

def is_root():
    return os.geteuid() == 0


@functools.lru_cache(maxsize=1)
def firewall_state():
    """
    Return (active, denies_incoming, text).
    The first two are None when the firewall cannot be read.
    """
    ufw = run_cmd("ufw status verbose").lower()
    if "status: active" in ufw:
        return True, bool(re.search(r"default: (deny|reject) \(incoming\)", ufw)), "UFW is active"
    if run_cmd("firewall-cmd --state") == "running":
        # Every firewalld zone except "trusted" refuses traffic that is not explicitly allowed
        return True, run_cmd("firewall-cmd --get-default-zone") != "trusted", "firewalld is running"

    rules = run_cmd("iptables -S INPUT")
    drops = "-P INPUT DROP" in rules
    if drops or any(line.startswith("-A") for line in rules.splitlines()):
        return True, drops, "iptables rules are set"
    nft = run_cmd("nft list ruleset")
    if "hook input" in nft:
        return True, bool(re.search(r"hook input[^}]*policy drop", nft)), "nftables rules are set"

    if not is_root():
        return None, None, UNREADABLE
    return False, False, "No active firewall found"


def check_ufw_active():
    """CIS 3.5.1 — A firewall should be active"""
    active, _, actual = firewall_state()
    status = "WARN" if active is None else "PASS" if active else "FAIL"
    return result(
        "LNX-FW-001", "Firewall Active",
        "A firewall must be active to filter network traffic.",
        status, "critical",
        actual, "Active",
        "Allow SSH first if you use it (sudo ufw allow ssh), then run: sudo ufw enable"
    )


def check_ufw_default_deny():
    """Incoming traffic should be denied by default"""
    active, denies, actual = firewall_state()
    status = "WARN" if active is None else "PASS" if denies else "FAIL"
    return result(
        "LNX-FW-002", "Firewall Denies Incoming by Default",
        "Default incoming policy should be DENY — only explicitly allowed ports should be open.",
        status, "high",
        actual if not active else "Incoming traffic is denied" if denies else "Incoming traffic is allowed",
        "Incoming traffic is denied",
        "Run: sudo ufw default deny incoming && sudo ufw default allow outgoing"
    )


# ── Password Policy Checks ─────────────────────────────────────────────

def check_password_max_age():
    """CIS 5.4.1.1 — Password max age should be 365 days or less"""
    val = get_file_value("/etc/login.defs", "PASS_MAX_DAYS")
    try:
        days = int(val)
        status = "PASS" if days <= 365 else "FAIL"
    except Exception:
        days = "Not set"
        status = "WARN"
    return result(
        "LNX-PWD-001", "Maximum Password Age",
        "Passwords should expire within 365 days.",
        status, "medium",
        f"{val} days" if val else "Not set", "365 days or fewer",
        "Edit /etc/login.defs: set 'PASS_MAX_DAYS 365'"
    )


def check_password_min_length():
    """CIS 5.4.1 — Password minimum length"""
    # pam_pwquality enforces the length today. PASS_MIN_LEN is ignored by systems that use PAM.
    val = None
    for path in ["/etc/security/pwquality.conf", *sorted(glob.glob("/etc/security/pwquality.conf.d/*.conf"))]:
        val = get_file_value(path, "minlen") or val
    val = val or get_file_value("/etc/login.defs", "PASS_MIN_LEN")
    try:
        length = int(val)
        status = "PASS" if length >= 14 else "FAIL"
    except Exception:
        length = "Not set"
        status = "WARN"
    return result(
        "LNX-PWD-002", "Minimum Password Length",
        "Passwords must be at least 14 characters.",
        status, "high",
        f"{val} characters" if val else "Not set", "14 characters",
        "Install libpam-pwquality, then set 'minlen = 14' in /etc/security/pwquality.conf"
    )


def check_password_min_days():
    """CIS 5.4.1.2 — Minimum days between password changes"""
    val = get_file_value("/etc/login.defs", "PASS_MIN_DAYS")
    try:
        days = int(val)
        status = "PASS" if days >= 1 else "FAIL"
    except Exception:
        days = "Not set"
        status = "WARN"
    return result(
        "LNX-PWD-003", "Minimum Password Age",
        "Users should not be able to change their password more than once per day.",
        status, "low",
        f"{val} days" if val else "Not set", "1 day or more",
        "Edit /etc/login.defs: set 'PASS_MIN_DAYS 1'"
    )


# ── System Checks ─────────────────────────────────────────────────────

def check_grub_password():
    """CIS 1.4.2 — GRUB bootloader should be password protected"""
    has_pw = (
        file_contains("/etc/grub.d/40_custom", "password_pbkdf2") or
        file_contains("/boot/grub/grub.cfg", "password_pbkdf2") or
        os.path.exists("/etc/grub.d/01_password")
    )
    status = "PASS" if has_pw else "WARN"
    return result(
        "LNX-SYS-001", "GRUB Bootloader Password",
        "GRUB should require a password to prevent unauthorized boot parameter changes.",
        status, "high",
        "Password set" if has_pw else "No password found", "Password set",
        "Run: grub-mkpasswd-pbkdf2 → add result to /etc/grub.d/40_custom → update-grub"
    )


def check_selinux_or_apparmor():
    """CIS 1.6 — SELinux or AppArmor should be active"""
    selinux = run_cmd("getenforce").lower()
    if run_cmd("cat /sys/module/apparmor/parameters/enabled") == "Y":
        status, actual = "PASS", "AppArmor is enabled"
    elif selinux == "enforcing":
        status, actual = "PASS", "SELinux is enforcing"
    elif selinux == "permissive":
        status, actual = "WARN", "SELinux is permissive: it logs violations but does not block them"
    else:
        status, actual = "WARN", "Not active"
    return result(
        "LNX-SYS-002", "AppArmor / SELinux Active",
        "Mandatory Access Control (AppArmor or SELinux) adds an extra layer of process isolation.",
        status, "high",
        actual,
        "AppArmor or SELinux enabled and enforcing",
        "Enable AppArmor: sudo systemctl enable apparmor && sudo systemctl start apparmor"
    )


def check_core_dumps_disabled():
    """CIS 1.5.1 — Core dumps should be restricted"""
    val = run_cmd("ulimit -c")
    status = "PASS" if val == "0" else "WARN"
    return result(
        "LNX-SYS-003", "Core Dumps Restricted",
        "Core dumps can expose sensitive data from memory. They should be disabled for regular users.",
        status, "medium",
        f"ulimit -c = {val}", "0 (disabled)",
        "Add to /etc/security/limits.conf: '* hard core 0'  |  Add to /etc/sysctl.conf: 'fs.suid_dumpable = 0'"
    )


def check_world_writable_files():
    """Check for world-writable files in common dirs (security risk)"""
    # The last line proves that the search finished. Without it, a timeout would look like "none found".
    lines = run_cmd(
        "find /etc /usr /bin /sbin -xdev -type f -perm -0002 2>/dev/null | head -10; echo finished", timeout=90
    ).splitlines()
    finished, count = "finished" in lines, len(lines) - 1
    status = "PASS" if finished and count == 0 else "WARN"
    return result(
        "LNX-SYS-004", "No World-Writable Files in System Dirs",
        "World-writable files in system directories can be modified by any user.",
        status, "high",
        "The search did not finish" if not finished
        else f"{'10 or more' if count == 10 else count} found, for example {lines[0]}" if count else "None found",
        "0 world-writable files",
        "Fix permissions: chmod o-w <filename>  |  Review each file found"
    )


def check_cron_permissions():
    """CIS 5.1.2 — /etc/crontab should only be accessible by root"""
    out = run_cmd("stat -c '%a %U %G' /etc/crontab 2>/dev/null")
    parts = out.split() if out else []
    if len(parts) == 3:
        perms, owner, group = parts
        status = "PASS" if perms in ("600", "400") and owner == "root" else "FAIL"
    else:
        perms = "Unknown"
        status = "WARN"
    return result(
        "LNX-CRON-001", "/etc/crontab Permissions",
        "/etc/crontab should only be readable/writable by root (600 or 400).",
        status, "medium",
        out or "Could not read", "600 root root",
        "Run: sudo chmod 600 /etc/crontab && sudo chown root:root /etc/crontab"
    )


# ── Unnecessary Services ──────────────────────────────────────────────

def check_service_inactive(units, check_id, title, description):
    """Generic check — a risky service should NOT be running. `units` holds its names across distributions."""
    if not shutil.which("systemctl"):
        status, actual, running = "SKIP", "This system does not use systemd", []
    else:
        # is-active exits with an error for inactive units, which run_cmd would report as a failure
        states = run_cmd(f"systemctl is-active {units}; true").split()
        running = [unit for unit, state in zip(units.split(), states) if state == "active"]
        if not states:
            status, actual = "WARN", "Could not be read"
        else:
            status = "WARN" if running else "PASS"
            actual = f"Running: {', '.join(running)}" if running else "Not running"
    return result(
        check_id, title, description,
        status, "medium",
        actual,
        "Inactive or not installed",
        f"Disable: sudo systemctl disable --now {' '.join(running) or units.split()[0]}"
    )


import concurrent.futures

# ── Main Entry Point ──────────────────────────────────────────────────

def run_linux_checks():
    """Run all Linux CIS checks and return a list of results."""
    print("  Running Linux CIS Benchmark checks (Parallel Execution)...")

    checks = [
        # SSH
        check_ssh_root_login,
        check_ssh_max_auth_tries,
        check_ssh_empty_passwords,
        check_ssh_protocol,
        check_ssh_idle_timeout,
        # Firewall
        check_ufw_active,
        check_ufw_default_deny,
        # Passwords
        check_password_max_age,
        check_password_min_length,
        check_password_min_days,
        # System
        check_grub_password,
        check_selinux_or_apparmor,
        check_core_dumps_disabled,
        check_world_writable_files,
        check_cron_permissions,
    ]

    risky_services = [
        ("telnet.socket inetd xinetd",  "LNX-SVC-001", "Telnet Disabled",  "Telnet sends data in plaintext — replace with SSH."),
        ("rsh.socket rlogin.socket",    "LNX-SVC-002", "RSH Disabled",     "RSH (remote shell) is insecure — use SSH instead."),
        ("vsftpd proftpd pure-ftpd",    "LNX-SVC-003", "FTP Disabled",     "FTP transmits credentials in plaintext — use SFTP."),
        ("nfs-server nfs-kernel-server", "LNX-SVC-004", "NFS Disabled",     "NFS should be disabled if not explicitly needed."),
    ]

    results = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
        future_to_check = {executor.submit(check_fn): check_fn.__name__ for check_fn in checks}
        for future in concurrent.futures.as_completed(future_to_check):
            try:
                res = future.result()
                icon = "✅" if res["status"] == "PASS" else ("❌" if res["status"] == "FAIL" else "⚠️ ")
                print(f"    {icon} {res['check_id']} — {res['title']}")
                results.append(res)
            except Exception as e:
                print(f"    ⚠️  Check failed: {e}")

        future_to_svc = {executor.submit(check_service_inactive, *svc): svc[1] for svc in risky_services}
        for future in concurrent.futures.as_completed(future_to_svc):
            try:
                res = future.result()
                icon = "✅" if res["status"] == "PASS" else "⚠️ "
                print(f"    {icon} {res['check_id']} — {res['title']}")
                results.append(res)
            except Exception as e:
                print(f"    ⚠️  Service check failed: {e}")

    print(f"\n  ✔ {len(results)} checks completed.")
    return results

"""The scanner must never report a setting as passed or failed when it could not read it."""
import importlib
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "agent"))

import launcher
import reporter
from checks import linux

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="needs the Windows registry")


@pytest.fixture
def system(monkeypatch):
    """A fake Linux system: `commands` maps the start of a command to its output."""
    commands = {}

    def run_cmd(command, timeout=10):
        return next((out for start, out in commands.items() if command.startswith(start)), "")

    monkeypatch.setattr(linux, "run_cmd", run_cmd)
    monkeypatch.setattr(linux, "is_root", lambda: True)
    monkeypatch.setattr(linux.shutil, "which", lambda name: f"/usr/bin/{name}")
    linux.firewall_state.cache_clear()
    linux.sshd_settings.cache_clear()
    yield commands
    linux.firewall_state.cache_clear()
    linux.sshd_settings.cache_clear()


@pytest.fixture
def sshd_config(tmp_path, monkeypatch):
    path = tmp_path / "sshd_config"
    monkeypatch.setattr(linux, "SSHD_CONFIG", str(path))
    return path


@pytest.mark.parametrize("commands, active, denies", [
    ({"ufw": "Status: inactive"}, "FAIL", "FAIL"),
    ({"ufw": "Status: active\nDefault: deny (incoming), allow (outgoing)"}, "PASS", "PASS"),
    ({"ufw": "Status: active\nDefault: allow (incoming), deny (outgoing)"}, "PASS", "FAIL"),
    ({"iptables": "-P INPUT ACCEPT"}, "FAIL", "FAIL"),
    ({"iptables": "-P INPUT DROP\n-A INPUT -i lo -j ACCEPT"}, "PASS", "PASS"),
    ({"firewall-cmd --state": "running", "firewall-cmd --get": "public"}, "PASS", "PASS"),
])
def test_linux_firewall(system, commands, active, denies):
    system.update(commands)
    assert linux.check_ufw_active()["status"] == active
    assert linux.check_ufw_default_deny()["status"] == denies


def test_linux_firewall_is_a_warning_when_unreadable(system, monkeypatch):
    monkeypatch.setattr(linux, "is_root", lambda: False)
    assert linux.check_ufw_active()["status"] == linux.check_ufw_default_deny()["status"] == "WARN"


def test_ssh_checks_are_skipped_without_an_ssh_server(system, sshd_config):
    for check in (linux.check_ssh_root_login, linux.check_ssh_max_auth_tries, linux.check_ssh_empty_passwords,
                  linux.check_ssh_protocol, linux.check_ssh_idle_timeout):
        assert check()["status"] == "SKIP"


def test_ssh_uses_the_effective_configuration(system, sshd_config):
    sshd_config.write_text("PermitRootLogin no\n")
    system["sshd -T"] = "permitrootlogin yes\nmaxauthtries 3\nclientaliveinterval 300"
    assert linux.check_ssh_root_login()["status"] == "FAIL"
    assert linux.check_ssh_max_auth_tries()["status"] == "PASS"
    assert linux.check_ssh_idle_timeout()["status"] == "PASS"


def test_ssh_file_fallback_follows_includes_and_stops_at_match(system, sshd_config, tmp_path):
    included = tmp_path / "10-site.conf"
    included.write_text("PermitRootLogin yes\n")
    sshd_config.write_text(
        f"Include {included.as_posix()}\nPermitRootLogin no\n#MaxAuthTries 2\nMatch User deploy\n  MaxAuthTries 1\n"
    )
    assert linux.check_ssh_root_login()["status"] == "FAIL"
    tries = linux.check_ssh_max_auth_tries()
    assert (tries["status"], tries["actual_value"]) == ("FAIL", "6")


def test_linux_services(system):
    check = ("nfs-server nfs-kernel-server", "LNX-SVC-004", "NFS", "")
    system["systemctl"] = "inactive\ninactive"
    assert linux.check_service_inactive(*check)["status"] == "PASS"
    system["systemctl"] = "active\ninactive"
    assert linux.check_service_inactive(*check)["status"] == "WARN"


def test_unfinished_file_search_is_not_a_pass(system):
    assert linux.check_world_writable_files()["status"] == "WARN"
    system["find"] = "finished"
    assert linux.check_world_writable_files()["status"] == "PASS"
    system["find"] = "/etc/open.conf\nfinished"
    assert "/etc/open.conf" in linux.check_world_writable_files()["actual_value"]


def test_apparmor_and_selinux(system):
    assert linux.check_selinux_or_apparmor()["status"] == "WARN"
    system["getenforce"] = "Permissive"
    assert linux.check_selinux_or_apparmor()["status"] == "WARN"
    system["cat /sys/module/apparmor"] = "Y"
    assert linux.check_selinux_or_apparmor()["status"] == "PASS"


@windows_only
def test_windows_unreadable_settings_are_warnings(monkeypatch):
    from checks import windows

    monkeypatch.setattr(windows, "run_powershell", lambda command: "")
    monkeypatch.setattr(windows, "get_registry_value", lambda *args: None)
    for check in (
        windows.check_guest_account_disabled, windows.check_administrator_renamed, windows.check_local_admin_count,
        windows.check_bitlocker_status, windows.check_smb_v1_disabled, windows.check_audit_logon_events,
        windows.check_audit_account_logon, windows.check_firewall_domain, windows.check_firewall_private,
        windows.check_firewall_public, windows.check_defender_realtime, windows.check_windows_defender_signatures,
        windows.check_uac_enabled, windows.check_rdp_nla, windows.check_password_min_length,
    ):
        assert check()["status"] == "WARN", check.__name__


@windows_only
@pytest.mark.parametrize("output, status", [
    ("Success and Failure", "PASS"), ("Success", "FAIL"), ("No Auditing", "FAIL"),
])
def test_windows_audit_needs_success_and_failure(monkeypatch, output, status):
    from checks import windows

    monkeypatch.setattr(windows, "run_powershell", lambda command: output)
    assert windows.check_audit_logon_events()["status"] == status


class Response:
    def __init__(self, status_code):
        self.status_code, self.text = status_code, ""

    def json(self):
        return {"id": "1", "score": 50}


@pytest.mark.parametrize("answers, uploaded, calls", [
    ([503, 201], True, 2),
    ([401], False, 1),
    # The server may have saved the scan before the timeout, so it must not be sent again
    ([requests.exceptions.ReadTimeout()], False, 1),
])
def test_upload_retries_only_when_safe(monkeypatch, answers, uploaded, calls):
    sent = []

    def post(url, **kwargs):
        sent.append(url)
        answer = answers[len(sent) - 1]
        if isinstance(answer, Exception):
            raise answer
        return Response(answer)

    monkeypatch.setattr(reporter.requests, "post", post)
    monkeypatch.setattr(reporter.time, "sleep", lambda seconds: None)
    assert reporter.send_results({}, [], token="t") is uploaded
    assert len(sent) == calls


@pytest.mark.parametrize("uploaded, exit_code", [(True, 0), (False, 1)])
def test_launcher_reports_a_failed_upload(monkeypatch, tmp_path, uploaded, exit_code):
    """A scheduled task only sees the exit code."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CIS_TOKEN", "token")
    monkeypatch.setattr(launcher, "run_checks", lambda: [{"check_id": "A", "status": "PASS", "severity": "low"}])
    monkeypatch.setattr(launcher, "send_results", lambda *args: (uploaded, {"id": "1"} if uploaded else "API returned 401"))
    monkeypatch.setattr(launcher.sys, "stdin", None)
    monkeypatch.setattr(launcher.webbrowser, "open", lambda url: pytest.fail("opened a browser unattended"))

    with pytest.raises(SystemExit) as stopped:
        launcher.main()

    assert stopped.value.code == exit_code
    assert (tmp_path / "scan_backup.json").exists() is not uploaded


@pytest.mark.parametrize("program", ["launcher", "scanner"])
@pytest.mark.parametrize("build, name", [(19045, "10"), (22000, "11"), (26300, "11")])
def test_windows_11_is_recognized(monkeypatch, program, build, name):
    module = importlib.import_module(program)
    monkeypatch.setattr(module.platform, "system", lambda: "Windows")
    monkeypatch.setattr(module.platform, "release", lambda: "10")
    monkeypatch.setattr(module.platform, "version", lambda: f"10.0.{build}")
    monkeypatch.setattr(module.sys, "getwindowsversion", lambda: SimpleNamespace(build=build), raising=False)
    assert module.get_os_version() == f"{name} (10.0.{build})"

"""Email service using Resend API"""
import os
import logging
from html import escape
from typing import Optional
import resend

from config_env import FRONTEND_URL, IS_DEV

logger = logging.getLogger(__name__)

# Configure Resend
resend.api_key = os.getenv("RESEND_API_KEY", "")
FROM_EMAIL = os.getenv("FROM_EMAIL", "noreply@cisaudit.com")


def can_send_email() -> bool:
    return bool(resend.api_key)


def send_email(to: str, subject: str, html: str) -> bool:
    """Send email via Resend"""
    if not can_send_email():
        logger.warning("Email not sent because RESEND_API_KEY is not set: %s", subject)
        if IS_DEV:  # the body holds login links, so it must never reach production logs
            logger.info("Email content:\n%s", html)
        return False
    
    try:
        resend.Emails.send({
            "from": FROM_EMAIL,
            "to": to,
            "subject": " ".join(subject.split()),  # a device name may contain a line break
            "html": html
        })
        logger.info("Email sent: %s", subject)
        return True
    except Exception as e:
        logger.error("Failed to send email %r: %s", subject, e)
        return False


def _page(title: str, paragraphs: list[str], button: Optional[tuple[str, str]] = None, footer: str = "") -> str:
    """One plain layout for every email. `paragraphs` are HTML, so values in them must be escaped already."""
    body = "".join(f'<p style="margin: 0 0 16px;">{paragraph}</p>' for paragraph in paragraphs)
    if button:
        label, link = button
        body += f"""
        <p style="margin: 24px 0;"><a href="{escape(link)}" style="display: inline-block; padding: 12px 20px; background: #1b1d1f; color: #ffffff; text-decoration: none; border-radius: 6px; font-weight: bold;">{escape(label)}</a></p>
        <p style="margin: 0 0 16px; font-size: 13px; color: #585d61;">If the button does not work, open this address:<br><a href="{escape(link)}" style="color: #1f4aa8; word-break: break-all;">{escape(link)}</a></p>"""
    return f"""<!DOCTYPE html>
<html lang="en">
<body style="margin: 0; background: #f1f2f0;">
  <div style="max-width: 560px; margin: 0 auto; padding: 32px 16px; font-family: Arial, Helvetica, sans-serif; font-size: 15px; line-height: 1.5; color: #1b1d1f;">
    <p style="margin: 0 0 16px; font-weight: bold;">CIS Audit</p>
    <div style="background: #ffffff; border: 1px solid #d9dcd8; border-radius: 8px; padding: 28px;">
      <h1 style="margin: 0 0 16px; font-size: 21px; line-height: 1.3;">{escape(title)}</h1>
      {body}
    </div>
    <p style="margin: 16px 0 0; font-size: 13px; color: #585d61;">{footer or "This address does not receive replies."}</p>
  </div>
</body>
</html>"""


def _greeting(name: Optional[str]) -> str:
    return f"Hello {escape(name)}," if name else "Hello,"


def send_password_reset_email(email: str, token: str, user_name: Optional[str] = None) -> bool:
    html = _page("Choose a new password", [
        _greeting(user_name),
        "Use this link within 30 minutes to choose a new password. It works once.",
        "If you did not ask for this, you can ignore this email. Your password stays as it is.",
    ], ("Choose a new password", f"{FRONTEND_URL}/reset-password/{token}"))
    return send_email(email, "Reset your CIS Audit password", html)


def send_verification_email(email: str, token: str, user_name: Optional[str] = None) -> bool:
    html = _page("Confirm your email address", [
        _greeting(user_name),
        "Use this link within 24 hours to confirm that this address is yours.",
    ], ("Confirm email address", f"{FRONTEND_URL}/verify-email/{token}"))
    return send_email(email, "Confirm your email address for CIS Audit", html)


ROLE_LABELS = {"admin": "an admin", "auditor": "an auditor", "read_only": "a viewer"}


def send_team_invite_email(email: str, token: str, org_name: str, invited_by: str, role: str) -> bool:
    html = _page(f"Join {org_name}", [
        f"{escape(invited_by)} invited you to join {escape(org_name)} on CIS Audit as {ROLE_LABELS.get(role, 'a member')}.",
        "The invitation works for 3 days.",
    ], ("Accept invitation", f"{FRONTEND_URL}/invite/{token}"))
    return send_email(email, f"{invited_by} invited you to {org_name} on CIS Audit", html)


def send_regression_email(email: str, device_name: str, problems: list[str], score: float, scan_id: str) -> bool:
    """Tell managers that checks which passed in the scan before now fail."""
    items = "".join(f'<li style="margin: 0 0 4px;">{escape(problem)}</li>' for problem in problems[:10])
    more = f"<p>and {len(problems) - 10} more</p>" if len(problems) > 10 else ""
    count = "1 check that passed before now fails" if len(problems) == 1 else f"{len(problems)} checks that passed before now fail"
    html = _page(f"{device_name} got worse", [
        f"In the latest scan of {escape(device_name)}, {count}:",
        f'</p><ul style="margin: 0 0 16px; padding-left: 20px;">{items}</ul>{more}<p style="margin: 0 0 16px;">The score is now {score:.0f}%.',
    ], ("View the scan", f"{FRONTEND_URL}/scans/{scan_id}"), "You get this as an owner or admin. An admin can switch it off under Settings, Alerts.")
    return send_email(email, f"{device_name}: {count}", html)


def send_security_notice(email: str, title: str, message: str) -> bool:
    """Tell people about a change to how they sign in, in case they did not make it themselves."""
    html = _page(title, [
        escape(message),
        f'If this was not you, <a href="{FRONTEND_URL}/forgot-password" style="color: #1f4aa8;">change your password</a> at once and tell an admin of your organization.',
    ])
    return send_email(email, f"{title} - CIS Audit", html)

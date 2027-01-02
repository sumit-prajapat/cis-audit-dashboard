"""Messages to Slack and to the people who manage an organization."""
import logging
from typing import Any, Dict, List

import requests

from config_env import FRONTEND_URL
from services.email_service import send_regression_email

logger = logging.getLogger(__name__)


def _slack_text(text: str) -> str:
    """Names come from scanned devices. Unescaped, one could hold a link or ping a whole channel."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def send_slack_notification(webhook_url: str, message: str, urgent: bool = False) -> bool:
    payload = {"attachments": [{"color": "#c2321f" if urgent else "#5f6a70", "text": message}]}
    try:
        response = requests.post(webhook_url, json=payload, timeout=5)
        response.raise_for_status()
        return True
    except requests.RequestException as error:
        # The address is the key to the channel, and the exception text contains it.
        logger.error("Slack did not accept a message: %s", type(error).__name__)
        return False


def notify_scan(
    settings: Dict[str, Any], managers: List[str], device_name: str, scan_id: str, score: float, critical: int, new_problems: List[str],
) -> None:
    """
    Post every scan to Slack, if it is connected. Email managers only when something got worse,
    so that the emails stay worth reading.
    """
    webhook = settings.get("slack_webhook")
    if webhook:
        lines = [f"Scan of *{_slack_text(device_name)}*: score {score:.0f}%, {critical or 'no'} critical problem{'' if critical == 1 else 's'}"]
        if new_problems:
            lines.append("Passed before, fails now: " + _slack_text(", ".join(new_problems[:10])))
        lines.append(f"<{FRONTEND_URL}/scans/{scan_id}|View the scan>")
        send_slack_notification(webhook, "\n".join(lines), urgent=bool(critical or new_problems))

    if new_problems and settings.get("email_alerts", True):
        for email in managers:
            send_regression_email(email, device_name, new_problems, score, scan_id)

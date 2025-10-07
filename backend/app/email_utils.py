import logging
import smtplib
from typing import Sequence, Mapping, Any, List
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

from .settings import settings

logger = logging.getLogger(__name__)


def extract_impacted_systems(matches: Sequence[Mapping[str, Any]] | None) -> List[str]:
    """Return a de-duplicated list of impacted internal systems from match payloads."""
    impacted: List[str] = []
    if not matches:
        return impacted

    for match in matches:
        if not isinstance(match, Mapping):
            continue
        candidates = [str(match.get(key, "")).strip() for key in ("name", "matched_value")]
        for candidate in candidates:
            if candidate and candidate not in impacted:
                impacted.append(candidate)
    return impacted


def build_high_impact_email(
    title: str,
    *,
    url: str | None,
    topic: str,
    summary: str | None,
    actions: Sequence[str],
    score: float,
    impacted_systems: Sequence[str] | None = None,
) -> tuple[str, str]:
    """Construct a subject/body pair for high impact alerts."""
    safe_title = (title or "Untitled Article").strip() or "Untitled Article"
    safe_topic = (topic or "Unknown").strip() or "Unknown"
    safe_summary = (summary or "No summary provided.").strip() or "No summary provided."
    action_lines = [str(action).strip() for action in actions if str(action).strip()]
    impacted_lines = [str(name).strip() for name in (impacted_systems or []) if str(name).strip()]

    subject = f"High Impact Alert: {safe_title}"
    lines = [
        f"A news article with a high impact score ({score:.1f}) has been detected.",
        "",
        f"Title: {safe_title}",
    ]
    if url:
        lines.append(f"URL: {url}")
    lines.append(f"Topic: {safe_topic}")
    lines.append(f"Summary: {safe_summary}")
    lines.append("")

    if impacted_lines:
        lines.append("Impacted Internal Technologies:")
        lines.extend(f"- {name}" for name in impacted_lines)
        lines.append("")

    if action_lines:
        lines.append("Recommended Actions:")
        lines.extend(f"- {action}" for action in action_lines)
    else:
        lines.append("Recommended Actions: None provided.")

    body = "\n".join(lines)
    return subject, body


async def send_email_notification(subject: str, body: str) -> bool:
    """Send an email notification when email is enabled. Returns True on success."""
    if not settings.email_enabled:
        logger.info("Email notifications are disabled. Skipping email for subject: %s", subject)
        return False

    if not settings.email_host or not settings.email_username or not settings.email_password:
        logger.warning("Email settings are incomplete. Cannot send email for subject: %s", subject)
        return False

    recipients = settings.email_recipient_list()
    if not recipients:
        logger.warning("Email recipients are not configured. Cannot send email for subject: %s", subject)
        return False

    msg = MIMEMultipart()
    msg['From'] = settings.email_sender
    msg['To'] = ", ".join(recipients)
    msg['Subject'] = subject
    msg.attach(MIMEText(body, 'plain'))

    try:
        with smtplib.SMTP(settings.email_host, settings.email_port) as server:
            if settings.email_use_tls:
                server.starttls()
            server.login(settings.email_username, settings.email_password)
            server.send_message(msg, from_addr=settings.email_sender, to_addrs=recipients)
        logger.info(
            "Email notification sent successfully to %s with subject: %s",
            ", ".join(recipients),
            subject,
        )
        return True
    except Exception as e:
        logger.error(
            "Failed to send email notification to %s with subject '%s': %s",
            ", ".join(recipients),
            subject,
            e,
        )
        return False

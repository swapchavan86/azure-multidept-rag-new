"""Best-effort email notifications for ingestion and API operational events."""
import logging
import smtplib
from email.message import EmailMessage

logger = logging.getLogger("notifications")


def send_notification(settings, subject: str, body: str) -> bool:
    """Send an email when SMTP is configured; notification failure never breaks a request."""
    recipient = (getattr(settings, "NOTIFICATION_EMAIL_TO", None) or "").strip()
    host = (getattr(settings, "SMTP_HOST", None) or "").strip()
    sender = (getattr(settings, "SMTP_FROM", None) or
              getattr(settings, "SMTP_USERNAME", None) or "").strip()
    if not recipient or not host or not sender:
        return False
    message = EmailMessage()
    message["Subject"] = subject[:200]
    message["From"] = sender
    message["To"] = recipient
    message.set_content(body[:10000])
    try:
        with smtplib.SMTP(host, settings.SMTP_PORT, timeout=10) as smtp:
            if getattr(settings, "SMTP_USE_TLS", True):
                smtp.starttls()
            username = getattr(settings, "SMTP_USERNAME", None)
            password = getattr(settings, "SMTP_PASSWORD", None)
            if username:
                smtp.login(username, password or "")
            smtp.send_message(message)
        return True
    except Exception:
        logger.exception("email_notification_delivery_failed")
        return False


def notify_ingestion(settings, *, filename: str, department: str,
                     status: str, detail: str = "", job_id: str = "") -> bool:
    subject = f"[Multi-Department RAG] Ingestion {status}: {filename}"
    body = (
        f"Document: {filename}\nDepartment: {department}\nStatus: {status}\n"
        f"Job ID: {job_id or 'synchronous'}\nDetails: {detail or 'No additional details.'}"
    )
    return send_notification(settings, subject, body)


def notify_api_error(settings, *, status_code: int, path: str,
                     request_id: str, detail: str = "") -> bool:
    classification = "rate_limited" if status_code == 429 else "server_error"
    subject = f"[Multi-Department RAG] API {status_code} ({classification})"
    body = (
        f"HTTP status: {status_code}\nClassification: {classification}\n"
        f"Path: {path}\nRequest ID: {request_id}\nDetails: {detail}"
    )
    return send_notification(settings, subject, body)

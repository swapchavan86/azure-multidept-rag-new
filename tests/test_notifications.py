from types import SimpleNamespace

from backend import notifications


def _settings(**overrides):
    values = {
        "SMTP_HOST": "smtp.example.test",
        "SMTP_PORT": 587,
        "SMTP_USERNAME": "sender@example.test",
        "SMTP_PASSWORD": "secret",
        "SMTP_FROM": "rag@example.test",
        "NOTIFICATION_EMAIL_TO": "ops@example.test",
        "SMTP_USE_TLS": True,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_notifications_are_disabled_without_recipient(monkeypatch):
    def unexpected_smtp(*args, **kwargs):
        raise AssertionError("SMTP must not be opened when notifications are disabled")

    monkeypatch.setattr(notifications.smtplib, "SMTP", unexpected_smtp)
    assert notifications.send_notification(
        _settings(NOTIFICATION_EMAIL_TO=""), "subject", "body"
    ) is False


def test_ingestion_notification_sends_document_and_job_context(monkeypatch):
    sent = {}

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            sent["connection"] = (host, port, timeout)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def starttls(self):
            sent["tls"] = True

        def login(self, username, password):
            sent["login"] = (username, password)

        def send_message(self, message):
            sent["message"] = message

    monkeypatch.setattr(notifications.smtplib, "SMTP", FakeSMTP)
    assert notifications.notify_ingestion(
        _settings(), filename="policy.pdf", department="HR",
        status="failed", detail="AzureSearchUnavailable", job_id="job-123",
    )
    assert sent["message"]["To"] == "ops@example.test"
    body = sent["message"].get_content()
    assert "policy.pdf" in body
    assert "AzureSearchUnavailable" in body
    assert "job-123" in body


def test_api_error_notification_classifies_429_and_500(monkeypatch):
    sent = []

    def capture(settings, subject, body):
        sent.append((subject, body))
        return True

    monkeypatch.setattr(notifications, "send_notification", capture)
    assert notifications.notify_api_error(
        _settings(), status_code=429, path="/api/ingest",
        request_id="request-1", detail="rate limit",
    )
    assert notifications.notify_api_error(
        _settings(), status_code=500, path="/api/chat",
        request_id="request-2", detail="internal error",
    )
    assert "429 (rate_limited)" in sent[0][0]
    assert "500 (server_error)" in sent[1][0]
    assert "request-2" in sent[1][1]


def test_smtp_failure_is_best_effort(monkeypatch):
    def broken_smtp(*args, **kwargs):
        raise OSError("SMTP unavailable")

    monkeypatch.setattr(notifications.smtplib, "SMTP", broken_smtp)
    assert notifications.send_notification(_settings(), "subject", "body") is False

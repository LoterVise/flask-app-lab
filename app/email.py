import logging
import threading
from flask import current_app
from flask_mail import Message
from app import mail

mail_logger = logging.getLogger('mail_notifications')
mail_logger.setLevel(logging.INFO)
if not mail_logger.handlers:
    handler = logging.FileHandler('mail.log', encoding='utf-8')
    handler.setFormatter(logging.Formatter('%(asctime)s - %(message)s'))
    mail_logger.addHandler(handler)


def _send_async(app, msg):
    with app.app_context():
        try:
            mail.send(msg)
        except Exception as exc:
            mail_logger.error(f"Помилка відправки email до {msg.recipients}: {exc}")


def send_notification_email(to: str, subject: str, body: str) -> None:
    """Надсилає email-сповіщення через Flask-Mail та логує його у mail.log."""
    if not to:
        return

    msg = Message(subject=subject, recipients=[to], body=body)
    mail_logger.info(f"TO: {to} | SUBJECT: {subject} | BODY: {body}")

    if current_app.config.get('TESTING') or current_app.config.get('MAIL_SUPPRESS_SEND'):
        mail.send(msg)
        return

    if current_app.config.get('MAIL_SERVER'):
        app = current_app._get_current_object()
        thread = threading.Thread(target=_send_async, args=(app, msg), daemon=True)
        thread.start()

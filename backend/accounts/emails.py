import logging
from threading import Thread

from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

log = logging.getLogger(__name__)


def _password_link(user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    # The address comes from settings, never from the request, so it cannot be forged.
    # Browsers never send the part after #, so the token stays out of every server's log.
    return f"{settings.FRONTEND_URL}/reset-password#{uid}/{token}"


def _send_and_log(subject, message, email):
    try:
        send_mail(subject, message, None, [email])
    except Exception as error:
        # Only the kind of failure is logged. The rest could name the person or hold their link.
        log.error("An email could not be sent (%s): %s", subject, type(error).__name__)


def send_password_reset(user):
    """Sent in the background, so neither the wait nor a failure shows that an account exists."""
    message = (
        f"Hello {user.name},\n\nChoose a new password here:\n{_password_link(user)}\n\n"
        "If you did not ask for this, ignore this email."
    )
    Thread(
        target=_send_and_log, args=("Reset your SmartCity password", message, user.email)
    ).start()


def send_officer_welcome(user):
    send_mail(
        "Your SmartCity officer account",
        f"Hello {user.name},\n\nAn officer account was created for you. "
        f"Choose a password here:\n{_password_link(user)}",
        None,
        [user.email],
    )

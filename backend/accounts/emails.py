from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode


def _password_link(user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    # The address comes from settings, never from the request, so it cannot be forged.
    return f"{settings.FRONTEND_URL}/reset-password/{uid}/{token}"


def send_password_reset(user):
    send_mail(
        "Reset your SmartCity password",
        f"Hello {user.name},\n\nChoose a new password here:\n{_password_link(user)}\n\n"
        "If you did not ask for this, ignore this email.",
        None,
        [user.email],
    )


def send_officer_welcome(user):
    send_mail(
        "Your SmartCity officer account",
        f"Hello {user.name},\n\nAn officer account was created for you. "
        f"Choose a password here:\n{_password_link(user)}",
        None,
        [user.email],
    )

"""Limits on failed logins, counted per email and address, and per address overall.

An attempt is counted before the password is checked, under a row lock. Many guesses sent
at the same moment therefore cannot all pass before the first failure is recorded.
"""

import hashlib
from datetime import timedelta

from django.db import transaction
from django.db.models import F
from django.utils import timezone
from rest_framework.throttling import BaseThrottle

from accounts.models import LoginAttempts

WINDOW = timedelta(minutes=15)
MAX_PER_ACCOUNT = 5
MAX_PER_ADDRESS = 30


def _keys(request, email):
    address = BaseThrottle().get_ident(request)
    account = hashlib.sha256(f"account|{email.strip().lower()}|{address}".encode()).hexdigest()
    place = hashlib.sha256(f"address|{address}".encode()).hexdigest()
    return account, place


@transaction.atomic
def start_attempt(request, email):
    """Count one attempt. Return False if this account or address has used up its limit."""
    now = timezone.now()
    rows = []
    for key, limit in zip(_keys(request, email), (MAX_PER_ACCOUNT, MAX_PER_ADDRESS), strict=True):
        LoginAttempts.objects.get_or_create(key=key, defaults={"window_started_at": now})
        row = LoginAttempts.objects.select_for_update().get(key=key)
        if row.window_started_at <= now - WINDOW:
            row.count, row.window_started_at = 0, now
        if row.count >= limit:
            return False
        row.count += 1
        rows.append(row)
    for row in rows:
        row.save()
    return True


@transaction.atomic
def forgive_attempt(request, email):
    """After a successful login, forget failures for the account and uncount this attempt."""
    account, address = _keys(request, email)
    LoginAttempts.objects.filter(key=account).update(count=0)
    LoginAttempts.objects.filter(key=address, count__gt=0).update(count=F("count") - 1)

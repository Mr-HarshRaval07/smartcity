"""Limits on failed logins, counted per email and address, and per address overall.

An attempt is counted before the password is checked, under a row lock. Many guesses sent
at the same moment therefore cannot all pass before the first failure is recorded.
"""

import hashlib
from datetime import timedelta

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from accounts.models import LoginAttempts
from config.client_address import client_address

WINDOW = timedelta(minutes=15)
MAX_PER_ACCOUNT = 5
MAX_PER_ADDRESS = 30


def _keys(request, email):
    address = client_address(request)
    place = hashlib.sha256(f"address|{address}".encode()).hexdigest()
    account = hashlib.sha256(f"account|{email.strip().lower()}|{address}".encode()).hexdigest()
    return place, account


def _lock(key, now):
    """Create the row if needed and lock it in one step, so a clean-up cannot come between."""
    LoginAttempts.objects.bulk_create(
        [LoginAttempts(key=key, window_started_at=now)],
        update_conflicts=True,
        unique_fields=["key"],
        update_fields=["key"],
    )
    return LoginAttempts.objects.get(key=key)


def _remove_old(now):
    old = LoginAttempts.objects.filter(window_started_at__lte=now - WINDOW)
    unused = old.select_for_update(skip_locked=True).values_list("pk", flat=True)[:500]
    LoginAttempts.objects.filter(pk__in=list(unused)).delete()


@transaction.atomic
def start_attempt(request, email):
    """Count one attempt. Return False if this account or address has used up its limit."""
    now = timezone.now()
    rows = []
    # The address comes first, so a blocked address cannot add a row for every email it tries.
    for key, limit in zip(_keys(request, email), (MAX_PER_ADDRESS, MAX_PER_ACCOUNT), strict=True):
        row = _lock(key, now)
        if row.window_started_at <= now - WINDOW:
            row.count, row.window_started_at = 0, now
        if row.count >= limit:
            return False
        row.count += 1
        rows.append(row)
    for row in rows:
        row.save()
    if rows[0].count == 1:
        _remove_old(now)
    return True


@transaction.atomic
def forgive_attempt(request, email):
    """After a successful login, forget failures for the account and uncount this attempt."""
    address, account = _keys(request, email)
    LoginAttempts.objects.filter(key=address, count__gt=0).update(count=F("count") - 1)
    LoginAttempts.objects.filter(key=account).update(count=0)

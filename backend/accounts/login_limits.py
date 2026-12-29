"""Limits on failed logins, counted per email and address, and per address overall."""

import hashlib

from django.core.cache import cache
from rest_framework.throttling import BaseThrottle

WINDOW_SECONDS = 15 * 60
MAX_PER_ACCOUNT = 5
MAX_PER_ADDRESS = 30


def _keys(request, email):
    address = BaseThrottle().get_ident(request)
    account = hashlib.sha256(f"{email.strip().lower()}|{address}".encode()).hexdigest()
    place = hashlib.sha256(address.encode()).hexdigest()
    return f"login:account:{account}", f"login:address:{place}"


def is_blocked(request, email):
    account, address = _keys(request, email)
    return cache.get(account, 0) >= MAX_PER_ACCOUNT or cache.get(address, 0) >= MAX_PER_ADDRESS


def record_failure(request, email):
    for key in _keys(request, email):
        if not cache.add(key, 1, WINDOW_SECONDS):
            try:
                cache.incr(key)
            except ValueError:  # Expired between the two calls.
                cache.set(key, 1, WINDOW_SECONDS)


def clear_account(request, email):
    cache.delete(_keys(request, email)[0])

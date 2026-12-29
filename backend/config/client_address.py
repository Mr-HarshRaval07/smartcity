import ipaddress

from rest_framework.throttling import BaseThrottle, ScopedRateThrottle


def client_address(request):
    """The visitor's address, for limits.

    X-Forwarded-For is ignored unless TRUSTED_PROXIES says how many proxies are in front.
    Then the address is counted from the end that those proxies wrote, because a visitor can
    put anything at the start. One IPv6 customer usually has a whole /64, so it counts as one.
    """
    address = BaseThrottle().get_ident(request)
    try:
        parsed = ipaddress.ip_address(address)
    except ValueError:
        return address
    if parsed.version == 6 and not parsed.ipv4_mapped:
        return str(ipaddress.ip_network(f"{parsed}/64", strict=False))
    return str(getattr(parsed, "ipv4_mapped", None) or parsed)


class AddressThrottle(ScopedRateThrottle):
    """Counts by address even when signed in, so changing account does not reset the limit."""

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": client_address(request)}

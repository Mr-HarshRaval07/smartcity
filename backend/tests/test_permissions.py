"""Every role against every endpoint. A new endpoint fails the test until it is listed here."""

import pytest
from django.urls import get_resolver

PUBLIC = {"anonymous", "citizen", "officer", "admin"}
SIGNED_IN = {"citizen", "officer", "admin"}
CITIZEN = {"citizen"}
OFFICER = {"officer"}
ADMIN = {"admin"}

# (method, address) -> who may use it
ACCESS = {
    ("get", "api/health/"): PUBLIC,
    ("get", "api/auth/me/"): PUBLIC,
    ("post", "api/auth/register/"): {"anonymous"},
    ("post", "api/auth/login/"): PUBLIC,
    ("post", "api/auth/logout/"): SIGNED_IN,
    ("post", "api/auth/password-reset/"): PUBLIC,
    ("post", "api/auth/password-reset/confirm/"): PUBLIC,
    ("get", "api/admin/departments/"): ADMIN,
    ("post", "api/admin/departments/"): ADMIN,
    ("patch", "api/admin/departments/<int:pk>/"): ADMIN,
    ("get", "api/admin/officers/"): ADMIN,
    ("post", "api/admin/officers/"): ADMIN,
    ("patch", "api/admin/officers/<int:pk>/"): ADMIN,
    ("get", "api/admin/categories/"): ADMIN,
    ("patch", "api/admin/categories/<int:pk>/"): ADMIN,
    ("get", "api/admin/changes/"): ADMIN,
    ("get", "api/admin/dashboard/"): ADMIN,
    ("post", "api/admin/queue/retry/"): ADMIN,
    ("get", "api/categories/"): SIGNED_IN,
    ("get", "api/complaints/"): SIGNED_IN,
    ("post", "api/complaints/"): CITIZEN,
    ("get", "api/complaints/<int:pk>/"): SIGNED_IN,
    ("post", "api/complaints/<int:pk>/start-review/"): ADMIN,
    ("post", "api/complaints/<int:pk>/verify/"): ADMIN,
    ("post", "api/complaints/<int:pk>/reject/"): ADMIN,
    ("post", "api/complaints/<int:pk>/assign/"): ADMIN,
    ("post", "api/complaints/<int:pk>/reassign/"): ADMIN,
    ("post", "api/complaints/<int:pk>/change-priority/"): ADMIN,
    ("post", "api/complaints/<int:pk>/return-proof/"): ADMIN,
    ("post", "api/complaints/<int:pk>/approve/"): ADMIN,
    ("post", "api/complaints/<int:pk>/start-work/"): OFFICER,
    ("post", "api/complaints/<int:pk>/add-note/"): OFFICER,
    ("post", "api/complaints/<int:pk>/submit-proof/"): OFFICER,
    ("get", "api/photos/<int:pk>/"): SIGNED_IN,
}
METHODS = {"get", "post", "put", "patch", "delete"}


def endpoints(patterns, prefix=""):
    for pattern in patterns:
        address = prefix + str(pattern.pattern)
        if hasattr(pattern, "url_patterns"):
            yield from endpoints(pattern.url_patterns, address)
        else:
            view = pattern.callback.view_class
            allowed = set(getattr(view, "http_method_names", METHODS))
            for method in METHODS & allowed:
                if hasattr(view, method):
                    yield method, address


def test_every_endpoint_is_listed():
    assert set(endpoints(get_resolver().url_patterns)) == set(ACCESS)


@pytest.mark.parametrize("role", ["anonymous", "citizen", "officer", "admin"])
@pytest.mark.parametrize("method, address", ACCESS)
def test_access(request, api, role, method, address):
    if role != "anonymous":
        api.force_login(request.getfixturevalue(role))
    url = "/" + address.replace("<int:pk>", "999999")
    status = getattr(api, method)(url, {}, format="json").status_code
    if role in ACCESS[method, address]:
        # Allowed: empty data may be invalid (400) and the record may not exist (404).
        assert status in {200, 201, 204, 400, 404}
    else:
        assert status == 403

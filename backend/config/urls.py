from django.conf import settings
from django.urls import include, path, re_path

from config.health import health
from config.pages import FrontendView

urlpatterns = [
    path("api/health/", health, name="health"),
    path("api/", include("accounts.urls")),
    path("api/", include("complaints.urls")),
    path("api/", include("dashboard.urls")),
]

if settings.FRONTEND_BUILD:
    urlpatterns.append(re_path(r"^(?!api/)(?P<path>.*)$", FrontendView.as_view()))

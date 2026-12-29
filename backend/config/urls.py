from django.urls import include, path

from config.health import health

urlpatterns = [
    path("api/health/", health, name="health"),
    path("api/", include("accounts.urls")),
    path("api/", include("complaints.urls")),
    path("api/", include("dashboard.urls")),
]

from django.urls import path

from dashboard.views import DashboardView, RetryQueueView

urlpatterns = [
    path("admin/dashboard/", DashboardView.as_view(), name="dashboard"),
    path("admin/queue/retry/", RetryQueueView.as_view(), name="retry-queue"),
]

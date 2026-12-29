from django.urls import path

from dashboard.views import DashboardView

urlpatterns = [path("admin/dashboard/", DashboardView.as_view(), name="dashboard")]

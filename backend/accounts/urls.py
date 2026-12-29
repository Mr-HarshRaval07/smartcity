from django.urls import path

from accounts import views

urlpatterns = [
    path("auth/me/", views.CurrentUserView.as_view(), name="me"),
    path("auth/register/", views.RegisterView.as_view(), name="register"),
    path("auth/login/", views.LoginView.as_view(), name="login"),
    path("auth/logout/", views.LogoutView.as_view(), name="logout"),
    path("auth/password-reset/", views.PasswordResetView.as_view(), name="password-reset"),
    path(
        "auth/password-reset/confirm/",
        views.PasswordResetConfirmView.as_view(),
        name="password-reset-confirm",
    ),
    path("admin/departments/", views.DepartmentListView.as_view(), name="departments"),
    path("admin/departments/<int:pk>/", views.DepartmentDetailView.as_view(), name="department"),
    path("admin/officers/", views.OfficerListView.as_view(), name="officers"),
    path("admin/officers/<int:pk>/", views.OfficerDetailView.as_view(), name="officer"),
    path(
        "admin/categories/",
        views.CategoryDepartmentListView.as_view(),
        name="category-departments",
    ),
    path(
        "admin/categories/<int:pk>/",
        views.CategoryDepartmentView.as_view(),
        name="category-department",
    ),
    path("admin/changes/", views.StaffChangeListView.as_view(), name="staff-changes"),
]

from rest_framework.permissions import SAFE_METHODS, BasePermission

from accounts.models import Role


class HasRole(BasePermission):
    def __init__(self, role):
        self.role = role

    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == self.role


class IsSignedOut(BasePermission):
    message = "Log out before creating another account."

    def has_permission(self, request, view):
        return not request.user.is_authenticated


class IsAdmin(HasRole):
    def __init__(self):
        super().__init__(Role.ADMIN)


class ManagesStaff(IsAdmin):
    """Admins, except that the shared demo admin may only look."""

    def has_permission(self, request, view):
        allowed = super().has_permission(request, view)
        return allowed and (request.method in SAFE_METHODS or not request.user.is_demo)

from rest_framework.permissions import BasePermission

from accounts.models import Role


class HasRole(BasePermission):
    def __init__(self, role):
        self.role = role

    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == self.role


class IsAdmin(HasRole):
    def __init__(self):
        super().__init__(Role.ADMIN)

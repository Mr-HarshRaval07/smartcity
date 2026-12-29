from django.contrib.auth import authenticate, login, logout
from django.db import transaction
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from accounts import login_limits
from accounts.emails import send_officer_welcome, send_password_reset
from accounts.models import Department, Role, User
from accounts.permissions import ManagesStaff
from accounts.serializers import (
    CurrentUserSerializer,
    DepartmentSerializer,
    LoginSerializer,
    OfficerSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetSerializer,
    RegisterSerializer,
)
from complaints import auto_assign


# Django REST Framework only checks CSRF for signed-in users, so public forms ask for it here.
@method_decorator(csrf_protect, name="dispatch")
class PublicFormView(APIView):
    permission_classes = [AllowAny]


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CurrentUserView(APIView):
    """Return the signed-in user, or null. Also gives the browser its CSRF cookie."""

    permission_classes = [AllowAny]

    def get(self, request):
        user = request.user if request.user.is_authenticated else None
        return Response({"user": CurrentUserSerializer(user).data if user else None})


class RegisterView(PublicFormView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "register"

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        login(request, user)
        return Response({"user": CurrentUserSerializer(user).data}, status=status.HTTP_201_CREATED)


class LoginView(PublicFormView):
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]
        if not login_limits.start_attempt(request, email):
            return Response(
                {"detail": "Too many failed attempts. Try again in 15 minutes."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        user = authenticate(request, username=email, password=serializer.validated_data["password"])
        if user is None:
            # The same message for a wrong password, unknown email or deactivated account.
            return Response({"detail": "Incorrect email or password."}, status=400)
        login_limits.forgive_attempt(request, email)
        login(request, user)
        return Response({"user": CurrentUserSerializer(user).data})


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PasswordResetView(PublicFormView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password-reset"

    def post(self, request):
        serializer = PasswordResetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].strip().lower()
        user = User.objects.filter(email=email, is_active=True, is_demo=False).first()
        if user:
            send_password_reset(user)
        return Response({"detail": "If that account exists, a reset link has been sent."})


class PasswordResetConfirmView(PublicFormView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password-reset"

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.user
        user.set_password(serializer.validated_data["password"])
        user.save(update_fields=["password"])
        return Response({"detail": "Your password has been changed."})


class DepartmentListView(generics.ListCreateAPIView):
    permission_classes = [ManagesStaff]
    queryset = Department.objects.all()
    serializer_class = DepartmentSerializer


class DepartmentDetailView(generics.UpdateAPIView):
    permission_classes = [ManagesStaff]
    queryset = Department.objects.all()
    serializer_class = DepartmentSerializer
    http_method_names = ["patch", "options"]


class OfficerListView(generics.ListCreateAPIView):
    permission_classes = [ManagesStaff]
    queryset = User.objects.filter(role=Role.OFFICER).select_related("department").order_by("name")
    serializer_class = OfficerSerializer

    def get_queryset(self):
        officers = super().get_queryset().annotate(active_work=auto_assign.active_work())
        return officers.filter(is_demo=True) if self.request.user.is_demo else officers

    def perform_create(self, serializer):
        # If the email cannot be sent, no half-made account is left behind.
        with transaction.atomic():
            officer = serializer.save()
            send_officer_welcome(officer)
        auto_assign.fill(officer.department_id, officer.is_demo)


class OfficerDetailView(generics.UpdateAPIView):
    permission_classes = [ManagesStaff]
    # Locked, so an officer cannot be given a complaint while being moved or deactivated.
    queryset = User.objects.filter(role=Role.OFFICER).select_for_update()
    serializer_class = OfficerSerializer
    http_method_names = ["patch", "options"]

    def update(self, request, *args, **kwargs):
        with transaction.atomic():
            response = super().update(request, *args, **kwargs)
        # They may have become available to a department with complaints waiting.
        auto_assign.fill(self.officer.department_id, self.officer.is_demo)
        return response

    def perform_update(self, serializer):
        self.officer = serializer.save()

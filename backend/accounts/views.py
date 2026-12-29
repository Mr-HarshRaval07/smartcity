from django.contrib.auth import authenticate, login, logout
from django.db import connection, transaction
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts import login_limits
from accounts.emails import send_officer_welcome, send_password_reset
from accounts.models import Department, Role, StaffChange, User
from accounts.permissions import IsSignedOut, ManagesStaff
from accounts.serializers import (
    CategoryDepartmentSerializer,
    CurrentUserSerializer,
    DepartmentSerializer,
    LoginSerializer,
    OfficerSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetSerializer,
    RegisterSerializer,
    StaffChangeSerializer,
)
from complaints import auto_assign, services
from complaints.models import Category
from config.client_address import AddressThrottle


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
    permission_classes = [IsSignedOut]
    throttle_classes = [AddressThrottle]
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
    throttle_classes = [AddressThrottle]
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
    throttle_classes = [AddressThrottle]
    throttle_scope = "password-reset"

    @transaction.atomic
    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.user
        user.set_password(serializer.validated_data["password"])
        user.save(update_fields=["password"])
        return Response({"detail": "Your password has been changed."})


def lock_departments():
    """Staff changes wait for each other and for automatic assignment, which locks these first."""
    list(Department.objects.select_for_update().order_by("pk"))


def record(admin, *notes):
    StaffChange.objects.bulk_create(StaffChange(admin=admin, note=note) for note in notes)


class DepartmentListView(generics.ListCreateAPIView):
    permission_classes = [ManagesStaff]
    queryset = Department.objects.all()
    serializer_class = DepartmentSerializer

    @transaction.atomic
    def perform_create(self, serializer):
        department = serializer.save()
        record(self.request.user, f"Added the department {department.name}")


class DepartmentDetailView(generics.UpdateAPIView):
    permission_classes = [ManagesStaff]
    queryset = Department.objects.all()
    serializer_class = DepartmentSerializer
    http_method_names = ["patch", "options"]

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        lock_departments()
        return super().update(request, *args, **kwargs)

    def perform_update(self, serializer):
        old_name, was_active = serializer.instance.name, serializer.instance.is_active
        department = serializer.save()
        if department.name != old_name:
            record(self.request.user, f"Renamed the department {old_name} to {department.name}")
        if department.is_active != was_active:
            verb = "Reopened" if department.is_active else "Closed"
            record(self.request.user, f"{verb} the department {department.name}")


class CategoryDepartmentListView(generics.ListAPIView):
    """Which department handles each category of complaint."""

    permission_classes = [ManagesStaff]
    queryset = Category.objects.select_related("department")
    serializer_class = CategoryDepartmentSerializer


class CategoryDepartmentView(generics.UpdateAPIView):
    permission_classes = [ManagesStaff]
    queryset = Category.objects.select_related("department")
    serializer_class = CategoryDepartmentSerializer
    http_method_names = ["patch", "options"]

    def update(self, request, *args, **kwargs):
        with transaction.atomic():
            lock_departments()
            response = super().update(request, *args, **kwargs)
        # Waiting complaints have moved to the new department's queue.
        for is_demo in (False, True):
            auto_assign.try_fill(response.data["department"], is_demo)
        return response

    def perform_update(self, serializer):
        old = serializer.instance.department
        category = serializer.save()
        if category.department != old:
            record(
                self.request.user,
                f"Moved the category {category.name} from {old.name} to {category.department.name}",
            )


class OfficerListView(generics.ListCreateAPIView):
    permission_classes = [ManagesStaff]
    queryset = User.objects.filter(role=Role.OFFICER).select_related("department").order_by("name")
    serializer_class = OfficerSerializer

    def get_queryset(self):
        officers = (
            super()
            .get_queryset()
            .annotate(
                active_work=auto_assign.active_work(), proofs_waiting=auto_assign.proofs_waiting()
            )
        )
        return officers.filter(is_demo=True) if self.request.user.is_demo else officers

    def perform_create(self, serializer):
        # If the email cannot be sent, no half-made account is left behind.
        with transaction.atomic():
            officer = serializer.save()
            # Checking the link to the department waits for anyone closing it, so look again
            # after that. A full lock would hold up its assignments while the email is sent.
            connection.check_constraints()
            if not Department.objects.filter(pk=officer.department_id, is_active=True).exists():
                raise ValidationError({"department": ["This department has just been closed."]})
            record(
                self.request.user, f"Added the officer {officer.name} to {officer.department.name}"
            )
            send_officer_welcome(officer)
        auto_assign.try_fill(officer.department_id, officer.is_demo)


class OfficerDetailView(generics.UpdateAPIView):
    permission_classes = [ManagesStaff]
    # Locked, so an officer cannot be given a complaint while being moved or deactivated.
    queryset = User.objects.filter(role=Role.OFFICER).select_for_update()
    serializer_class = OfficerSerializer
    http_method_names = ["patch", "options"]

    def update(self, request, *args, **kwargs):
        with transaction.atomic():
            lock_departments()
            if request.data.get("hand_over") is True and request.data.get("is_active") is False:
                self.hand_over()
            response = super().update(request, *args, **kwargs)
        # They may be free for waiting complaints, or have just handed some over.
        auto_assign.try_fill(self.officer.department_id, self.officer.is_demo)
        return response

    def hand_over(self):
        # Before the officer is locked, because complaints are always locked before officers.
        officer = generics.get_object_or_404(User, pk=self.kwargs["pk"], role=Role.OFFICER)
        count = services.hand_over(self.request.user, officer)
        if count:
            work = "1 complaint" if count == 1 else f"{count} complaints"
            record(self.request.user, f"Put {work} of {officer.name} back in the queue")

    def perform_update(self, serializer):
        officer = serializer.instance
        old_name, old_department, was_active = officer.name, officer.department, officer.is_active
        self.officer = officer = serializer.save()
        notes = []
        if officer.name != old_name:
            notes.append(f"Renamed the officer {old_name} to {officer.name}")
        if officer.department != old_department:
            notes.append(
                f"Moved the officer {officer.name} from {old_department.name} "
                f"to {officer.department.name}"
            )
        if officer.is_active != was_active:
            verb = "Reactivated" if officer.is_active else "Deactivated"
            notes.append(f"{verb} the officer {officer.name}")
        record(self.request.user, *notes)


class StaffChangeListView(generics.ListAPIView):
    """The latest changes made by admins to staff, departments and categories."""

    permission_classes = [ManagesStaff]
    serializer_class = StaffChangeSerializer

    def get_queryset(self):
        # The demo login is shared, so it must not show the names of real officers.
        if self.request.user.is_demo:
            return StaffChange.objects.none()
        return StaffChange.objects.select_related("admin")[:30]

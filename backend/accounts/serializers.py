from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from rest_framework import serializers

from accounts.models import Department, Role, StaffChange, User
from complaints.models import Category, Status

EMAIL_TAKEN = "An account with this email already exists."


def check_password(password, user):
    try:
        validate_password(password, user)
    except DjangoValidationError as error:
        raise serializers.ValidationError({"password": error.messages}) from error


def check_email_is_free(email):
    email = email.strip().lower()
    if User.objects.filter(email=email).exists():
        raise serializers.ValidationError(EMAIL_TAKEN)
    return email


def create_user(**fields):
    """Two people can pass the check above at the same moment. The database stops the second."""
    try:
        with transaction.atomic():
            return User.objects.create_user(**fields)
    except IntegrityError as error:
        if not User.objects.filter(email=fields["email"]).exists():
            raise
        raise serializers.ValidationError({"email": [EMAIL_TAKEN]}) from error


class CurrentUserSerializer(serializers.ModelSerializer):
    department = serializers.CharField(source="department.name", default=None, read_only=True)

    class Meta:
        model = User
        fields = ["id", "email", "name", "role", "department", "is_demo"]
        read_only_fields = fields


class RegisterSerializer(serializers.Serializer):
    """Creates citizens only. Any role sent by the client is ignored."""

    email = serializers.EmailField(max_length=254, validators=[])
    name = serializers.CharField(max_length=150)
    password = serializers.CharField(max_length=128, write_only=True, trim_whitespace=False)

    def validate_email(self, value):
        return check_email_is_free(value)

    def validate(self, data):
        check_password(data["password"], User(email=data["email"], name=data["name"]))
        return data

    def create(self, data):
        return create_user(**data, role=Role.CITIZEN)


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(max_length=128, trim_whitespace=False)


class PasswordResetSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)


class PasswordResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField(max_length=64)
    token = serializers.CharField(max_length=128)
    password = serializers.CharField(max_length=128, trim_whitespace=False)

    def validate(self, data):
        try:
            pk = int(force_str(urlsafe_base64_decode(data["uid"])))
            # Locked, so one link cannot be used twice at the same moment.
            user = User.objects.select_for_update().get(pk=pk, is_active=True)
        except (ValueError, OverflowError, User.DoesNotExist):
            user = None
        if user is None or not default_token_generator.check_token(user, data["token"]):
            raise serializers.ValidationError("This link is invalid or has expired.")
        check_password(data["password"], user)
        self.user = user
        return data


class DepartmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Department
        fields = ["id", "name", "is_active"]

    def validate_name(self, value):
        same = Department.objects.filter(name__iexact=value)
        if self.instance:
            same = same.exclude(pk=self.instance.pk)
        if same.exists():
            raise serializers.ValidationError("A department with this name already exists.")
        return value

    def validate_is_active(self, value):
        if self.instance and not value and self.instance.officers.filter(is_active=True).exists():
            raise serializers.ValidationError("Move or deactivate its officers first.")
        if self.instance and not value and self.instance.categories.exists():
            raise serializers.ValidationError("Move its complaint categories first.")
        return value


class CategoryDepartmentSerializer(serializers.ModelSerializer):
    department = serializers.PrimaryKeyRelatedField(
        queryset=Department.objects.filter(is_active=True)
    )

    class Meta:
        model = Category
        fields = ["id", "name", "department"]
        read_only_fields = ["name"]


class StaffChangeSerializer(serializers.ModelSerializer):
    admin = serializers.CharField(source="admin.name")

    class Meta:
        model = StaffChange
        fields = ["id", "admin", "note", "created_at"]
        read_only_fields = fields


class OfficerSerializer(serializers.ModelSerializer):
    department = serializers.PrimaryKeyRelatedField(
        queryset=Department.objects.filter(is_active=True)
    )
    department_name = serializers.CharField(source="department.name", read_only=True)
    # Added by the list view only. See complaints/auto_assign.py.
    active_work = serializers.IntegerField(read_only=True, default=None)
    proofs_waiting = serializers.IntegerField(read_only=True, default=None)

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "name",
            "department",
            "department_name",
            "is_active",
            "is_demo",
            "active_work",
            "proofs_waiting",
        ]
        read_only_fields = ["is_demo"]
        extra_kwargs = {"email": {"validators": []}}

    def validate_email(self, value):
        if self.instance:
            if value.strip().lower() != self.instance.email:
                raise serializers.ValidationError("The email address cannot be changed.")
            return self.instance.email
        return check_email_is_free(value)

    def validate_department(self, value):
        if self.instance and value != self.instance.department and self._open_work().exists():
            raise serializers.ValidationError("Reassign this officer's open complaints first.")
        return value

    def validate_is_active(self, value):
        # An inactive officer cannot sign in, so their complaints would be stuck.
        if self.instance and self.instance.is_active and not value:
            proofs = self._open_work().filter(complaint__status=Status.RESOLUTION_SUBMITTED)
            if proofs.exists():
                raise serializers.ValidationError("Approve or return this officer's proof first.")
            if self._open_work().exists():
                raise serializers.ValidationError("Hand over this officer's open complaints first.")
        return value

    def _open_work(self):
        return self.instance.assignments.filter(ended_at=None).exclude(
            complaint__status=Status.RESOLVED
        )

    def validate(self, data):
        department = data.get("department") or self.instance.department
        if data.get("is_active") and not department.is_active:
            raise serializers.ValidationError(
                {"is_active": ["Reopen the department or move the officer first."]}
            )
        return data

    def create(self, data):
        # No password: the officer chooses one from the emailed link.
        return create_user(**data, role=Role.OFFICER)

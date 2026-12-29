from rest_framework import serializers

from accounts.models import Role, User
from complaints.auto_assign import place_in_queue
from complaints.models import Category, Complaint, ComplaintPhoto, Priority, Status, SubType
from complaints.services import available_actions
from predictions.services import admin_panel


class SubTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = SubType
        fields = ["id", "name"]


class CategorySerializer(serializers.ModelSerializer):
    sub_types = SubTypeSerializer(many=True, read_only=True)

    class Meta:
        model = Category
        fields = ["id", "name", "sub_types"]


class ReportSerializer(serializers.ModelSerializer):
    """What a citizen may send. Status, priority and times are never accepted."""

    latitude = serializers.DecimalField(9, 6, min_value=-90, max_value=90)
    longitude = serializers.DecimalField(9, 6, min_value=-180, max_value=180)

    class Meta:
        model = Complaint
        fields = ["title", "description", "sub_type", "latitude", "longitude", "address"]


class NoteSerializer(serializers.Serializer):
    note = serializers.CharField(max_length=1000)


class PrioritySerializer(serializers.Serializer):
    priority = serializers.ChoiceField(Priority.choices)


class AssignSerializer(serializers.Serializer):
    officer = serializers.PrimaryKeyRelatedField(queryset=User.objects.filter(role=Role.OFFICER))


# What each action needs. Actions that are not listed need nothing.
ACTION_INPUT = {
    "verify": PrioritySerializer,
    "change-priority": PrioritySerializer,
    "reject": NoteSerializer,
    "return-proof": NoteSerializer,
    "add-note": NoteSerializer,
    "submit-proof": NoteSerializer,
    "assign": AssignSerializer,
    "reassign": AssignSerializer,
}


class PhotoSerializer(serializers.ModelSerializer):
    class Meta:
        model = ComplaintPhoto
        fields = ["id", "kind", "submission_round"]


class ComplaintListSerializer(serializers.ModelSerializer):
    category = serializers.CharField(source="sub_type.category.name")
    sub_type = serializers.CharField(source="sub_type.name")
    # Added by the list view for admins only. Everyone else gets null.
    risk_level = serializers.CharField(default=None)

    class Meta:
        model = Complaint
        fields = [
            "id",
            "number",
            "title",
            "category",
            "sub_type",
            "status",
            "priority",
            "reported_at",
            "deadline_at",
            "is_overdue",
            "risk_level",
            "is_demo",
        ]
        read_only_fields = fields


# Shown in the history for steps that no person did.
APP_NAME = "SmartCity"
ASSIGNMENT = ("assign", "reassign", "auto-assign", "hand-over")


def seconds(duration):
    return None if duration is None else int(duration.total_seconds())


class ComplaintSerializer(ComplaintListSerializer):
    """One complaint, with only the parts the signed-in person may see."""

    latitude = serializers.FloatField()
    longitude = serializers.FloatField()
    elapsed_seconds = serializers.SerializerMethodField()
    remaining_seconds = serializers.SerializerMethodField()
    photos = serializers.SerializerMethodField()
    history = serializers.SerializerMethodField()
    actions = serializers.SerializerMethodField()
    admin = serializers.SerializerMethodField()

    class Meta(ComplaintListSerializer.Meta):
        fields = [
            *ComplaintListSerializer.Meta.fields,
            "description",
            "latitude",
            "longitude",
            "address",
            "assigned_at",
            "resolved_at",
            "elapsed_seconds",
            "remaining_seconds",
            "photos",
            "history",
            "actions",
            "admin",
        ]
        read_only_fields = fields

    @property
    def user(self):
        return self.context["request"].user

    def get_elapsed_seconds(self, complaint):
        return seconds(complaint.elapsed)

    def get_remaining_seconds(self, complaint):
        return seconds(complaint.remaining)

    def get_photos(self, complaint):
        return PhotoSerializer(complaint.photos.visible_to(self.user), many=True).data

    def get_actions(self, complaint):
        return available_actions(self.user, complaint)

    def get_history(self, complaint):
        events = list(complaint.history.select_related("actor"))
        if self.user.role == Role.ADMIN:
            return [
                self._event(event, event.actor.name if event.actor else APP_NAME, event.note)
                for event in events
            ]
        if self.user.role == Role.OFFICER:
            # No names, and no assignment notes, which say how busy a colleague is.
            return [
                self._event(
                    event, self._role(event), "" if event.action in ASSIGNMENT else event.note
                )
                for event in events
            ]
        # Citizens see status changes, the reason for a rejection and the approved summary.
        proofs = [event.pk for event in events if event.action == "submit-proof"]
        approved = proofs[-1] if proofs and complaint.status == Status.RESOLVED else None
        return [
            self._event(
                event,
                self._role(event),
                event.note if event.action == "reject" or event.pk == approved else "",
            )
            for event in events
            if event.old_status != event.new_status
        ]

    def _role(self, event):
        return event.actor.get_role_display() if event.actor else APP_NAME

    def _event(self, event, by, note):
        return {
            "id": event.pk,
            "action": event.action,
            "new_status": event.new_status,
            "by": by,
            "note": note,
            "created_at": event.created_at,
        }

    def get_admin(self, complaint):
        if self.user.role != Role.ADMIN:
            return None
        assignment = complaint.assignments.filter(ended_at=None).select_related("officer").first()
        department = complaint.sub_type.category.department
        return {
            "citizen": complaint.citizen.name,
            "citizen_email": complaint.citizen.email,
            "department": {"id": department.pk, "name": department.name},
            "officer": assignment
            and {
                "id": assignment.officer_id,
                "name": assignment.officer.name,
                "is_active": assignment.officer.is_active,
            },
            "queue": place_in_queue(complaint),
            "prediction": admin_panel(complaint),
        }

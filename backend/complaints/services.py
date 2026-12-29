"""Every change to a complaint goes through this module.

RULES is the workflow table from the specification. Each action locks the complaint,
checks the table, then saves the change and its history in one transaction.
"""

from datetime import timedelta
from typing import NamedTuple

from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from rest_framework import status as http
from rest_framework.exceptions import APIException, NotFound, PermissionDenied, ValidationError

from accounts.models import Role, User
from complaints import photos
from complaints.models import (
    Assignment,
    Complaint,
    ComplaintPhoto,
    Priority,
    Status,
    StatusHistory,
)
from predictions.services import store_prediction

S = Status

PRIORITY_LIMITS = {
    Priority.CRITICAL: timedelta(days=1),
    Priority.HIGH: timedelta(days=2),
    Priority.MEDIUM: timedelta(days=5),
    Priority.LOW: timedelta(days=10),
}


class Rule(NamedTuple):
    role: str
    sources: tuple
    target: str | None  # None keeps the current status.


RULES = {
    "start-review": Rule(Role.ADMIN, (S.SUBMITTED,), S.UNDER_REVIEW),
    "verify": Rule(Role.ADMIN, (S.UNDER_REVIEW,), S.VERIFIED),
    "reject": Rule(Role.ADMIN, (S.UNDER_REVIEW,), S.REJECTED),
    "assign": Rule(Role.ADMIN, (S.VERIFIED,), S.ASSIGNED),
    "reassign": Rule(Role.ADMIN, (S.ASSIGNED, S.IN_PROGRESS), S.ASSIGNED),
    "change-priority": Rule(
        Role.ADMIN, (S.VERIFIED, S.ASSIGNED, S.IN_PROGRESS, S.RESOLUTION_SUBMITTED), None
    ),
    "return-proof": Rule(Role.ADMIN, (S.RESOLUTION_SUBMITTED,), S.IN_PROGRESS),
    "approve": Rule(Role.ADMIN, (S.RESOLUTION_SUBMITTED,), S.RESOLVED),
    "start-work": Rule(Role.OFFICER, (S.ASSIGNED,), S.IN_PROGRESS),
    "add-note": Rule(Role.OFFICER, (S.ASSIGNED, S.IN_PROGRESS), None),
    "submit-proof": Rule(Role.OFFICER, (S.IN_PROGRESS,), S.RESOLUTION_SUBMITTED),
}


class Conflict(APIException):
    status_code = http.HTTP_409_CONFLICT
    default_detail = "This complaint has changed. Reload the page and try again."


def available_actions(user, complaint):
    return [
        action
        for action, rule in RULES.items()
        if rule.role == user.role and complaint.status in rule.sources
    ]


def _clean(user, uploads, **options):
    pictures = photos.clean_all(uploads, **options)
    # Demo logins are shared, so a visitor's own picture must not be shown to the next visitor.
    return [photos.demo_picture() for _ in pictures] if user.is_demo else pictures


def report(citizen, uploads, **fields):
    pictures = _clean(citizen, uploads)
    with photos.stored(pictures) as files, transaction.atomic():
        complaint = Complaint.objects.create(citizen=citizen, is_demo=citizen.is_demo, **fields)
        _add_photos(complaint, citizen, ComplaintPhoto.Kind.REPORT, files)
        StatusHistory.objects.create(
            complaint=complaint,
            actor=citizen,
            action="report",
            new_status=complaint.status,
            created_at=complaint.reported_at,
        )
        store_prediction(complaint)
    return complaint


def perform(user, pk, action, *, note="", priority=None, officer=None, uploads=(), at=None):
    """Do one action from RULES, or raise 400, 403, 404 or 409 and change nothing.

    `at` lets the demo data be created in the past.
    """
    now = at or timezone.now()
    pictures = _clean(user, uploads, required=action == "submit-proof")
    with photos.stored(pictures) as files, transaction.atomic():
        complaint = _lock(user, pk, action)
        old_status = complaint.status
        if action in ("verify", "change-priority"):
            note = _set_priority(complaint, priority)
        elif action in ("assign", "reassign"):
            note = _assign(complaint, officer, user, now)
        elif action == "add-note":
            _add_photos(complaint, user, ComplaintPhoto.Kind.PROGRESS, files)
        elif action == "submit-proof":
            last = complaint.photos.aggregate(last=Max("submission_round"))["last"] or 0
            _add_photos(complaint, user, ComplaintPhoto.Kind.PROOF, files, last + 1)
        elif action == "approve":
            complaint.resolved_at = now
        complaint.status = RULES[action].target or old_status
        complaint.save()
        StatusHistory.objects.create(
            complaint=complaint,
            actor=user,
            action=action,
            old_status=old_status,
            new_status=complaint.status,
            note=note,
            created_at=now,
        )
    return complaint


def assign_automatically(complaint, officer, active, is_full):
    """Save an assignment chosen by auto_assign.py, which holds the locks. Returns its time."""
    now = timezone.now()
    note = f"{_assign(complaint, officer, None, now)} automatically, with {active} active"
    if is_full:
        note += f". Above the usual limit because the priority is {complaint.priority.title()}"
    old_status, complaint.status = complaint.status, Status.ASSIGNED
    complaint.save()
    StatusHistory.objects.create(
        complaint=complaint,
        actor=None,
        action="auto-assign",
        old_status=old_status,
        new_status=complaint.status,
        note=note,
        created_at=now,
    )
    return now


def hand_over(admin, officer):
    """Put an officer's unfinished complaints back in the queue. Call it in a transaction.

    The deadline does not change. auto_assign.py then gives them out in the usual order.
    """
    now = timezone.now()
    held = officer.assignments.filter(ended_at=None).values("complaint")
    unfinished = (Status.ASSIGNED, Status.IN_PROGRESS)
    complaints = Complaint.objects.filter(pk__in=held, status__in=unfinished).order_by("pk")
    count = 0
    for complaint in complaints.select_for_update():
        # Looked up after the lock, because the complaint may have moved while we waited.
        if not complaint.assignments.filter(ended_at=None, officer=officer).update(ended_at=now):
            continue
        old_status, complaint.status = complaint.status, Status.VERIFIED
        complaint.save()
        StatusHistory.objects.create(
            complaint=complaint,
            actor=admin,
            action="hand-over",
            old_status=old_status,
            new_status=complaint.status,
            note=f"Handed over by {officer.name}",
            created_at=now,
        )
        count += 1
    return count


def _lock(user, pk, action):
    """Lock the complaint, then check access and status using what is true now."""
    complaint = Complaint.objects.select_for_update().filter(pk=pk).first()
    # A separate query, so a reassignment that finished while we waited is seen.
    if complaint is None or not Complaint.objects.visible_to(user).filter(pk=pk).exists():
        raise NotFound
    rule = RULES[action]
    if user.role != rule.role:
        raise PermissionDenied
    if complaint.status not in rule.sources:
        raise Conflict
    return complaint


def _set_priority(complaint, priority):
    old = complaint.get_priority_display()
    if priority == complaint.priority:
        raise ValidationError({"priority": ["This is already the priority."]})
    complaint.priority = priority
    if complaint.assigned_at:
        complaint.deadline_at = complaint.assigned_at + PRIORITY_LIMITS[priority]
    new = complaint.get_priority_display()
    return f"Priority changed from {old} to {new}" if old else f"Priority: {new}"


def _assign(complaint, officer, admin, now):
    # Locked so the officer cannot be deactivated or moved at the same moment.
    officer = User.objects.select_for_update().get(pk=officer.pk)
    if officer.role != Role.OFFICER or not officer.is_active:
        raise ValidationError({"officer": ["Choose an active officer."]})
    if officer.department_id != complaint.sub_type.category.department_id:
        raise ValidationError({"officer": ["Choose an officer from the right department."]})
    if officer.is_demo != complaint.is_demo:
        raise ValidationError({"officer": ["Demo and real work cannot be mixed."]})
    previous = complaint.assignments.filter(ended_at=None).select_related("officer").first()
    if previous:
        if previous.officer_id == officer.pk:
            raise ValidationError({"officer": ["This officer already has the complaint."]})
        previous.ended_at = now
        previous.save(update_fields=["ended_at"])
    Assignment.objects.create(
        complaint=complaint, officer=officer, assigned_by=admin, started_at=now
    )
    if complaint.assigned_at is None:
        complaint.assigned_at = now
        complaint.deadline_at = now + PRIORITY_LIMITS[complaint.priority]
    if previous:
        return f"Moved from {previous.officer.name} to {officer.name}"
    return f"Assigned to {officer.name}"


def _add_photos(complaint, user, kind, files, submission_round=0):
    for key, size in files:
        ComplaintPhoto.objects.create(
            complaint=complaint,
            uploaded_by=user,
            kind=kind,
            file_key=key,
            size=size,
            submission_round=submission_round,
        )

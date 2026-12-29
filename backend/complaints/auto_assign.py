"""Gives verified complaints to officers, using one priority queue for each department.

The queue is a sorted query and not a list in memory, so it survives a restart and is the
same for every copy of the app. A complaint is in it while it is verified but not assigned.
"""

import logging
from datetime import UTC, datetime

from django.db import transaction
from django.db.models import Case, Count, OuterRef, Q, Subquery, Value, When
from django.utils import timezone

from accounts.models import Department, Role, User
from complaints import services
from complaints.models import Complaint, Priority, Status, StatusHistory

log = logging.getLogger(__name__)

# Complaints one officer may have in progress before others start to wait.
WORK_LIMIT = 3
# These never wait for a free officer. They may go above the limit.
URGENT = (Priority.CRITICAL, Priority.HIGH)
# The officer has finished their part once proof is submitted, so that does not count.
ACTIVE = (Status.ASSIGNED, Status.IN_PROGRESS)
# The actions after which a complaint may be waiting or an officer may be free.
TRIGGERS = {"verify", "change-priority", "reassign", "submit-proof"}

LATE = 2
LONG_AGO = datetime.min.replace(tzinfo=UTC)


def active_work():
    """For annotating officers with how many complaints they are working on."""
    return Count(
        "assignments",
        filter=Q(assignments__ended_at=None, assignments__complaint__status__in=ACTIVE),
    )


def proofs_waiting():
    """For annotating officers with how many of their proofs an admin has not reviewed."""
    return Count(
        "assignments",
        filter=Q(
            assignments__ended_at=None, assignments__complaint__status=Status.RESOLUTION_SUBMITTED
        ),
    )


def in_queue_order(complaints, now=None):
    """The waiting complaints among these, next one first.

    Critical, then High, then any that have waited longer than their own time limit, then
    Medium, then Low. Within each group the longest wait goes first. Without the third
    group, a Low complaint could wait forever while Medium ones keep arriving.
    """
    now = now or timezone.now()
    verified = StatusHistory.objects.filter(complaint=OuterRef("pk"), action="verify")
    late = [
        When(priority=priority, waiting_since__lt=now - limit, then=Value(LATE))
        for priority, limit in services.PRIORITY_LIMITS.items()
        if priority not in URGENT
    ]
    return (
        complaints.filter(status=Status.VERIFIED)
        .annotate(waiting_since=Subquery(verified.values("created_at")[:1]))
        .annotate(
            rank=Case(
                When(priority=Priority.CRITICAL, then=Value(0)),
                When(priority=Priority.HIGH, then=Value(1)),
                *late,
                When(priority=Priority.MEDIUM, then=Value(3)),
                default=Value(4),
            )
        )
        .order_by("rank", "waiting_since", "pk")
    )


def available_officers(department_id, is_demo):
    return User.objects.filter(
        role=Role.OFFICER, is_active=True, department=department_id, is_demo=is_demo
    )


@transaction.atomic
def fill(department_id, is_demo):
    """Assign as many waiting complaints as the rules allow. Safe to call at any time.

    The department is locked first, so two calls cannot both use an officer's last free place.
    Complaints are locked before officers, in the same order as a manual assignment.
    """
    Department.objects.select_for_update(no_key=True).get(pk=department_id)
    waiting = in_queue_order(
        Complaint.objects.filter(sub_type__category__department=department_id, is_demo=is_demo)
    ).select_related("sub_type__category")
    waiting = list(waiting.select_for_update(of=("self",)))
    if not waiting:
        return
    officers = list(available_officers(department_id, is_demo).select_for_update().order_by("pk"))
    if not officers:
        return
    # Counted after the locks, so an assignment that has just finished is included.
    counted = User.objects.filter(pk__in=[officer.pk for officer in officers])
    work = dict(counted.annotate(work=active_work()).values_list("pk", "work"))
    last_given = {
        officer.pk: officer.assignments.order_by("-started_at")
        .values_list("started_at", flat=True)
        .first()
        or LONG_AGO
        for officer in officers
    }
    for complaint in waiting:
        officer = min(officers, key=lambda one: (work[one.pk], last_given[one.pk], one.pk))
        is_full = work[officer.pk] >= WORK_LIMIT
        if is_full and complaint.priority not in URGENT:
            continue
        given = services.assign_automatically(complaint, officer, work[officer.pk], is_full)
        work[officer.pk] += 1
        last_given[officer.pk] = given


def try_fill(department_id, is_demo):
    """Fill after another change is already saved, so a failure here must not look like its own.

    Nothing is lost: the complaints are still verified, so they stay in the queue. The next
    change in the department, the dashboard button or `manage.py fill_queues` tries again.
    """
    try:
        fill(department_id, is_demo)
    except Exception:
        log.exception(
            "Automatic assignment failed for department %s (demo: %s)", department_id, is_demo
        )
        return False
    return True


def retry(complaints):
    """Try every queue that these complaints are waiting in. Return how many queues failed."""
    waiting = complaints.filter(status=Status.VERIFIED).order_by()
    queues = waiting.values_list("sub_type__category__department", "is_demo").distinct()
    return [try_fill(*queue) for queue in queues].count(False)


def place_in_queue(complaint):
    """What an admin sees on a waiting complaint, or None if it is not waiting."""
    if complaint.status != Status.VERIFIED:
        return None
    department = complaint.sub_type.category.department_id
    waiting = in_queue_order(
        Complaint.objects.filter(
            sub_type__category__department=department, is_demo=complaint.is_demo
        )
    )
    for place, (pk, since, rank) in enumerate(
        waiting.values_list("pk", "waiting_since", "rank"), 1
    ):
        if pk == complaint.pk:
            return {
                "place": place,
                "waiting_seconds": int((timezone.now() - since).total_seconds()),
                "is_late": rank == LATE,
                "has_officers": available_officers(department, complaint.is_demo).exists(),
            }
    return None

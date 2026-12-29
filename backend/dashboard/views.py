from collections import Counter

from django.db.models import Aggregate, Count, DurationField, F, OuterRef, Q, Subquery
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Role, User
from accounts.permissions import IsAdmin
from complaints import auto_assign
from complaints.models import Category, Complaint, Status
from predictions.models import Prediction, RiskLevel

OPEN = ~Q(status__in=[Status.RESOLVED, Status.REJECTED])


class Median(Aggregate):
    function = "PERCENTILE_CONT"
    template = "%(function)s(0.5) WITHIN GROUP (ORDER BY %(expressions)s)"
    output_field = DurationField()


def queue(complaints):
    """Every waiting complaint, with its place in its own department's queue."""
    now = timezone.now()
    places = Counter()
    rows = []
    waiting = auto_assign.in_queue_order(complaints, now)
    for complaint in waiting.select_related("sub_type__category__department"):
        department = complaint.sub_type.category.department
        places[department.pk, complaint.is_demo] += 1
        rows.append(
            {
                "id": complaint.pk,
                "title": complaint.title,
                "department": department.name,
                "priority": complaint.priority,
                "place": places[department.pk, complaint.is_demo],
                "waiting_seconds": int((now - complaint.waiting_since).total_seconds()),
                "is_late": complaint.rank == auto_assign.LATE,
            }
        )
    return rows


def workload(user):
    officers = User.objects.filter(role=Role.OFFICER)
    if user.is_demo:
        officers = officers.filter(is_demo=True)
    # An inactive officer who still has work is listed, so nothing is stuck out of sight.
    officers = officers.annotate(active=auto_assign.active_work())
    officers = officers.filter(Q(is_active=True) | Q(active__gt=0))
    return list(
        officers.order_by("-active", "department__name", "name").values(
            "id", "name", "active", "is_active", department_name=F("department__name")
        )
    )


class DashboardView(APIView):
    permission_classes = [IsAdmin]

    def get(self, request):
        complaints = Complaint.objects.visible_to(request.user)
        open_now = complaints.filter(OPEN)
        resolved = complaints.filter(status=Status.RESOLVED)
        median = resolved.aggregate(value=Median(F("resolved_at") - F("reported_at")))["value"]

        by_category = dict(
            open_now.values_list("sub_type__category").annotate(n=Count("pk")).order_by()
        )
        original = Prediction.objects.filter(complaint=OuterRef("pk")).order_by("pk")[:1]
        by_risk = dict(
            open_now.annotate(risk=Subquery(original.values("risk_level")))
            .values_list("risk")
            .annotate(n=Count("pk"))
            .order_by()
        )
        return Response(
            {
                "open": open_now.count(),
                "overdue": complaints.overdue().count(),
                "resolved": resolved.count(),
                "median_resolution_seconds": median and int(median.total_seconds()),
                "open_by_category": [
                    {"name": category.name, "open": by_category.get(category.pk, 0)}
                    for category in Category.objects.all()
                ],
                "open_by_risk": [
                    {"level": level, "open": by_risk.get(level, 0)}
                    for level in (*reversed(RiskLevel.values), None)
                ],
                "queue": queue(complaints),
                "workload": workload(request.user),
                "work_limit": auto_assign.WORK_LIMIT,
                "demo": complaints.filter(is_demo=True).count(),
            }
        )


class RetryQueueView(APIView):
    """Try the automatic assignment again, for complaints left waiting by a failure."""

    permission_classes = [IsAdmin]

    def post(self, request):
        complaints = Complaint.objects.visible_to(request.user)
        failed = auto_assign.retry(complaints)
        return Response({"failed": failed, "queue": queue(complaints)})

from django.db.models import Aggregate, Count, DurationField, F, OuterRef, Q, Subquery
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsAdmin
from complaints.models import Category, Complaint, Status
from predictions.models import Prediction, RiskLevel

OPEN = ~Q(status__in=[Status.RESOLVED, Status.REJECTED])


class Median(Aggregate):
    function = "PERCENTILE_CONT"
    template = "%(function)s(0.5) WITHIN GROUP (ORDER BY %(expressions)s)"
    output_field = DurationField()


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
                "demo": complaints.filter(is_demo=True).count(),
            }
        )

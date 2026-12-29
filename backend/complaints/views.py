from django.core.files.storage import default_storage
from django.db.models import F, OuterRef, Subquery
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from accounts.models import Role
from accounts.permissions import HasRole
from complaints import auto_assign, services
from complaints.models import Category, Complaint, ComplaintPhoto, Status
from complaints.serializers import (
    ACTION_INPUT,
    CategorySerializer,
    ComplaintListSerializer,
    ComplaintSerializer,
    ReportSerializer,
)
from predictions.models import Prediction


class Pages(PageNumberPagination):
    page_size = 20


class CategoryListView(generics.ListAPIView):
    queryset = Category.objects.prefetch_related("sub_types")
    serializer_class = CategorySerializer


class ComplaintListView(generics.ListAPIView):
    """Lists what the signed-in person may see. Citizens can also report here."""

    serializer_class = ComplaintListSerializer
    pagination_class = Pages
    throttle_scope = "report"

    def get_throttles(self):
        return [ScopedRateThrottle()] if self.request.method == "POST" else []

    def get_permissions(self):
        return [IsAuthenticated() if self.request.method in SAFE_METHODS else HasRole(Role.CITIZEN)]

    def get_queryset(self):
        complaints = Complaint.objects.visible_to(self.request.user)
        show = self.request.query_params.get("show", "")
        if show == "OPEN":
            complaints = complaints.exclude(status__in=[Status.RESOLVED, Status.REJECTED])
        elif show == "OVERDUE":
            complaints = complaints.overdue()
        elif show in Status.values:
            complaints = complaints.filter(status=show)
        elif show:
            raise ValidationError({"show": ["Unknown filter."]})
        complaints = complaints.select_related("sub_type__category")
        # The order alone would reveal the risk, so sorting is refused for everyone else.
        sort = self.request.query_params.get("sort", "")
        if self.request.user.role != Role.ADMIN:
            if sort:
                raise ValidationError({"sort": ["Unknown order."]})
            return complaints
        original = Prediction.objects.filter(complaint=OuterRef("pk")).order_by("pk")[:1]
        complaints = complaints.annotate(
            risk_level=Subquery(original.values("risk_level")),
            risk=Subquery(original.values("risk_probability")),
        )
        if sort == "risk":
            return complaints.order_by(F("risk").desc(nulls_last=True), "-pk")
        if sort:
            raise ValidationError({"sort": ["Unknown order."]})
        return complaints

    def post(self, request):
        serializer = ReportSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        uploads = request.FILES.getlist("photos")
        complaint = services.report(request.user, uploads, **serializer.validated_data)
        return Response(
            {"id": complaint.pk, "number": complaint.number}, status=status.HTTP_201_CREATED
        )


class ComplaintDetailView(generics.RetrieveAPIView):
    serializer_class = ComplaintSerializer

    def get_queryset(self):
        return Complaint.objects.visible_to(self.request.user).select_related(
            "sub_type__category__department", "citizen"
        )


class ActionView(ComplaintDetailView):
    """One address for each action in services.RULES. Replies with the updated complaint."""

    http_method_names = ["post", "options"]
    action = None

    def get_permissions(self):
        return [HasRole(services.RULES[self.action].role)]

    def post(self, request, pk):
        self.get_object()  # 404 before any uploaded photo is decoded.
        data = {}
        if self.action in ACTION_INPUT:
            serializer = ACTION_INPUT[self.action](data=request.data)
            serializer.is_valid(raise_exception=True)
            data = serializer.validated_data
        if self.action in ("add-note", "submit-proof"):
            data["uploads"] = request.FILES.getlist("photos")
        services.perform(request.user, pk, self.action, **data)
        if self.action in auto_assign.TRIGGERS:
            complaint = self.get_object()  # Its category may have a new department by now.
            auto_assign.try_fill(complaint.sub_type.category.department_id, complaint.is_demo)
        return self.retrieve(request, pk)


class PhotoView(APIView):
    def get(self, request, pk):
        photo = get_object_or_404(ComplaintPhoto.objects.visible_to(request.user), pk=pk)
        try:
            file = default_storage.open(photo.file_key)
        except FileNotFoundError as error:
            raise Http404 from error
        response = FileResponse(file, filename=f"photo-{photo.pk}.jpg", content_type="image/jpeg")
        # Shared caches must not keep a photo that only some people may see.
        response["Cache-Control"] = "private, no-store"
        return response

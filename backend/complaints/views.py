from django.core.files.storage import default_storage
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsCitizen
from complaints import services
from complaints.models import Category, Complaint, ComplaintPhoto
from complaints.serializers import (
    CategorySerializer,
    ComplaintListSerializer,
    ComplaintSerializer,
    ReportSerializer,
)


class Pages(PageNumberPagination):
    page_size = 20


class CategoryListView(generics.ListAPIView):
    queryset = Category.objects.prefetch_related("sub_types")
    serializer_class = CategorySerializer


class ComplaintListView(generics.ListAPIView):
    """Lists what the signed-in person may see. Citizens can also report here."""

    serializer_class = ComplaintListSerializer
    pagination_class = Pages

    def get_permissions(self):
        return [IsAuthenticated() if self.request.method in SAFE_METHODS else IsCitizen()]

    def get_queryset(self):
        return Complaint.objects.visible_to(self.request.user).select_related("sub_type__category")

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
        return (
            Complaint.objects.visible_to(self.request.user)
            .select_related("sub_type__category")
            .prefetch_related("photos", "history__actor")
        )


class PhotoView(APIView):
    def get(self, request, pk):
        photo = get_object_or_404(
            ComplaintPhoto, pk=pk, complaint__in=Complaint.objects.visible_to(request.user)
        )
        try:
            file = default_storage.open(photo.file_key)
        except FileNotFoundError as error:
            raise Http404 from error
        response = FileResponse(file, filename=f"photo-{photo.pk}.jpg", content_type="image/jpeg")
        # Shared caches must not keep a photo that only some people may see.
        response["Cache-Control"] = "private, no-store"
        return response

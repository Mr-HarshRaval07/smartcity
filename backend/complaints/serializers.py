from rest_framework import serializers

from complaints.models import Category, Complaint, ComplaintPhoto, StatusHistory, SubType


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


class PhotoSerializer(serializers.ModelSerializer):
    class Meta:
        model = ComplaintPhoto
        fields = ["id", "kind"]


class HistorySerializer(serializers.ModelSerializer):
    # Citizens see who acted by role, not by name.
    by = serializers.CharField(source="actor.get_role_display")

    class Meta:
        model = StatusHistory
        fields = ["id", "action", "new_status", "by", "created_at"]


class ComplaintListSerializer(serializers.ModelSerializer):
    category = serializers.CharField(source="sub_type.category.name")
    sub_type = serializers.CharField(source="sub_type.name")

    class Meta:
        model = Complaint
        fields = ["id", "number", "title", "category", "sub_type", "status", "reported_at"]


class ComplaintSerializer(ComplaintListSerializer):
    latitude = serializers.FloatField()
    longitude = serializers.FloatField()
    photos = PhotoSerializer(many=True)
    history = HistorySerializer(many=True)

    class Meta(ComplaintListSerializer.Meta):
        fields = [
            *ComplaintListSerializer.Meta.fields,
            "description",
            "latitude",
            "longitude",
            "address",
            "photos",
            "history",
        ]

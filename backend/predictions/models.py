from django.db import models
from django.utils import timezone

from complaints.models import Complaint
from config.append_only import AppendOnly


class RiskLevel(models.TextChoices):
    LOW = "LOW", "Low"
    MEDIUM = "MEDIUM", "Medium"
    HIGH = "HIGH", "High"


class Prediction(AppendOnly):
    """What the model said when the complaint was reported. Never changed afterwards."""

    complaint = models.ForeignKey(Complaint, on_delete=models.PROTECT, related_name="predictions")
    estimated_days = models.FloatField()
    risk_probability = models.FloatField()
    risk_level = models.CharField(max_length=6, choices=RiskLevel.choices)
    inputs = models.JSONField()
    model_version = models.CharField(max_length=20)
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ["pk"]

    def __str__(self):
        return f"{self.complaint_id}: {self.risk_level}"

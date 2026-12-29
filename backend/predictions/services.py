import logging
from datetime import timedelta

from django.db import transaction

from predictions import estimator
from predictions.models import Prediction

log = logging.getLogger(__name__)


def store_prediction(complaint):
    """Save an estimate for a new complaint. A failure here must never stop a report."""
    try:
        with transaction.atomic():
            result = estimator.estimate(complaint.sub_type.code, complaint.reported_at)
            if result:
                Prediction.objects.create(complaint=complaint, **result._asdict())
    except Exception:
        log.exception("No prediction was stored for %s.", complaint.number)


def admin_panel(complaint):
    """The prediction panel for admins, or None when no estimate is available."""
    prediction = complaint.predictions.first()  # The original, made at submission.
    if prediction is None:
        return None
    loaded = estimator.load()
    metadata = loaded[1] if loaded else {}
    current = metadata.get("version") == prediction.model_version
    window = metadata.get("window_days", 60)
    later_than_deadline = None
    if complaint.deadline_at:
        expected = complaint.reported_at + timedelta(days=prediction.estimated_days)
        later_than_deadline = expected > complaint.deadline_at
    return {
        "estimated_days": prediction.estimated_days,
        "at_limit": prediction.estimated_days >= window,
        "later_than_deadline": later_than_deadline,
        "risk_level": prediction.risk_level,
        "risk_probability": (
            prediction.risk_probability if current and metadata["show_probability"] else None
        ),
        "inputs": prediction.inputs,
        # Only shown when it describes the version that made this prediction.
        "importance": metadata["importance"] if current else None,
        "model_version": prediction.model_version,
    }

"""Every change to a complaint goes through this module."""

from django.db import transaction

from complaints import photos
from complaints.models import Complaint, ComplaintPhoto, StatusHistory


def add_photos(complaint, user, kind, files, submission_round=0):
    for key, size in files:
        ComplaintPhoto.objects.create(
            complaint=complaint,
            uploaded_by=user,
            kind=kind,
            file_key=key,
            size=size,
            submission_round=submission_round,
        )


def report(citizen, uploads, **fields):
    pictures = photos.clean_all(uploads)
    with photos.stored(pictures) as files, transaction.atomic():
        complaint = Complaint.objects.create(citizen=citizen, **fields)
        add_photos(complaint, citizen, ComplaintPhoto.Kind.REPORT, files)
        StatusHistory.objects.create(
            complaint=complaint, actor=citizen, action="REPORT", new_status=complaint.status
        )
    return complaint

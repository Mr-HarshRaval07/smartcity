from django.conf import settings
from django.db import connection, models
from django.db.models import Q
from django.utils import timezone

from accounts.models import Department, Role


class Category(models.Model):
    code = models.SlugField(max_length=30, unique=True)
    name = models.CharField(max_length=60)
    department = models.ForeignKey(Department, on_delete=models.PROTECT, related_name="categories")
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "name"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name


class SubType(models.Model):
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="sub_types")
    code = models.SlugField(max_length=40, unique=True)
    name = models.CharField(max_length=80)
    # "Complaint type: descriptor" in the NYC 311 data. Empty means no estimate can be made.
    nyc_descriptor = models.CharField(max_length=120, blank=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "name"]

    def __str__(self):
        return self.name


class Status(models.TextChoices):
    SUBMITTED = "SUBMITTED", "Submitted"
    UNDER_REVIEW = "UNDER_REVIEW", "Under review"
    VERIFIED = "VERIFIED", "Verified"
    REJECTED = "REJECTED", "Rejected"
    ASSIGNED = "ASSIGNED", "Assigned"
    IN_PROGRESS = "IN_PROGRESS", "In progress"
    RESOLUTION_SUBMITTED = "RESOLUTION_SUBMITTED", "Proof submitted"
    RESOLVED = "RESOLVED", "Resolved"


class Priority(models.TextChoices):
    CRITICAL = "CRITICAL", "Critical"
    HIGH = "HIGH", "High"
    MEDIUM = "MEDIUM", "Medium"
    LOW = "LOW", "Low"


class ComplaintQuerySet(models.QuerySet):
    def visible_to(self, user):
        """The only place that decides which complaints a person may see."""
        if user.role == Role.ADMIN:
            # The demo admin is a shared login, so real people's reports stay hidden from it.
            return self.filter(is_demo=True) if user.is_demo else self
        if user.role == Role.CITIZEN:
            return self.filter(citizen=user)
        # A subquery, not a join, so one complaint can never appear twice.
        return self.filter(
            pk__in=Assignment.objects.filter(officer=user, ended_at=None).values("complaint")
        )

    def overdue(self):
        return self.filter(deadline_at__lt=timezone.now()).exclude(status=Status.RESOLVED)


class Complaint(models.Model):
    number = models.CharField(max_length=20, unique=True, editable=False)
    title = models.CharField(max_length=120)
    description = models.TextField(max_length=2000)
    sub_type = models.ForeignKey(SubType, on_delete=models.PROTECT, related_name="complaints")
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
    address = models.CharField(max_length=200, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SUBMITTED)
    priority = models.CharField(max_length=10, choices=Priority.choices, blank=True)
    citizen = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="complaints"
    )
    reported_at = models.DateTimeField(default=timezone.now, editable=False)
    assigned_at = models.DateTimeField(null=True, editable=False)
    deadline_at = models.DateTimeField(null=True, editable=False)
    resolved_at = models.DateTimeField(null=True, editable=False)
    is_demo = models.BooleanField(default=False, editable=False)

    objects = ComplaintQuerySet.as_manager()

    class Meta:
        ordering = ["-reported_at", "-pk"]
        indexes = [models.Index(fields=["status", "-reported_at"])]
        constraints = [
            models.CheckConstraint(
                condition=Q(latitude__range=(-90, 90), longitude__range=(-180, 180)),
                name="complaint_is_on_the_map",
            ),
            models.CheckConstraint(
                condition=Q(assigned_at__isnull=True, deadline_at__isnull=True)
                | Q(assigned_at__isnull=False, deadline_at__isnull=False),
                name="deadline_exists_only_with_assignment",
            ),
            models.CheckConstraint(
                condition=Q(status__in=["SUBMITTED", "UNDER_REVIEW", "REJECTED"], priority="")
                | (~Q(status__in=["SUBMITTED", "UNDER_REVIEW", "REJECTED"]) & ~Q(priority="")),
                name="priority_is_set_once_verified",
            ),
            models.CheckConstraint(
                condition=Q(status="RESOLVED", resolved_at__isnull=False)
                | (~Q(status="RESOLVED") & Q(resolved_at__isnull=True)),
                name="resolved_time_matches_status",
            ),
        ]

    def __str__(self):
        return self.number

    def save(self, *args, **kwargs):
        if self._state.adding and not self.number:
            # Take the id first, so the number can be stored in a single insert.
            if self.pk is None:
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT nextval(pg_get_serial_sequence(%s, 'id'))", [self._meta.db_table]
                    )
                    self.pk = cursor.fetchone()[0]
            year = timezone.localtime(self.reported_at).year
            self.number = f"SC-{year}-{self.pk:06d}"
        super().save(*args, **kwargs)

    @property
    def elapsed(self):
        """Time since the report. A rejected complaint has no meaningful duration."""
        if self.status == Status.REJECTED:
            return None
        return (self.resolved_at or timezone.now()) - self.reported_at

    @property
    def remaining(self):
        """Time until the deadline, negative when overdue. None if there is no running deadline."""
        if self.deadline_at is None or self.status == Status.RESOLVED:
            return None
        return self.deadline_at - timezone.now()

    @property
    def is_overdue(self):
        return self.remaining is not None and self.remaining.total_seconds() < 0


class Assignment(models.Model):
    complaint = models.ForeignKey(Complaint, on_delete=models.PROTECT, related_name="assignments")
    officer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="assignments"
    )
    # Empty when the app assigned it. See auto_assign.py.
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+", null=True
    )
    started_at = models.DateTimeField()
    # Set when the complaint moves to another officer.
    ended_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ["pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["complaint"],
                condition=Q(ended_at=None),
                name="one_open_assignment_per_complaint",
            ),
        ]

    def __str__(self):
        return f"{self.complaint_id}: {self.officer_id}"


class PhotoQuerySet(models.QuerySet):
    def visible_to(self, user):
        photos = self.filter(complaint__in=Complaint.objects.visible_to(user))
        if user.role != Role.CITIZEN:
            return photos
        # Citizens see their own photos and the approved proof, which is always the last round.
        later_round = ComplaintPhoto.objects.filter(
            complaint=models.OuterRef("complaint"),
            submission_round__gt=models.OuterRef("submission_round"),
        )
        return photos.filter(
            Q(kind=ComplaintPhoto.Kind.REPORT)
            | (
                Q(kind=ComplaintPhoto.Kind.PROOF, complaint__status=Status.RESOLVED)
                & ~models.Exists(later_round)
            )
        )


class ComplaintPhoto(models.Model):
    class Kind(models.TextChoices):
        REPORT = "REPORT", "Report"
        PROGRESS = "PROGRESS", "Progress"
        PROOF = "PROOF", "Proof"

    complaint = models.ForeignKey(Complaint, on_delete=models.PROTECT, related_name="photos")
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    kind = models.CharField(max_length=10, choices=Kind.choices)
    # A random name in private storage. Never sent to the browser.
    file_key = models.CharField(max_length=100, unique=True)
    size = models.PositiveIntegerField()
    # Which proof submission this belongs to. Zero for other photos.
    submission_round = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    objects = PhotoQuerySet.as_manager()

    class Meta:
        ordering = ["pk"]

    def __str__(self):
        return self.file_key


class HistoryIsPermanent(Exception):
    pass


class AppendOnlyQuerySet(models.QuerySet):
    def _refuse(self, *args, **kwargs):
        raise HistoryIsPermanent("History can only be added to.")

    update = delete = bulk_update = _raw_delete = _refuse

    def bulk_create(self, objs, *args, update_conflicts=False, **kwargs):
        if update_conflicts:
            self._refuse()
        return super().bulk_create(objs, *args, **kwargs)


class AppendOnly(models.Model):
    """Rows can be added, but the app cannot change or remove them."""

    objects = AppendOnlyQuerySet.as_manager()

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise HistoryIsPermanent("History can only be added to.")
        kwargs["force_insert"] = True
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise HistoryIsPermanent("History can only be added to.")


class StatusHistory(AppendOnly):
    """One row for each thing that happened to a complaint. Rows are never changed or removed."""

    complaint = models.ForeignKey(Complaint, on_delete=models.PROTECT, related_name="history")
    # Empty when the app did it, not a person.
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+", null=True
    )
    action = models.CharField(max_length=30)
    old_status = models.CharField(max_length=20, choices=Status.choices, blank=True)
    new_status = models.CharField(max_length=20, choices=Status.choices)
    note = models.TextField(max_length=1000, blank=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ["pk"]
        verbose_name_plural = "status history"

    def __str__(self):
        return f"{self.complaint_id}: {self.action}"

"""Create the demo accounts and complaints, replacing any earlier demo complaints.

    python manage.py seed_demo

Real complaints and accounts are never touched.
"""

import io
from datetime import timedelta

from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone

from accounts.models import Role, User
from complaints import auto_assign, services
from complaints.models import (
    Assignment,
    Category,
    Complaint,
    ComplaintPhoto,
    StatusHistory,
    SubType,
)
from complaints.photos import demo_picture
from config import env
from predictions.models import Prediction

# (sub-type, title, latitude, longitude, days since the report, priority, last step)
COMPLAINTS = [
    ("pothole", "Pothole near the bus stop", 23.0302, 72.5800, 1, "", "report"),
    ("light-out", "Streetlight out on the corner", 23.0451, 72.5312, 2, "", "report"),
    ("leak", "Water leaking across the footpath", 23.0120, 72.5605, 1, "", "review"),
    ("missed-collection", "Bins not emptied this week", 23.0523, 72.6011, 3, "", "review"),
    ("cave-in", "Road surface sinking", 23.0389, 72.5489, 1, "", "review"),
    ("drain-blocked", "Blocked drain by the market", 23.0217, 72.5903, 4, "HIGH", "verify"),
    ("branch-cracked", "Cracked branch over the path", 23.0334, 72.5561, 12, "MEDIUM", "assign"),
    ("lights-out", "Whole lane is dark at night", 23.0605, 72.5820, 5, "HIGH", "assign"),
    ("signal-controller", "Traffic signal stuck on red", 23.0268, 72.5722, 2, "CRITICAL", "work"),
    ("main-break", "Water rising through the road", 23.0098, 72.5411, 4, "HIGH", "work"),
    ("dumped-waste", "Rubble dumped beside the park", 23.0477, 72.5650, 8, "LOW", "work"),
    ("tree-leaning", "Tree leaning towards a house", 23.0561, 72.5277, 20, "HIGH", "work"),
    ("cracked-road", "Broken road outside the clinic", 23.0189, 72.6050, 9, "MEDIUM", "proof"),
    ("manhole-overflow", "Manhole overflowing", 23.0412, 72.5944, 3, "CRITICAL", "proof"),
    ("damaged-property", "Broken bench in the garden", 23.0359, 72.5688, 15, "LOW", "approve"),
    ("pothole", "Deep pothole after the rain", 23.0287, 72.5530, 14, "HIGH", "approve"),
    ("light-out", "Lamp flickers all night", 23.0500, 72.5740, 25, "MEDIUM", "approve"),
    ("dirty-street", "Garbage outside the school", 23.0155, 72.5850, 11, "HIGH", "approve"),
    ("leak", "Leaking pipe joint", 23.0633, 72.5599, 18, "MEDIUM", "approve"),
    ("other", "Noise from a private event", 23.0240, 72.5377, 6, "", "reject"),
    # Active work for one officer at three different stages.
    ("cracked-road", "Cracks across the bridge road", 23.0265, 72.5745, 2, "MEDIUM", "assign"),
    ("pothole", "Pothole at the school crossing", 23.0374, 72.5617, 1, "HIGH", "work"),
    ("failed-repair", "Repaired patch has sunk again", 23.0442, 72.5856, 6, "LOW", "return"),
    # That officer now has the most work allowed, so these two wait in the queue.
    ("cracked-road", "Uneven lane behind the library", 23.0341, 72.5789, 3, "MEDIUM", "verify"),
    ("pothole", "Small pothole in a side lane", 23.0498, 72.5533, 14, "LOW", "verify"),
    # Goes to the second Electrical officer, who has less work.
    ("lamppost-damaged", "Lamppost bent after a crash", 23.0571, 72.5702, 2, "MEDIUM", "verify"),
]


class Command(BaseCommand):
    help = "Create demo accounts and complaints. Needs DEMO_PASSWORD."

    def handle(self, *args, **options):
        password = env.optional("DEMO_PASSWORD", "")
        if not password:
            raise CommandError("Set DEMO_PASSWORD first. All demo accounts will use it.")
        with transaction.atomic():
            old_files = self.remove_old()
            citizen = self.account("demo.citizen@example.com", "Demo Citizen", password)
            admin = self.account("demo.admin@example.com", "Demo Admin", password, Role.ADMIN)
            officers = {
                category.department_id: self.account(
                    f"demo.officer.{category.department_id}@example.com",
                    f"Demo Officer, {category.department.name}",
                    password,
                    Role.OFFICER,
                    category.department,
                )
                for category in Category.objects.select_related("department")
            }
            electrical = Category.objects.get(code="streetlight").department
            self.account(
                f"demo.officer.{electrical.pk}b@example.com",
                f"Second Demo Officer, {electrical.name}",
                password,
                Role.OFFICER,
                electrical,
            )
            for row in COMPLAINTS:
                self.complaint(citizen, admin, officers, *row)
            for department in officers:
                auto_assign.fill(department, is_demo=True)
        for key in old_files:
            default_storage.delete(key)
        self.stdout.write(f"Created {len(COMPLAINTS)} demo complaints. Accounts:")
        for user in User.objects.filter(is_demo=True).order_by("role", "email"):
            self.stdout.write(f"  {user.email}  {user.get_role_display()}")

    def account(self, email, name, password, role=Role.CITIZEN, department=None):
        user = User.objects.filter(email=email).first() or User(email=email)
        if user.pk and not user.is_demo:
            raise CommandError(f"{email} is a real account. Nothing was changed.")
        user.name, user.role, user.department = name, role, department
        user.is_demo = user.is_active = True
        user.set_password(password)
        user.save()
        return user

    def remove_old(self):
        # A plain QuerySet skips the append-only guard. Only demo rows are ever selected.
        photos = ComplaintPhoto.objects.filter(complaint__is_demo=True)
        files = list(photos.values_list("file_key", flat=True))
        for model in (Prediction, StatusHistory, Assignment, ComplaintPhoto):
            QuerySet(model).filter(complaint__is_demo=True).delete()
        Complaint.objects.filter(is_demo=True).delete()
        return files

    def complaint(self, citizen, admin, officers, code, title, lat, lng, days, priority, last):
        sub_type = SubType.objects.select_related("category").get(code=code)
        officer = officers[sub_type.category.department_id]
        now = timezone.now()
        start = now - timedelta(days=days)
        complaint = services.report(
            citizen,
            [self.photo()],
            title=title,
            description="This is an invented complaint for the demonstration.",
            sub_type=sub_type,
            latitude=str(lat),
            longitude=str(lng),
            reported_at=start,
        )
        steps = [("review", admin, "start-review", {})]
        if last == "reject":
            reason = {"note": "This is not a civic maintenance problem."}
            steps.append(("reject", admin, "reject", reason))
        else:
            proof = {"note": "The repair is finished.", "uploads": [self.photo()]}
            steps += [
                ("verify", admin, "verify", {"priority": priority}),
                ("assign", admin, "assign", {"officer": officer}),
                ("work", officer, "start-work", {}),
                ("proof", officer, "submit-proof", proof),
                ("approve", admin, "approve", {}),
            ]
            if last == "return":
                remarks = "The edges are still loose. Please seal them and add a new photo."
                steps[-1] = ("return", admin, "return-proof", {"note": remarks})
        names = [name for name, *_ in steps]
        steps = steps[: names.index(last) + 1] if last in names else []
        for number, (_, user, action, data) in enumerate(steps, 1):
            # Spread the steps over the first half of the complaint's life.
            at = start + (now - start) * number / (2 * len(names))
            services.perform(user, complaint.pk, action, at=at, **data)

    def photo(self):
        picture = io.BytesIO(demo_picture())
        picture.size = picture.getbuffer().nbytes
        return picture

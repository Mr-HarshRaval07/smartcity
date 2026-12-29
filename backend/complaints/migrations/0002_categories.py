from django.db import migrations

# (code, name, department, [(code, name, NYC "type: descriptor")])
CATEGORIES = [
    ("road", "Pothole / road", "Roads", [
        ("pothole", "Pothole", "Street Condition: Pothole"),
        ("cave-in", "Cave-in", "Street Condition: Cave-in"),
        ("failed-repair", "Failed repair", "Street Condition: Failed Street Repair"),
        ("cracked-road", "Rough or cracked road", "Street Condition: Rough, Pitted or Cracked Roads"),
    ]),
    ("garbage", "Garbage", "Sanitation", [
        ("dirty-street", "Garbage on the street", "Dirty Condition: Trash"),
        ("missed-collection", "Missed collection", "Missed Collection: Trash"),
        ("dumped-waste", "Dumped waste to remove", "Illegal Dumping: Removal Request"),
        ("repeat-dumping", "Repeated dumping", "Illegal Dumping: Chronic Dumping"),
    ]),
    ("streetlight", "Streetlight", "Electrical", [
        ("light-out", "One light out", "Street Light Condition: Street Light Out"),
        ("lights-out", "Several lights out", "Street Light Condition: Multiple Street Lights Out"),
        ("lamppost-damaged", "Damaged lamppost", "Street Light Condition: Lamppost Damaged"),
    ]),
    ("water-leakage", "Water leakage", "Water", [
        ("leak", "Leak", "Water System: Leak (Use Comments) (WA2)"),
        ("main-break", "Possible main pipe break", "Water System: Possible Water Main Break (Use Comments) (WA1)"),
        ("hydrant-running", "Hydrant running", "Water System: Hydrant Running (WC3)"),
        ("hydrant-running-full", "Hydrant running at full force", "Water System: Hydrant Running Full (WA4)"),
        ("hydrant-leaking", "Hydrant leaking", "Water System: Hydrant Leaking (WC1)"),
    ]),
    ("drainage", "Drainage", "Drainage", [
        ("sewer-backup", "Sewer backup", "Sewer: Sewer Backup (Use Comments) (SA)"),
        ("drain-blocked", "Blocked or flooding drain", "Sewer: Catch Basin Clogged/Flooding (Use Comments) (SC)"),
        ("street-flooding", "Street flooding", "Sewer: Street Flooding (SJ)"),
        ("manhole-overflow", "Manhole overflow", "Sewer: Manhole Overflow (Use Comments) (SA1)"),
    ]),
    ("traffic-signal", "Traffic signal", "Traffic", [
        ("signal-controller", "Signal not working", "Traffic Signal Condition: Controller"),
        ("signal-lamp", "Vehicle signal lamp", "Traffic Signal Condition: Veh Signal Lamp"),
        ("pedestrian-signal", "Pedestrian signal", "Traffic Signal Condition: Pedestrian Signal"),
    ]),
    ("tree", "Tree", "Parks", [
        ("branch-cracked", "Cracked branch that may fall", "Damaged Tree: Branch Cracked and Will Fall"),
        ("branch-fallen", "Fallen branch", "Damaged Tree: Branch or Limb Has Fallen Down"),
        ("tree-fallen", "Fallen tree", "Damaged Tree: Entire Tree Has Fallen Down"),
        ("tree-poor-condition", "Tree in poor condition", "Damaged Tree: Tree Alive - in Poor Condition"),
        ("tree-leaning", "Leaning or uprooted tree", "Damaged Tree: Tree Leaning/Uprooted"),
        ("trunk-split", "Split trunk", "Damaged Tree: Tree Trunk Split"),
    ]),
    ("public-property", "Public property", "Public Works", [
        ("damaged-property", "Damaged public property", ""),
    ]),
    ("other", "Other", "Public Works", [
        ("other", "Something else", ""),
    ]),
]


def add(apps, schema_editor):
    Department = apps.get_model("accounts", "Department")
    Category = apps.get_model("complaints", "Category")
    SubType = apps.get_model("complaints", "SubType")
    for position, (code, name, department_name, sub_types) in enumerate(CATEGORIES):
        department = Department.objects.filter(name__iexact=department_name).first()
        if department is None:
            department = Department.objects.create(name=department_name)
        category = Category.objects.create(
            code=code, name=name, department=department, position=position
        )
        for sub_position, (sub_code, sub_name, descriptor) in enumerate(sub_types):
            SubType.objects.create(
                category=category, code=sub_code, name=sub_name,
                nyc_descriptor=descriptor, position=sub_position,
            )


class Migration(migrations.Migration):
    dependencies = [
        ("complaints", "0001_initial"),
        ("accounts", "0004_login_attempts"),
    ]

    # Going back leaves the departments, because an admin may already be using them.
    operations = [migrations.RunPython(add, migrations.RunPython.noop)]

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models


class ApprovedManager(models.Manager):
    # Citizen-facing reads use this: APPROVED rows only (BR-07)
    def get_queryset(self):
        return super().get_queryset().filter(status="APPROVED")


def review_constraints(prefix):
    # Shared SDD v2.1 rules for every content table that has a review workflow
    Q, F = models.Q, models.F
    return [
        models.CheckConstraint(
            condition=Q(reviewed_by__isnull=True) | ~Q(reviewed_by=F("submitted_by")),
            name=f"ck_{prefix}_reviewer_not_author"),
        models.CheckConstraint(
            condition=Q(status__in=["PENDING", "APPROVED", "REJECTED"]),
            name=f"ck_{prefix}_status_valid"),
        models.CheckConstraint(
            condition=Q(status="PENDING") | Q(reviewed_at__isnull=False),
            name=f"ck_{prefix}_reviewed_at_set"),
        models.CheckConstraint(
            condition=~Q(status="REJECTED") | ~Q(review_notes=""),
            name=f"ck_{prefix}_rejected_needs_notes"),
    ]


class Symptom(models.Model):
    name = models.CharField(max_length=100, unique=True)
    body_part = models.CharField(max_length=50)
    is_red_flag = models.BooleanField(default=False)
    red_flag_message = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["body_part", "name"]

    def __str__(self):
        return self.name


class Illness(models.Model):
    class Severity(models.TextChoices):
        MILD = "MILD", "Mild"
        MODERATE = "MODERATE", "Moderate"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"

    name = models.CharField(max_length=150, unique=True)
    description = models.TextField()
    severity_level = models.CharField(max_length=10, choices=Severity.choices, default=Severity.MILD)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="submitted_illnesses")
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="reviewed_illnesses")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    symptoms = models.ManyToManyField(Symptom, through="IllnessSymptom", related_name="illnesses")

    objects = models.Manager()
    public = ApprovedManager()

    class Meta:
        ordering = ["name"]
        constraints = review_constraints("illness") + [
            models.CheckConstraint(
                condition=models.Q(severity_level__in=["MILD", "MODERATE"]),
                name="ck_illness_severity_valid"),
        ]

    def __str__(self):
        return self.name


class IllnessSymptom(models.Model):
    illness = models.ForeignKey(Illness, on_delete=models.CASCADE, related_name="illness_links")
    symptom = models.ForeignKey(Symptom, on_delete=models.PROTECT, related_name="symptom_links")
    match_weight = models.PositiveSmallIntegerField(
        choices=[(1, "1 - rare"), (2, "2 - occasional"), (3, "3 - common")],
        default=2,
        validators=[MinValueValidator(1), MaxValueValidator(3)],
    )

    class Meta:
        constraints = [models.UniqueConstraint(fields=["illness", "symptom"], name="uq_illness_symptom")]


class SearchLog(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="search_logs")
    search_type = models.CharField(max_length=10, default="SYMPTOM")
    query_text = models.CharField(max_length=255)
    red_flag_triggered = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(search_type__in=["SYMPTOM", "MEDICINE", "FACILITY"]),
                name="ck_searchlog_type_valid"),
        ]


class DietaryGuideline(models.Model):
    class AdviceType(models.TextChoices):
        DO = "DO", "Do"
        DONT = "DONT", "Don't"

    illness = models.ForeignKey(Illness, on_delete=models.CASCADE, related_name="dietary_guidelines")
    advice_type = models.CharField(max_length=5, choices=AdviceType.choices)
    food_item = models.CharField(max_length=150)
    reason = models.TextField()
    status = models.CharField(max_length=10, choices=Illness.Status.choices, default=Illness.Status.PENDING)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="submitted_guidelines")
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="reviewed_guidelines")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = models.Manager()
    public = ApprovedManager()

    class Meta:
        ordering = ["advice_type", "food_item"]
        constraints = review_constraints("guideline") + [
            models.CheckConstraint(
                condition=models.Q(advice_type__in=["DO", "DONT"]),
                name="ck_guideline_advice_type_valid"),
        ]

    def __str__(self):
        return f"{self.advice_type}: {self.food_item}"


class PublicMedicineManager(models.Manager):
    # Citizen-facing reads: APPROVED and OTC only (BR-07, BR-08)
    def get_queryset(self):
        return super().get_queryset().filter(status="APPROVED", is_otc=True)


class Medicine(models.Model):
    generic_name = models.CharField(max_length=150)
    brand_name = models.CharField(max_length=150, blank=True)
    dosage_form = models.CharField(max_length=50)
    active_ingredient = models.CharField(max_length=200)
    dosage_instructions = models.TextField()
    contraindications = models.TextField()
    fda_registration_no = models.CharField(max_length=50, unique=True)
    is_otc = models.BooleanField(default=False)
    status = models.CharField(max_length=10, choices=Illness.Status.choices, default=Illness.Status.PENDING)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="submitted_medicines")
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="reviewed_medicines")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = models.Manager()
    public = PublicMedicineManager()

    class Meta:
        ordering = ["generic_name"]
        constraints = review_constraints("medicine") + [
            models.CheckConstraint(condition=models.Q(is_otc=True), name="ck_medicine_is_otc"),
        ]

    def clean(self):
        super().clean()
        if not self.is_otc:  # layer 2 of the Rx block
            raise ValidationError({"is_otc": "Only OTC medicines can be stored."})

    def __str__(self):
        return self.generic_name


class IllnessMedicine(models.Model):
    illness = models.ForeignKey(Illness, on_delete=models.CASCADE, related_name="illness_medicines")
    medicine = models.ForeignKey(Medicine, on_delete=models.CASCADE, related_name="medicine_links")
    notes = models.CharField(max_length=255, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["illness", "medicine"], name="uq_illness_medicine")]


class Facility(models.Model):
    class FacilityType(models.TextChoices):
        HOSPITAL = "HOSPITAL", "Hospital"
        CLINIC = "CLINIC", "Clinic"
        HEALTH_CENTER = "HEALTH_CENTER", "Health center"

    name = models.CharField(max_length=200)
    facility_type = models.CharField(max_length=20, choices=FacilityType.choices)
    address = models.CharField(max_length=255)
    barangay = models.CharField(max_length=100)
    city = models.CharField(max_length=100)
    contact_number = models.CharField(max_length=25)
    has_er = models.BooleanField(default=False)
    is_24_7 = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["-has_er", "name"]
        indexes = [models.Index(fields=["city", "barangay"], name="idx_facility_city_barangay")]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(facility_type__in=["HOSPITAL", "CLINIC", "HEALTH_CENTER"]),
                name="ck_facility_type_valid"),
            models.CheckConstraint(
                condition=~models.Q(contact_number=""),
                name="ck_facility_contact_required"),
        ]

    def __str__(self):
        return self.name


class EmergencyContact(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="emergency_contacts")
    contact_name = models.CharField(max_length=150)
    relationship = models.CharField(max_length=50)
    phone_number = models.CharField(
        max_length=20,
        validators=[RegexValidator(r"^[0-9+()\- ]{7,20}$", "Enter a valid phone number (digits, spaces, + - ( )).")])
    is_primary = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_primary", "created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user"], condition=models.Q(is_primary=True),
                name="uq_one_primary_contact_per_user"),
        ]

    def clean(self):
        super().clean()
        if self._state.adding and self.user_id:
            if EmergencyContact.objects.filter(user_id=self.user_id).count() >= 3:
                raise ValidationError("You can save up to 3 emergency contacts.")

    def __str__(self):
        return f"{self.contact_name} ({self.relationship})"


class Bookmark(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="bookmarks")
    facility = models.ForeignKey(Facility, null=True, blank=True, on_delete=models.CASCADE, related_name="bookmarks")
    medicine = models.ForeignKey(Medicine, null=True, blank=True, on_delete=models.CASCADE, related_name="bookmarks")
    illness = models.ForeignKey(Illness, null=True, blank=True, on_delete=models.CASCADE, related_name="bookmarks")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(facility__isnull=False, medicine__isnull=True, illness__isnull=True)
                    | models.Q(facility__isnull=True, medicine__isnull=False, illness__isnull=True)
                    | models.Q(facility__isnull=True, medicine__isnull=True, illness__isnull=False)),
                name="ck_bookmark_exactly_one_item"),
            models.UniqueConstraint(fields=["user", "facility"], name="uq_bookmark_user_facility"),
            models.UniqueConstraint(fields=["user", "medicine"], name="uq_bookmark_user_medicine"),
            models.UniqueConstraint(fields=["user", "illness"], name="uq_bookmark_user_illness"),
        ]

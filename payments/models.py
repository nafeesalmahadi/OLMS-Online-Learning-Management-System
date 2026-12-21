from decimal import Decimal, ROUND_HALF_UP

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.crypto import get_random_string

from courses.models import Course

User = settings.AUTH_USER_MODEL


class Enrollment(models.Model):
    STATUS_CHOICES = (
        ("pending", "Pending"),
        ("paid", "Paid"),
        ("cancelled", "Cancelled"),
    )
    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name="enrollments")
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="enrollments")
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="pending")
    created_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ("student", "course")
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.student.username} - {self.course.title} ({self.status})"

    @property
    def is_paid(self):
        return self.status == "paid"

    def progress(self):
        """Returns (completed_lessons, total_lessons, percent)."""
        total = self.course.materials.count()
        if not total:
            return 0, 0, 0
        done = self.student.lesson_progress.filter(material__course=self.course).count()
        return done, total, round(done * 100 / total)

    def activate(self):
        self.status = "paid"
        self.paid_at = self.paid_at or timezone.now()
        self.save(update_fields=["status", "paid_at"])


class Coupon(models.Model):
    code = models.CharField(max_length=30, unique=True)
    percent_off = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(100)]
    )
    course = models.ForeignKey(
        Course, on_delete=models.CASCADE, null=True, blank=True, related_name="coupons",
        help_text="Leave empty to make the coupon valid for every course.",
    )
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    max_uses = models.PositiveIntegerField(default=0, help_text="0 = unlimited")
    used_count = models.PositiveIntegerField(default=0)
    valid_until = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        self.code = self.code.strip().upper()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.code} (-{self.percent_off}%)"

    def check_valid_for(self, course):
        """Returns an error message, or None when the coupon can be used."""
        if not self.is_active:
            return "This coupon is no longer active."
        if self.valid_until and self.valid_until < timezone.now():
            return "This coupon has expired."
        if self.max_uses and self.used_count >= self.max_uses:
            return "This coupon has reached its usage limit."
        if self.course_id and self.course_id != course.pk:
            return "This coupon is not valid for this course."
        return None

    def apply_to(self, price):
        discount = (Decimal(price) * self.percent_off / 100).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        return max(Decimal("0.00"), Decimal(price) - discount)


class Payment(models.Model):
    METHOD_CHOICES = (
        ("bkash", "bKash"),
        ("free", "Free / 100% coupon"),
    )
    STATUS_CHOICES = (
        ("awaiting", "Awaiting payment"),
        ("submitted", "Submitted - under review"),
        ("verified", "Verified"),
        ("rejected", "Rejected"),
    )
    enrollment = models.OneToOneField(Enrollment, on_delete=models.CASCADE, related_name="payment")
    amount = models.DecimalField(max_digits=8, decimal_places=2)
    original_amount = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    coupon = models.ForeignKey(Coupon, on_delete=models.SET_NULL, null=True, blank=True)
    method = models.CharField(max_length=20, choices=METHOD_CHOICES, default="bkash")
    sender_number = models.CharField(max_length=15, blank=True, default="")
    transaction_id = models.CharField(max_length=100, blank=True, null=True)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default="awaiting")
    is_successful = models.BooleanField(default=False)
    reviewed_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="reviewed_payments"
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            # One bKash TrxID can never unlock two enrollments.
            models.UniqueConstraint(
                fields=["transaction_id"],
                condition=models.Q(transaction_id__isnull=False) & ~models.Q(transaction_id=""),
                name="unique_transaction_id",
            )
        ]

    def __str__(self):
        return f"Payment for {self.enrollment} - {self.amount} BDT"

    def mark_verified(self, reviewer=None, note=""):
        self.status = "verified"
        self.is_successful = True
        self.reviewed_by = reviewer
        self.reviewed_at = timezone.now()
        self.review_note = note
        self.save()
        self.enrollment.activate()
        if self.coupon_id:
            Coupon.objects.filter(pk=self.coupon_id).update(used_count=models.F("used_count") + 1)
        Invoice.objects.get_or_create(payment=self)

    def mark_rejected(self, reviewer=None, note=""):
        self.status = "rejected"
        self.is_successful = False
        self.reviewed_by = reviewer
        self.reviewed_at = timezone.now()
        self.review_note = note
        self.save()


def _invoice_number():
    return f"INV-{timezone.now():%Y%m%d}-{get_random_string(6, 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789')}"


class Invoice(models.Model):
    payment = models.OneToOneField(Payment, on_delete=models.CASCADE, related_name="invoice")
    invoice_number = models.CharField(max_length=50, unique=True, default=_invoice_number)
    generated_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.invoice_number

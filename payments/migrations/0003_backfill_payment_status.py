"""Existing databases: payments marked successful before the review workflow existed
become 'verified', and paid enrollments get a paid_at date."""
from django.db import migrations
from django.db.models import F


def forwards(apps, schema_editor):
    Payment = apps.get_model("payments", "Payment")
    Enrollment = apps.get_model("payments", "Enrollment")
    Payment.objects.filter(is_successful=True).update(status="verified")
    Payment.objects.filter(is_successful=False).exclude(transaction_id__isnull=True).exclude(
        transaction_id="").update(status="submitted")
    Payment.objects.filter(original_amount__isnull=True).update(original_amount=F("amount"))
    Enrollment.objects.filter(status="paid", paid_at__isnull=True).update(paid_at=F("created_at"))


class Migration(migrations.Migration):
    dependencies = [("payments", "0002_alter_enrollment_options_alter_payment_options_and_more")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]

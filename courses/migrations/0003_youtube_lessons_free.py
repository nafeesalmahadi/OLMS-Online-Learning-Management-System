"""Existing YouTube video lessons become free (open to everyone)."""
from django.db import migrations

from core.validators import is_youtube


def forwards(apps, schema_editor):
    Material = apps.get_model("courses", "Material")
    ids = [m.pk for m in Material.objects.filter(material_type="video").only("pk", "video_url") if is_youtube(m.video_url)]
    Material.objects.filter(pk__in=ids).update(is_preview=True)


class Migration(migrations.Migration):
    dependencies = [("courses", "0002_alter_category_options_alter_course_options_and_more")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]

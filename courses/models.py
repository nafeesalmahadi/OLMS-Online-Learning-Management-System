import secrets

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Avg, Count
from django.urls import reverse
from django.utils import timezone

from core.validators import validate_image_file, validate_pdf_file, video_embed_url, video_info, is_youtube

User = settings.AUTH_USER_MODEL


class Category(models.Model):
    ICON_CHOICES = (
        ("code", "Code"),
        ("brain", "AI / Data"),
        ("chip", "Systems"),
        ("globe", "Language"),
        ("palette", "Design"),
        ("chart", "Business"),
        ("atom", "Science"),
        ("book", "General"),
    )
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True, null=True)
    icon = models.CharField(max_length=20, choices=ICON_CHOICES, default="book")

    class Meta:
        verbose_name_plural = "categories"
        ordering = ["name"]

    def __str__(self):
        return self.name


class CourseQuerySet(models.QuerySet):
    def published(self):
        return self.filter(is_active=True)

    def with_stats(self):
        return self.annotate(
            avg_rating=Avg("reviews__rating"),
            review_count=Count("reviews", distinct=True),
            student_count=Count(
                "enrollments", filter=models.Q(enrollments__status="paid"), distinct=True
            ),
            lesson_count=Count("materials", distinct=True),
        )


class Course(models.Model):
    LEVEL_CHOICES = (
        ("beginner", "Beginner"),
        ("intermediate", "Intermediate"),
        ("advanced", "Advanced"),
        ("all", "All levels"),
    )
    teacher = models.ForeignKey(User, on_delete=models.CASCADE, related_name="courses")
    title = models.CharField(max_length=200)
    subtitle = models.CharField(max_length=255, blank=True, default="")
    description = models.TextField()
    category = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True, blank=True)
    thumbnail = models.ImageField(
        upload_to="courses/thumbnails/", blank=True, null=True, validators=[validate_image_file]
    )
    level = models.CharField(max_length=20, choices=LEVEL_CHOICES, default="beginner")
    language = models.CharField(max_length=40, default="English")
    duration_hours = models.PositiveIntegerField(default=0, help_text="Approximate total hours")
    what_you_learn = models.TextField(blank=True, default="", help_text="One outcome per line")
    requirements = models.TextField(blank=True, default="", help_text="One requirement per line")
    price = models.DecimalField(
        max_digits=8, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )
    is_featured = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_active = models.BooleanField(default=True, help_text="Visible in the public catalog")

    objects = CourseQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("courses:course_detail", args=[self.pk])

    @property
    def is_free(self):
        return self.price == 0

    @property
    def outcomes(self):
        return [line.strip("-• ").strip() for line in self.what_you_learn.splitlines() if line.strip()]

    @property
    def requirement_list(self):
        return [line.strip("-• ").strip() for line in self.requirements.splitlines() if line.strip()]

    @property
    def cover_hue(self):
        """Stable colour for generated covers when no thumbnail is uploaded."""
        palette = (238, 262, 199, 284, 214, 318, 172, 250)
        return palette[(self.pk or 0) % len(palette)]

    @property
    def video_cover(self):
        """When no thumbnail is uploaded, use the first YouTube lesson's preview image."""
        if not hasattr(self, "_video_cover"):
            self._video_cover = None
            for url in self.materials.filter(material_type="video").exclude(video_url="").values_list("video_url", flat=True)[:5]:
                info = video_info(url)
                if info and info["thumbnail"]:
                    self._video_cover = info["thumbnail"]
                    break
        return self._video_cover

    def rating_summary(self):
        data = self.reviews.aggregate(avg=Avg("rating"), count=Count("id"))
        return {"avg": round(data["avg"] or 0, 1), "count": data["count"]}

    def is_enrolled(self, user):
        if not user.is_authenticated:
            return False
        return self.enrollments.filter(student=user, status="paid").exists()


class Material(models.Model):
    """A lesson inside a course (PDF, video or written article)."""
    MATERIAL_TYPE_CHOICES = (
        ("pdf", "PDF"),
        ("video", "Video"),
        ("article", "Article"),
    )
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="materials")
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    material_type = models.CharField(max_length=10, choices=MATERIAL_TYPE_CHOICES)
    pdf_file = models.FileField(
        upload_to="materials/pdfs/", blank=True, null=True, validators=[validate_pdf_file]
    )
    video_url = models.URLField(blank=True, null=True)
    content = models.TextField(blank=True, default="", help_text="Article text / lesson notes")
    order = models.PositiveIntegerField(default=0)
    duration_minutes = models.PositiveIntegerField(default=0)
    is_preview = models.BooleanField(default=False, help_text="Free preview for everyone")
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["order", "uploaded_at"]

    def __str__(self):
        return f"{self.title} ({self.get_material_type_display()})"

    def get_absolute_url(self):
        return reverse("courses:lesson", args=[self.course_id, self.pk])

    @property
    def embed_url(self):
        return video_embed_url(self.video_url)

    @property
    def is_youtube(self):
        return self.material_type == "video" and is_youtube(self.video_url)

    @property
    def is_free(self):
        """Free lessons can be opened by anyone, without enrolling or paying."""
        return self.is_preview or self.is_youtube

    def save(self, *args, **kwargs):
        # YouTube videos are already public, so they never sit behind a price.
        if self.is_youtube:
            self.is_preview = True
        super().save(*args, **kwargs)

    @property
    def video(self):
        """Site name, domain and thumbnail for the video link card."""
        return video_info(self.video_url) if self.material_type == "video" else None


class LessonProgress(models.Model):
    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name="lesson_progress")
    material = models.ForeignKey(Material, on_delete=models.CASCADE, related_name="progress")
    completed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["student", "material"], name="unique_lesson_progress")
        ]


class Review(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="reviews")
    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name="reviews")
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    comment = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        constraints = [
            models.UniqueConstraint(fields=["course", "student"], name="one_review_per_student"),
            models.CheckConstraint(
                condition=models.Q(rating__gte=1, rating__lte=5), name="rating_between_1_and_5"
            ),
        ]

    def __str__(self):
        return f"{self.rating}★ {self.course} by {self.student}"


class Wishlist(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="wishlist")
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="wishlisted_by")
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-added_at"]
        constraints = [models.UniqueConstraint(fields=["user", "course"], name="unique_wishlist")]


class Announcement(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="announcements")
    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name="announcements")
    title = models.CharField(max_length=200)
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title


def _certificate_code():
    return "OLMS-" + secrets.token_hex(4).upper() + "-" + secrets.token_hex(2).upper()


class Certificate(models.Model):
    enrollment = models.OneToOneField(
        "payments.Enrollment", on_delete=models.CASCADE, related_name="certificate"
    )
    code = models.CharField(max_length=32, unique=True, default=_certificate_code, editable=False)
    issued_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.code

    def get_absolute_url(self):
        return reverse("courses:certificate", args=[self.code])


class Question(models.Model):
    """One multiple-choice question in a lesson's practice quiz."""
    OPTION_CHOICES = (("a", "A"), ("b", "B"), ("c", "C"), ("d", "D"))
    material = models.ForeignKey(Material, on_delete=models.CASCADE, related_name="questions")
    text = models.CharField("Question", max_length=400)
    option_a = models.CharField(max_length=200)
    option_b = models.CharField(max_length=200)
    option_c = models.CharField(max_length=200, blank=True)
    option_d = models.CharField(max_length=200, blank=True)
    correct = models.CharField("Correct option", max_length=1, choices=OPTION_CHOICES)
    explanation = models.CharField(max_length=400, blank=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return self.text

    @property
    def options(self):
        return [(key, self.option_text(key)) for key, _ in self.OPTION_CHOICES if self.option_text(key)]

    def option_text(self, key):
        return getattr(self, f"option_{key}") if key in dict(self.OPTION_CHOICES) else ""


class QuizAttempt(models.Model):
    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name="quiz_attempts")
    material = models.ForeignKey(Material, on_delete=models.CASCADE, related_name="attempts")
    score = models.PositiveSmallIntegerField()
    total = models.PositiveSmallIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.student} {self.score}/{self.total}"

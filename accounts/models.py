from django.contrib.auth.models import AbstractUser
from django.db import models
from django.urls import reverse

from core.validators import validate_image_file


class CustomUser(AbstractUser):
    ROLE_CHOICES = (
        ("admin", "Admin"),
        ("teacher", "Teacher"),
        ("student", "Student"),
    )
    # Roles a visitor may choose on the public sign-up form. "admin" is never self-assignable.
    PUBLIC_ROLE_CHOICES = (
        ("student", "Student"),
        ("teacher", "Teacher"),
    )
    GENDER_CHOICES = (
        ("Male", "Male"),
        ("Female", "Female"),
        ("Other", "Other"),
    )

    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default="student")

    # For all users
    phone = models.CharField(max_length=20, blank=True, null=True)
    gender = models.CharField(max_length=10, choices=GENDER_CHOICES, blank=True, null=True)
    profile_photo = models.ImageField(
        upload_to="profiles/", blank=True, null=True, validators=[validate_image_file]
    )
    bio = models.TextField(blank=True, default="")

    # Teacher specific
    qualification = models.CharField(max_length=255, blank=True, null=True)
    expertise = models.CharField(max_length=255, blank=True, null=True)

    def is_teacher(self):
        return self.role == "teacher"

    def is_student(self):
        return self.role == "student"

    def is_admin(self):
        return self.role == "admin" or self.is_superuser

    @property
    def display_name(self):
        return self.get_full_name() or self.username

    @property
    def initials(self):
        name = self.display_name.replace("_", " ").split()
        letters = "".join(part[0] for part in name[:2]).upper()
        return letters or self.username[:2].upper()

    def get_absolute_url(self):
        return reverse("accounts:instructor", args=[self.username])

    def __str__(self):
        return f"{self.username} ({self.get_role_display()})"

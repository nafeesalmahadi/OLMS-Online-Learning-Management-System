from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import CustomUser

PASSWORD = "StrongPass!2345"


class RegistrationTests(TestCase):
    def test_student_registration_logs_in(self):
        response = self.client.post(reverse("accounts:register"), {
            "username": "teststudent", "email": "Test@Example.com", "password1": PASSWORD,
            "password2": PASSWORD, "role": "student",
        })
        self.assertRedirects(response, reverse("accounts:dashboard"))
        user = CustomUser.objects.get(username="teststudent")
        self.assertEqual(user.role, "student")
        self.assertEqual(user.email, "test@example.com")

    def test_cannot_self_register_as_admin(self):
        response = self.client.post(reverse("accounts:register"), {
            "username": "sneaky", "email": "s@example.com", "password1": PASSWORD,
            "password2": PASSWORD, "role": "admin",
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(CustomUser.objects.filter(username="sneaky").exists())

    def test_duplicate_email_rejected(self):
        CustomUser.objects.create_user("first", "dup@example.com", PASSWORD)
        response = self.client.post(reverse("accounts:register"), {
            "username": "second", "email": "DUP@example.com", "password1": PASSWORD,
            "password2": PASSWORD, "role": "student",
        })
        self.assertContains(response, "already exists")


class LoginTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = CustomUser.objects.create_user("testuser", "u@test.com", PASSWORD, role="student")

    def test_login_with_username(self):
        response = self.client.post(reverse("accounts:login"), {"username": "testuser", "password": PASSWORD})
        self.assertRedirects(response, reverse("accounts:dashboard"))

    def test_login_with_email(self):
        response = self.client.post(reverse("accounts:login"), {"username": "U@test.com", "password": PASSWORD})
        self.assertRedirects(response, reverse("accounts:dashboard"))

    @override_settings(LOGIN_MAX_ATTEMPTS=3)
    def test_lockout_after_repeated_failures(self):
        for _ in range(3):
            self.client.post(reverse("accounts:login"), {"username": "testuser", "password": "wrong"})
        response = self.client.post(reverse("accounts:login"), {"username": "testuser", "password": PASSWORD})
        self.assertEqual(response.status_code, 429)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logout_requires_post(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)
        self.client.post(reverse("accounts:logout"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_password_reset_sends_email(self):
        self.client.post(reverse("accounts:password_reset"), {"email": "u@test.com"})
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("/accounts/password/reset/", mail.outbox[0].body)


class ProfileTests(TestCase):
    def setUp(self):
        self.teacher = CustomUser.objects.create_user("teach", "t@test.com", PASSWORD, role="teacher",
                                                      first_name="Tina")

    def test_profile_edit(self):
        self.client.force_login(self.teacher)
        response = self.client.post(reverse("accounts:profile_edit"), {
            "first_name": "Tina", "last_name": "Rahman", "email": "t@test.com", "bio": "Hello!",
        })
        self.assertRedirects(response, reverse("accounts:profile"))
        self.teacher.refresh_from_db()
        self.assertEqual(self.teacher.bio, "Hello!")

    def test_public_instructor_pages(self):
        self.assertContains(self.client.get(reverse("accounts:instructors")), "Tina")
        self.assertEqual(self.client.get(reverse("accounts:instructor", args=["teach"])).status_code, 200)
        self.assertEqual(self.client.get(reverse("accounts:instructor", args=["nobody"])).status_code, 404)

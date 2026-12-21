import io

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from accounts.models import CustomUser
from courses.models import Certificate, Course
from messaging.models import Conversation
from payments.models import Enrollment, Payment


class SmokeTests(TestCase):
    """Loads the demo data and opens every main page as each kind of user."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", stdout=io.StringIO())
        call_command("seed_demo", stdout=io.StringIO())  # running twice must be safe

    def urls_for(self, user):
        course = Course.objects.first()
        lesson = course.materials.first()
        urls = [
            reverse("core:home"), reverse("courses:course_list"), course.get_absolute_url(),
            reverse("accounts:instructors"), reverse("accounts:instructor", args=["farzana"]),
            reverse("courses:certificate_verify"), reverse("courses:certificate", args=[Certificate.objects.first().code]),
            reverse("courses:lesson", args=[course.pk, lesson.pk]),
        ]
        if user:
            urls += [reverse("accounts:dashboard"), reverse("accounts:profile"), reverse("accounts:profile_edit"),
                     reverse("messaging:inbox"), reverse("accounts:password_change")]
            if user.is_student():
                urls += [reverse("payments:my_enrollments"), reverse("courses:wishlist")]
                enr = Enrollment.objects.filter(student=user, status="paid").first()
                urls += [reverse("payments:invoice_detail", args=[enr.payment.pk])]
            if user.is_teacher() or user.is_admin():
                urls += [reverse("payments:review_list"), reverse("payments:review_list") + "?status=all",
                         reverse("payments:coupons")]
            if user.is_teacher():
                mine = user.courses.first()
                urls += [reverse("courses:teacher_course_list"), reverse("courses:course_create"),
                         reverse("courses:course_edit", args=[mine.pk]), reverse("courses:material_add", args=[mine.pk]),
                         reverse("courses:course_students", args=[mine.pk]), reverse("courses:course_delete", args=[mine.pk])]
        return urls

    def test_pages_render_for_every_role(self):
        for username in (None, "amena", "farzana", "admin"):
            user = CustomUser.objects.get(username=username) if username else None
            if user:
                self.client.force_login(user)
            else:
                self.client.logout()
            for url in self.urls_for(user):
                with self.subTest(user=username, url=url):
                    response = self.client.get(url)
                    self.assertEqual(response.status_code, 200, url)

    def test_chat_page(self):
        conv = Conversation.objects.first()
        self.client.force_login(conv.student)
        r = self.client.get(reverse("messaging:conversation_detail", args=[conv.course_id, conv.teacher_id]))
        self.assertContains(r, "data-chat")

    def test_demo_has_pending_payment(self):
        self.assertTrue(Payment.objects.filter(status="submitted").exists())

    def test_custom_404(self):
        response = self.client.get("/definitely-not-here/")
        self.assertEqual(response.status_code, 404)

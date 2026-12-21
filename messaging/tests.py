from django.test import TestCase
from django.urls import reverse

from accounts.models import CustomUser
from courses.models import Category, Course
from payments.models import Enrollment

from .models import Conversation, Message

PASSWORD = "StrongPass!2345"


class MessagingTests(TestCase):
    def setUp(self):
        self.teacher = CustomUser.objects.create_user("teacher1", password=PASSWORD, role="teacher")
        self.student = CustomUser.objects.create_user("student1", password=PASSWORD, role="student")
        self.outsider = CustomUser.objects.create_user("student2", password=PASSWORD, role="student")
        self.course = Course.objects.create(teacher=self.teacher, title="Chat Course", description="Desc",
                                            category=Category.objects.create(name="Programming"), price=0)
        Enrollment.objects.create(student=self.student, course=self.course, status="paid")
        self.url = reverse("messaging:conversation_detail", args=[self.course.pk, self.teacher.pk])

    def test_student_can_start_conversation(self):
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertTrue(Conversation.objects.filter(course=self.course, student=self.student).exists())

    def test_send_message(self):
        self.client.force_login(self.student)
        response = self.client.post(self.url, {"text": "Hello teacher"})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Message.objects.filter(text="Hello teacher").exists())

    def test_chat_text_is_not_rendered_as_flash_message(self):
        """Regression: the old view passed chat messages as `messages`, which the base
        template rendered as alert banners."""
        self.client.force_login(self.student)
        self.client.post(self.url, {"text": "Unique chat line 42"})
        html = self.client.get(self.url).content.decode()
        self.assertEqual(html.count("Unique chat line 42"), 1)
        self.assertNotIn('data-toast role="status">', html.split("Unique chat line 42")[0][-400:])

    def test_ajax_send_and_poll(self):
        self.client.force_login(self.student)
        r = self.client.post(self.url, {"text": "<b>hi</b>"}, HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        data = r.json()
        self.assertTrue(data["ok"])
        self.assertIn("&lt;b&gt;", data["message"]["html"])  # escaped
        conv = Conversation.objects.get()
        self.client.force_login(self.teacher)
        poll = self.client.get(reverse("messaging:conversation_poll", args=[conv.pk]), {"after": 0}).json()
        self.assertEqual(len(poll["messages"]), 1)
        self.assertFalse(poll["messages"][0]["mine"])
        self.assertTrue(Message.objects.get().is_read)

    def test_outsiders_blocked(self):
        self.client.force_login(self.student)
        self.client.get(self.url)
        conv = Conversation.objects.get()
        self.client.force_login(self.outsider)
        self.assertRedirects(self.client.get(self.url), self.course.get_absolute_url())
        self.assertEqual(self.client.get(reverse("messaging:conversation_poll", args=[conv.pk])).status_code, 403)

    def test_inbox_and_unread_badge(self):
        self.client.force_login(self.student)
        self.client.post(self.url, {"text": "Question"})
        self.client.force_login(self.teacher)
        response = self.client.get(reverse("messaging:inbox"))
        self.assertContains(response, "Question")
        self.assertEqual(response.context["unread_messages_count"], 1)

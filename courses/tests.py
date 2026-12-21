import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import CustomUser
from core.validators import video_embed_url, video_info
from payments.models import Enrollment

from .models import Category, Certificate, Course, LessonProgress, Material, Question, QuizAttempt, Review, Wishlist

PASSWORD = "StrongPass!2345"


class Base(TestCase):
    def setUp(self):
        self.teacher = CustomUser.objects.create_user("teacher1", password=PASSWORD, role="teacher")
        self.other_teacher = CustomUser.objects.create_user("teacher2", password=PASSWORD, role="teacher")
        self.student = CustomUser.objects.create_user("student1", password=PASSWORD, role="student")
        self.category = Category.objects.create(name="Programming", icon="code")
        self.course = Course.objects.create(teacher=self.teacher, title="Django Basics", description="Desc",
                                            category=self.category, price=500)
        self.l1 = Material.objects.create(course=self.course, title="Intro", material_type="article",
                                          content="Hi", order=1, is_preview=True)
        self.l2 = Material.objects.create(course=self.course, title="Models", material_type="article",
                                          content="Hi", order=2)

    def enroll(self):
        return Enrollment.objects.create(student=self.student, course=self.course, status="paid")


class CatalogTests(Base):
    def test_list_search_filters_and_sorts(self):
        Course.objects.create(teacher=self.teacher, title="Free English", description="d", price=0)
        url = reverse("courses:course_list")
        self.assertContains(self.client.get(url), "Django Basics")
        r = self.client.get(url, {"price": "free"})
        self.assertContains(r, "Free English")
        self.assertNotContains(r, "Django Basics")
        self.assertContains(self.client.get(url, {"q": "django"}), "Django Basics")
        for sort in ("newest", "popular", "rating", "price_low", "price_high", "bogus"):
            self.assertEqual(self.client.get(url, {"sort": sort, "category": "abc"}).status_code, 200)

    def test_detail_is_public(self):
        self.assertContains(self.client.get(self.course.get_absolute_url()), "Django Basics")

    def test_draft_hidden_from_public(self):
        self.course.is_active = False
        self.course.save()
        self.assertEqual(self.client.get(self.course.get_absolute_url()).status_code, 403)
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(self.course.get_absolute_url()).status_code, 200)


class LessonAccessTests(Base):
    def test_preview_is_open_locked_lesson_redirects(self):
        self.assertEqual(self.client.get(self.l1.get_absolute_url()).status_code, 200)
        r = self.client.get(self.l2.get_absolute_url())
        self.assertEqual(r.status_code, 302)
        self.assertIn("/accounts/login/", r["Location"])
        self.client.force_login(self.student)
        self.assertRedirects(self.client.get(self.l2.get_absolute_url()), self.course.get_absolute_url())

    def test_enrolled_student_completes_course_and_gets_certificate(self):
        self.enroll()
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(self.l2.get_absolute_url()).status_code, 200)
        url1 = reverse("courses:lesson_complete", args=[self.l1.pk])
        r = self.client.post(url1, HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        self.assertEqual(r.json()["percent"], 50)
        self.assertFalse(Certificate.objects.exists())
        r = self.client.post(reverse("courses:lesson_complete", args=[self.l2.pk]), HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        self.assertEqual(r.json()["percent"], 100)
        cert = Certificate.objects.get()
        self.assertEqual(r.json()["certificate_url"], cert.get_absolute_url())
        self.assertContains(self.client.get(cert.get_absolute_url()), "Certificate of completion")
        verify = self.client.get(reverse("courses:certificate_verify"), {"code": cert.code.lower()})
        self.assertContains(verify, "Valid certificate")
        # toggling again un-completes
        self.client.post(url1)
        self.assertEqual(LessonProgress.objects.filter(student=self.student).count(), 1)

    def test_unenrolled_cannot_track_progress(self):
        self.client.force_login(self.student)
        self.assertEqual(self.client.post(reverse("courses:lesson_complete", args=[self.l1.pk])).status_code, 403)


class ReviewWishlistTests(Base):
    def test_only_enrolled_can_review(self):
        self.client.force_login(self.student)
        url = reverse("courses:review_submit", args=[self.course.pk])
        self.assertEqual(self.client.post(url, {"rating": 5}).status_code, 403)
        self.enroll()
        self.client.post(url, {"rating": 4, "comment": "Nice"})
        self.client.post(url, {"rating": 5, "comment": "Even better"})  # updates, not duplicates
        review = Review.objects.get()
        self.assertEqual((review.rating, review.comment), (5, "Even better"))

    def test_wishlist_toggle_ajax(self):
        self.client.force_login(self.student)
        url = reverse("courses:wishlist_toggle", args=[self.course.pk])
        self.assertTrue(self.client.post(url, HTTP_X_REQUESTED_WITH="XMLHttpRequest").json()["saved"])
        self.assertContains(self.client.get(reverse("courses:wishlist")), "Django Basics")
        self.assertFalse(self.client.post(url, HTTP_X_REQUESTED_WITH="XMLHttpRequest").json()["saved"])
        self.assertFalse(Wishlist.objects.exists())


class TeacherToolsTests(Base):
    def test_teacher_creates_course(self):
        self.client.force_login(self.teacher)
        response = self.client.post(reverse("courses:course_create"), {
            "title": "New Course", "description": "Intro", "category": self.category.id, "price": "1000",
            "level": "beginner", "language": "English", "duration_hours": 3, "is_active": True,
        })
        course = Course.objects.get(title="New Course")
        self.assertRedirects(response, reverse("courses:material_add", args=[course.pk]))
        self.assertEqual(course.teacher, self.teacher)

    def test_student_cannot_create_course(self):
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(reverse("courses:course_create")).status_code, 403)

    def test_other_teacher_cannot_edit_or_delete(self):
        self.client.force_login(self.other_teacher)
        self.assertEqual(self.client.get(reverse("courses:course_edit", args=[self.course.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse("courses:course_delete", args=[self.course.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse("courses:material_delete", args=[self.l1.pk])).status_code, 403)
        self.assertTrue(Course.objects.filter(pk=self.course.pk).exists())

    def test_pdf_upload_validation(self):
        self.client.force_login(self.teacher)
        url = reverse("courses:material_add", args=[self.course.pk])
        fake = SimpleUploadedFile("notes.pdf", b"MZ this is an exe", content_type="application/pdf")
        r = self.client.post(url, {"title": "PDF", "material_type": "pdf", "order": 3, "duration_minutes": 0, "pdf_file": fake})
        self.assertContains(r, "does not look like a real PDF")
        r = self.client.post(url, {"title": "PDF", "material_type": "pdf", "order": 3, "duration_minutes": 0})
        self.assertContains(r, "Please upload a PDF file")
        real = SimpleUploadedFile("notes.pdf", b"%PDF-1.4 minimal", content_type="application/pdf")
        r = self.client.post(url, {"title": "PDF", "material_type": "pdf", "order": 3, "duration_minutes": 0, "pdf_file": real})
        self.assertRedirects(r, self.course.get_absolute_url())

    def test_announcement_and_students_page(self):
        self.enroll()
        self.client.force_login(self.teacher)
        self.client.post(reverse("courses:announcement_create", args=[self.course.pk]), {"title": "Hello", "body": "Welcome"})
        self.assertEqual(self.course.announcements.count(), 1)
        self.assertContains(self.client.get(reverse("courses:course_students", args=[self.course.pk])), "student1")
        self.client.force_login(self.student)
        self.assertEqual(self.client.post(reverse("courses:announcement_create", args=[self.course.pk]), {"title": "x", "body": "y"}).status_code, 403)


class VideoEmbedTests(TestCase):
    def test_youtube_and_vimeo(self):
        self.assertEqual(video_embed_url("https://www.youtube.com/watch?v=abc123XYZ_-&t=10"),
                         "https://www.youtube-nocookie.com/embed/abc123XYZ_-")
        self.assertEqual(video_embed_url("https://youtu.be/abc123"), "https://www.youtube-nocookie.com/embed/abc123")
        self.assertEqual(video_embed_url("https://vimeo.com/76979871"), "https://player.vimeo.com/video/76979871")
        self.assertIsNone(video_embed_url("https://example.com/video.mp4"))
        self.assertIsNone(video_embed_url("https://youtube.com/watch?v=<script>"))


class VideoLinkCardTests(Base):
    def test_video_info(self):
        yt = video_info("https://www.youtube.com/watch?v=rfscVS0vtbw")
        self.assertEqual(yt["site"], "YouTube")
        self.assertEqual(yt["thumbnail"], "https://i.ytimg.com/vi/rfscVS0vtbw/hqdefault.jpg")
        fb = video_info("https://web.facebook.com/watch/?v=123")
        self.assertEqual((fb["site"], fb["thumbnail"]), ("Facebook", None))
        self.assertEqual(video_info("https://videos.example.org/clip/9")["site"], "videos.example.org")

    def test_lesson_shows_card_that_opens_new_tab(self):
        video = Material.objects.create(course=self.course, title="Watch me", material_type="video",
                                        video_url="https://youtu.be/rfscVS0vtbw", order=3, is_preview=True)
        html = self.client.get(video.get_absolute_url()).content.decode()
        self.assertIn('href="https://youtu.be/rfscVS0vtbw" target="_blank" rel="noopener noreferrer"', html)
        self.assertIn("i.ytimg.com/vi/rfscVS0vtbw/hqdefault.jpg", html)
        self.assertNotIn("<iframe", html)
        # The course card in the catalog uses the video thumbnail as its cover.
        self.assertContains(self.client.get(reverse("courses:course_list")), "i.ytimg.com/vi/rfscVS0vtbw")

    def test_any_site_link_works(self):
        video = Material.objects.create(course=self.course, title="Drive video", material_type="video",
                                        video_url="https://drive.google.com/file/d/abc/view", order=3, is_preview=True)
        self.assertContains(self.client.get(video.get_absolute_url()), "Google Drive")

    def test_locked_video_link_not_leaked(self):
        Material.objects.create(course=self.course, title="Paid video", material_type="video",
                                video_url="https://vimeo.com/76979871", order=3)
        self.assertNotContains(self.client.get(self.course.get_absolute_url()), "vimeo.com/76979871")


class FreeYouTubeTests(Base):
    def test_youtube_lessons_are_free_for_everyone(self):
        yt = Material.objects.create(course=self.course, title="YT", material_type="video",
                                     video_url="https://www.youtube.com/watch?v=rfscVS0vtbw", order=3)
        self.assertTrue(yt.is_preview)  # forced free on save
        # Anonymous visitor can open it, no payment or login needed.
        self.assertEqual(self.client.get(yt.get_absolute_url()).status_code, 200)
        self.assertContains(self.client.get(self.course.get_absolute_url()), 'class="badge-green">Free</a>')
        # A logged-in student who hasn't paid can open it too.
        self.client.force_login(self.student)
        self.assertContains(self.client.get(yt.get_absolute_url()), "Free · no payment needed")

    def test_other_video_sites_stay_paid(self):
        vimeo = Material.objects.create(course=self.course, title="Vimeo", material_type="video",
                                        video_url="https://vimeo.com/76979871", order=3)
        self.assertFalse(vimeo.is_free)
        self.client.force_login(self.student)
        self.assertRedirects(self.client.get(vimeo.get_absolute_url()), self.course.get_absolute_url())

    def test_switching_from_youtube_to_paid_type(self):
        lesson = Material.objects.create(course=self.course, title="X", material_type="video",
                                         video_url="https://youtu.be/rfscVS0vtbw", order=3)
        self.client.force_login(self.teacher)
        self.client.post(reverse("courses:material_edit", args=[lesson.pk]), {
            "title": "X", "material_type": "article", "content": "Now an article", "order": 3, "duration_minutes": 0})
        lesson.refresh_from_db()
        self.assertEqual(lesson.material_type, "article")
        self.assertFalse(lesson.is_preview)  # unticked box respected once it is no longer YouTube


class ProtectedFileAndQuizTests(Base):
    def setUp(self):
        super().setUp()
        self.media = tempfile.mkdtemp()
        override = override_settings(MEDIA_ROOT=self.media)
        override.enable()
        self.addCleanup(override.disable)
        self.addCleanup(shutil.rmtree, self.media)
        self.l2.material_type = "pdf"
        self.l2.pdf_file = SimpleUploadedFile("paid.pdf", b"%PDF-1.4 secret")
        self.l2.save()

    def test_paid_pdf_needs_enrollment(self):
        url = reverse("courses:lesson_pdf", args=[self.l2.pk])
        name = self.l2.pdf_file.name
        for path in (name, "./" + name, "/" + name, "avatars/../" + name):
            self.assertEqual(self.client.get("/media/" + path).status_code, 404, path)
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.enroll()
        self.assertEqual(b"".join(self.client.get(url).streaming_content), b"%PDF-1.4 secret")

    def test_quiz_scoring_and_permissions(self):
        q = Question.objects.create(material=self.l1, text="2+2?", option_a="3", option_b="4", correct="b")
        url = reverse("courses:quiz", args=[self.l1.pk])
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.get(reverse("courses:quiz_manage", args=[self.l1.pk])).status_code, 403)
        self.enroll()
        self.assertContains(self.client.post(url, {f"q{q.pk}": "b"}), "1 / 1")
        self.assertEqual(QuizAttempt.objects.get().score, 1)
        self.client.force_login(self.other_teacher)
        self.assertEqual(self.client.post(reverse("courses:question_delete", args=[q.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("courses:course_students_csv", args=[self.course.pk])).status_code, 403)
        self.client.force_login(self.teacher)
        self.assertContains(self.client.get(reverse("courses:course_students_csv", args=[self.course.pk])), "student1")

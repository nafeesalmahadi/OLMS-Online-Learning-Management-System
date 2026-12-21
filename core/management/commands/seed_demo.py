"""
python manage.py seed_demo

Fills an empty database with demo accounts, courses, lessons, enrollments, reviews,
messages and a pending payment so every screen has something to show.
Safe to run more than once (it only creates what is missing).
"""
import os
from datetime import timedelta
from decimal import Decimal

from django.conf import settings

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import CustomUser
from courses.models import Announcement, Category, Course, LessonProgress, Material, Question, Review
from messaging.models import Conversation, Message
from payments.models import Coupon, Enrollment, Payment

LOCAL_DEMO_PASSWORD = "Demo@12345"  # only used with DEBUG=1 or in tests

CATEGORIES = [
    ("Programming", "code", "Write real software, from your first line to production."),
    ("Data Science & AI", "brain", "Machine learning, data analysis and AI fundamentals."),
    ("Computer Systems", "chip", "Operating systems, networks and how computers really work."),
    ("Languages", "globe", "Speak and write with confidence."),
    ("Design", "palette", "UI/UX, graphics and visual thinking."),
    ("Business", "chart", "Marketing, finance and entrepreneurship."),
]

TEACHERS = [
    ("farzana", "Farzana", "Yeasmin", "M.Sc. in Computer Science", "Python, Machine Learning",
     "I have taught programming and machine learning for eight years and love turning hard ideas into simple steps."),
    ("rahim", "Rahim", "Chowdhury", "B.Sc. in CSE, AWS Certified", "Web development, Cloud",
     "Full-stack engineer who has shipped products for startups across Dhaka. I teach the way teams actually build."),
    ("nadia", "Nadia", "Islam", "MA in English Literature", "IELTS, Academic writing",
     "IELTS trainer with 1,000+ students who reached their target band."),
]

STUDENTS = [("amena", "Amena", "Alo"), ("tanvir", "Tanvir", "Hasan"), ("sumaiya", "Sumaiya", "Akter"),
            ("arif", "Arif", "Rahman")]

COURSES = [
    # teacher, category, title, subtitle, price, level, hours, featured, video
    ("farzana", "Data Science & AI", "Machine Learning from Zero",
     "Build, evaluate and deploy your first ML models with Python and scikit-learn.",
     1500, "beginner", 18, True, "https://www.youtube.com/watch?v=i_LwzRVP7bg"),
    ("farzana", "Programming", "Python for Absolute Beginners",
     "The friendliest path into programming — variables to mini-projects.",
     0, "beginner", 10, True, "https://www.youtube.com/watch?v=rfscVS0vtbw"),
    ("rahim", "Programming", "Modern JavaScript Bootcamp",
     "ES2024, async code, the DOM and a portfolio project you can show employers.",
     1200, "intermediate", 22, True, "https://www.youtube.com/watch?v=PkZNo7MFNFg"),
    ("rahim", "Computer Systems", "Operating Systems Essentials",
     "Processes, threads, memory and file systems explained with diagrams and labs.",
     1000, "intermediate", 14, False, None),
    ("nadia", "Languages", "IELTS Band 7+ Masterclass",
     "Strategies, templates and timed practice for all four modules.",
     800, "all", 12, True, None),
    ("nadia", "Languages", "Everyday English Conversation",
     "Speak naturally in interviews, meetings and daily life.",
     0, "beginner", 6, False, None),
    ("rahim", "Design", "UI/UX Design Fundamentals",
     "Research, wireframes, visual design and usability testing — end to end.",
     1100, "beginner", 9, False, None),
    ("farzana", "Business", "Data-Driven Marketing",
     "Use analytics to plan campaigns, measure results and grow.",
     900, "intermediate", 8, False, None),
]

LESSONS = [
    ("Welcome & course roadmap", "article", 6, True),
    ("Core concepts explained", "video", 24, False),
    ("Hands-on lab: your first project", "article", 35, False),
    ("Common mistakes and how to avoid them", "article", 15, False),
    ("Mini quiz & recap", "article", 10, False),
]

ARTICLE = (
    "In this lesson you will learn the key ideas step by step.\n\n"
    "1. Read the short explanation below.\n2. Try the example yourself.\n3. Mark the lesson complete when you are done.\n\n"
    "Tip: learning sticks when you practise. Pause, try things, and use the Inbox to ask your instructor questions."
)

REVIEWS = [
    (5, "Clear explanations and the labs made everything click. Highly recommended!"),
    (5, "Best course I've taken online — the instructor answers questions quickly."),
    (4, "Very practical. I'd love even more exercises, but overall excellent."),
    (4, "Great pacing for beginners and the certificate is a nice touch."),
]


class Command(BaseCommand):
    help = "Create demo users, courses, lessons, enrollments, reviews and messages."

    @transaction.atomic
    def handle(self, *args, **options):
        DEMO_PASSWORD = os.environ.get("DEMO_PASSWORD")
        if not DEMO_PASSWORD:
            if not (settings.DEBUG or settings.TESTING):
                self.stdout.write(self.style.WARNING(
                    "Demo data skipped: set DEMO_PASSWORD to a private password to load it on a live server."))
                return
            DEMO_PASSWORD = LOCAL_DEMO_PASSWORD
        elif len(DEMO_PASSWORD) < 10 or DEMO_PASSWORD == LOCAL_DEMO_PASSWORD:
            raise CommandError("DEMO_PASSWORD must be at least 10 characters and not the public one.")
        now = timezone.now()

        admin, created = CustomUser.objects.get_or_create(
            username="admin", defaults={"email": "admin@olms.local", "role": "admin", "is_staff": True,
                                        "is_superuser": True, "first_name": "Site", "last_name": "Admin"})
        if created:
            admin.set_password(DEMO_PASSWORD)
            admin.save()

        cats = {}
        for name, icon, desc in CATEGORIES:
            cats[name], _ = Category.objects.get_or_create(name=name, defaults={"icon": icon, "description": desc})

        teachers = {}
        for username, first, last, qual, exp, bio in TEACHERS:
            u, created = CustomUser.objects.get_or_create(
                username=username, defaults={"email": f"{username}@olms.local", "role": "teacher", "first_name": first,
                                             "last_name": last, "qualification": qual, "expertise": exp, "bio": bio})
            if created:
                u.set_password(DEMO_PASSWORD)
                u.save()
            teachers[username] = u

        students = []
        for username, first, last in STUDENTS:
            u, created = CustomUser.objects.get_or_create(
                username=username, defaults={"email": f"{username}@olms.local", "role": "student",
                                             "first_name": first, "last_name": last})
            if created:
                u.set_password(DEMO_PASSWORD)
                u.save()
            students.append(u)

        courses = []
        for i, (t, cat, title, sub, price, level, hours, featured, video) in enumerate(COURSES):
            course, created = Course.objects.get_or_create(
                title=title, teacher=teachers[t],
                defaults={
                    "subtitle": sub, "category": cats[cat], "price": Decimal(price), "level": level,
                    "duration_hours": hours, "is_featured": featured,
                    "description": f"{sub}\n\nThis course is designed for learners who want practical, job-ready "
                                   f"skills. Every module mixes short explanations with hands-on practice, and you "
                                   f"can message the instructor whenever you get stuck.",
                    "what_you_learn": "Understand the core ideas with confidence\nBuild real projects step by step\n"
                                      "Avoid the most common beginner mistakes\nEarn a verifiable certificate",
                    "requirements": "A computer or phone with internet\nCuriosity and 30 minutes a day",
                })
            if created:
                Course.objects.filter(pk=course.pk).update(created_at=now - timedelta(days=60 - i * 6))
                for order, (ltitle, kind, minutes, preview) in enumerate(LESSONS, start=1):
                    if kind == "video" and not video:
                        kind = "article"
                    Material.objects.create(
                        course=course, title=ltitle, material_type=kind, order=order, duration_minutes=minutes,
                        is_preview=preview, video_url=video if kind == "video" else None,
                        content=ARTICLE if kind == "article" else "", description="Short lesson summary.")
            courses.append(course)

        # Enrollments, progress, reviews
        plan = [(0, [0, 1, 2, 4]), (1, [0, 2, 5]), (2, [1, 4, 6]), (3, [1, 3])]
        for s_idx, c_idxs in plan:
            student = students[s_idx]
            for n, c_idx in enumerate(c_idxs):
                course = courses[c_idx]
                enr, created = Enrollment.objects.get_or_create(student=student, course=course,
                                                                defaults={"status": "paid"})
                if not created:
                    continue
                paid_at = now - timedelta(days=150 - (s_idx * 25 + n * 9))
                Enrollment.objects.filter(pk=enr.pk).update(paid_at=paid_at)
                pay = Payment.objects.create(
                    enrollment=enr, amount=course.price, original_amount=course.price,
                    method="bkash" if course.price else "free", status="verified", is_successful=True,
                    transaction_id=f"DEMO{student.pk:02d}{course.pk:03d}TX" if course.price else None,
                    sender_number="01700000000" if course.price else "", reviewed_by=course.teacher)
                Payment.objects.filter(pk=pay.pk).update(reviewed_at=paid_at)
                from payments.models import Invoice
                Invoice.objects.get_or_create(payment=pay)
                lessons = list(course.materials.all())
                done = len(lessons) if (s_idx + n) % 3 == 0 else (s_idx + n) % len(lessons)
                for lesson in lessons[:done]:
                    LessonProgress.objects.get_or_create(student=student, material=lesson)
                if done == len(lessons):
                    from courses.models import Certificate
                    Certificate.objects.get_or_create(enrollment=enr)
                if (s_idx + n) % 2 == 0 or n == 0:
                    rating, text = REVIEWS[(s_idx + n) % len(REVIEWS)]
                    Review.objects.get_or_create(course=course, student=student,
                                                 defaults={"rating": rating, "comment": text})

        # A payment waiting for review, so the review queue isn't empty.
        pending_course = courses[6]
        enr, created = Enrollment.objects.get_or_create(student=students[3], course=pending_course,
                                                        defaults={"status": "pending"})
        if created:
            Payment.objects.create(enrollment=enr, amount=pending_course.price, original_amount=pending_course.price,
                                   method="bkash", status="submitted", sender_number="01811111111",
                                   transaction_id="9JK4ABCD12")

        Coupon.objects.get_or_create(code="WELCOME20", defaults={"percent_off": 20, "created_by": admin})
        Coupon.objects.get_or_create(code="MLHALF", defaults={"percent_off": 50, "course": courses[0],
                                                              "created_by": teachers["farzana"], "max_uses": 50})

        Announcement.objects.get_or_create(
            course=courses[0], author=teachers["farzana"], title="Live Q&A this Friday at 8 PM",
            defaults={"body": "Bring your questions about model evaluation. The link will be shared in the Inbox."})
        Announcement.objects.get_or_create(
            course=courses[2], author=teachers["rahim"], title="New project lesson added",
            defaults={"body": "A complete to-do app project is now available in the lessons list. Enjoy!"})

        conv, created = Conversation.objects.get_or_create(course=courses[0], student=students[0],
                                                           teacher=teachers["farzana"])
        if created:
            Message.objects.create(conversation=conv, sender=students[0], is_read=True,
                                   text="Assalamu alaikum! Should I learn NumPy before lesson 3?")
            Message.objects.create(conversation=conv, sender=teachers["farzana"], is_read=True,
                                   text="Wa alaikum assalam! Basic NumPy helps, but lesson 3 covers what you need.")
            Message.objects.create(conversation=conv, sender=students[0], is_read=False,
                                   text="Perfect, thank you so much!")

        quiz_lesson = courses[0].materials.order_by("order").first()
        if quiz_lesson and not quiz_lesson.questions.exists():
            Question.objects.create(material=quiz_lesson, text="Which data should you use to judge a trained model?",
                                    option_a="The training data", option_b="Data the model has not seen",
                                    option_c="Only the first 10 rows", correct="b",
                                    explanation="Unseen data shows how well the model generalizes.")
        self.stdout.write(self.style.SUCCESS("Demo data ready."))
        if DEMO_PASSWORD != LOCAL_DEMO_PASSWORD:
            self.stdout.write("Accounts admin, farzana and amena use your DEMO_PASSWORD.")
            return
        self.stdout.write(f"  Admin:    admin   / {DEMO_PASSWORD}")
        self.stdout.write(f"  Teacher:  farzana / {DEMO_PASSWORD}   (also rahim, nadia)")
        self.stdout.write(f"  Student:  amena   / {DEMO_PASSWORD}   (also tanvir, sumaiya, arif)")

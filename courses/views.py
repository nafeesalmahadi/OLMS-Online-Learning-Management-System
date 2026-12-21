import csv

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Max, Q
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from core.decorators import teacher_required
from payments.models import Enrollment

from .forms import AnnouncementForm, CourseForm, MaterialForm, QuestionForm, ReviewForm
from .models import (Announcement, Category, Certificate, Course, LessonProgress, Material,
                     Question, QuizAttempt, Review, Wishlist)

SORTS = {
    "newest": ("Newest", ["-created_at"]),
    "popular": ("Most popular", ["-student_count", "-created_at"]),
    "rating": ("Highest rated", ["-avg_rating", "-review_count"]),
    "price_low": ("Price: low to high", ["price", "-created_at"]),
    "price_high": ("Price: high to low", ["-price", "-created_at"]),
}


def _wants_json(request):
    return request.headers.get("x-requested-with") == "XMLHttpRequest" or "application/json" in request.headers.get("accept", "")


def can_manage(user, course):
    return user.is_authenticated and (course.teacher_id == user.pk or user.is_admin())


def can_learn(user, course):
    return can_manage(user, course) or course.is_enrolled(user)


# ------------------------------------------------------------------- catalog
def course_list_view(request):
    query = request.GET.get("q", "").strip()
    category_id = request.GET.get("category", "")
    level = request.GET.get("level", "")
    price = request.GET.get("price", "")
    sort = request.GET.get("sort", "newest")
    if sort not in SORTS:
        sort = "newest"

    courses = Course.objects.published().with_stats().select_related("teacher", "category")
    if query:
        courses = courses.filter(
            Q(title__icontains=query) | Q(subtitle__icontains=query) | Q(description__icontains=query)
            | Q(teacher__username__icontains=query) | Q(teacher__first_name__icontains=query)
            | Q(category__name__icontains=query)
        )
    if category_id.isdigit():
        courses = courses.filter(category_id=int(category_id))
    if level in dict(Course.LEVEL_CHOICES):
        courses = courses.filter(level=level)
    if price == "free":
        courses = courses.filter(price=0)
    elif price == "paid":
        courses = courses.filter(price__gt=0)

    page_obj = Paginator(courses.order_by(*SORTS[sort][1]), 9).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)

    wishlisted = set()
    if request.user.is_authenticated:
        wishlisted = set(Wishlist.objects.filter(user=request.user).values_list("course_id", flat=True))

    return render(request, "courses/course_list.html", {
        "page_obj": page_obj,
        "categories": Category.objects.all(),
        "selected_category": category_id,
        "selected_level": level,
        "selected_price": price,
        "sort": sort,
        "sorts": [(k, v[0]) for k, v in SORTS.items()],
        "levels": Course.LEVEL_CHOICES,
        "query": query,
        "querystring": params.urlencode(),
        "wishlisted": wishlisted,
        "has_filters": any([query, category_id, level, price]),
    })


def course_detail_view(request, pk):
    course = get_object_or_404(Course.objects.select_related("teacher", "category"), pk=pk)
    if not course.is_active and not can_manage(request.user, course):
        raise PermissionDenied("This course is not published.")

    materials = list(course.materials.all())
    user = request.user
    is_enrolled = course.is_enrolled(user)
    enrollment = None
    completed_ids = set()
    review_form = None
    my_review = None
    if user.is_authenticated:
        enrollment = Enrollment.objects.filter(student=user, course=course).select_related("payment").first()
        completed_ids = set(
            LessonProgress.objects.filter(student=user, material__course=course).values_list("material_id", flat=True)
        )
        if is_enrolled:
            my_review = Review.objects.filter(course=course, student=user).first()
            review_form = ReviewForm(instance=my_review)

    pending_payment = None
    if enrollment and not enrollment.is_paid:
        pending_payment = getattr(enrollment, "payment", None)

    progress_pct = round(len(completed_ids) * 100 / len(materials)) if materials and is_enrolled else 0
    next_lesson = next((m for m in materials if m.pk not in completed_ids), materials[0] if materials else None)

    return render(request, "courses/course_detail.html", {
        "course": course,
        "materials": materials,
        "is_enrolled": is_enrolled,
        "can_manage": can_manage(user, course),
        "enrollment": enrollment,
        "pending_payment": pending_payment,
        "completed_ids": completed_ids,
        "progress_pct": progress_pct,
        "next_lesson": next_lesson,
        "rating": course.rating_summary(),
        "reviews": course.reviews.select_related("student")[:10],
        "review_form": review_form,
        "my_review": my_review,
        "announcements": course.announcements.select_related("author")[:5] if (is_enrolled or can_manage(user, course)) else [],
        "announcement_form": AnnouncementForm() if can_manage(user, course) else None,
        "student_count": course.enrollments.filter(status="paid").count(),
        "total_minutes": sum(m.duration_minutes for m in materials),
        "in_wishlist": user.is_authenticated and Wishlist.objects.filter(user=user, course=course).exists(),
        "certificate": Certificate.objects.filter(enrollment=enrollment).first() if enrollment else None,
        "related": Course.objects.published().with_stats().filter(category=course.category)
        .exclude(pk=course.pk).select_related("teacher", "category")[:3] if course.category_id else [],
    })


# -------------------------------------------------------------------- learning
def lesson_view(request, course_pk, pk):
    course = get_object_or_404(Course.objects.select_related("teacher"), pk=course_pk)
    lesson = get_object_or_404(Material, pk=pk, course=course)
    if not course.is_active and not can_learn(request.user, course):
        raise PermissionDenied("This course is not published.")
    if not lesson.is_free:
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if not can_learn(request.user, course):
            messages.warning(request, "Enroll in this course to unlock every lesson.")
            return redirect("courses:course_detail", pk=course.pk)

    lessons = list(course.materials.all())
    idx = next(i for i, m in enumerate(lessons) if m.pk == lesson.pk)
    completed_ids = set()
    if request.user.is_authenticated:
        completed_ids = set(
            LessonProgress.objects.filter(student=request.user, material__course=course).values_list("material_id", flat=True)
        )
    return render(request, "courses/lesson.html", {
        "course": course,
        "lesson": lesson,
        "lessons": lessons,
        "prev_lesson": lessons[idx - 1] if idx > 0 else None,
        "next_lesson": lessons[idx + 1] if idx + 1 < len(lessons) else None,
        "completed_ids": completed_ids,
        "is_enrolled": course.is_enrolled(request.user),
        "can_manage": can_manage(request.user, course),
        "progress_pct": round(len(completed_ids) * 100 / len(lessons)) if lessons else 0,
        "question_count": lesson.questions.count(),
    })


def lesson_pdf_view(request, pk):
    """PDFs are only served after the same access check as the lesson page."""
    lesson = get_object_or_404(Material.objects.select_related("course"), pk=pk)
    course = lesson.course
    allowed = can_learn(request.user, course) or (course.is_active and lesson.is_free)
    if not allowed:
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        raise PermissionDenied("Enroll in this course to open this file.")
    if not lesson.pdf_file:
        raise Http404
    try:
        handle = lesson.pdf_file.open("rb")
    except FileNotFoundError:
        raise Http404("The file is no longer on the server.")
    response = FileResponse(handle, content_type="application/pdf",
                            as_attachment="download" in request.GET, filename=f"lesson-{lesson.pk}.pdf")
    response["Cache-Control"] = "private, no-store"
    return response


def _maybe_issue_certificate(user, course):
    enrollment = Enrollment.objects.filter(student=user, course=course, status="paid").first()
    if not enrollment:
        return None
    total = course.materials.count()
    done = LessonProgress.objects.filter(student=user, material__course=course).count()
    if total and done >= total:
        cert, _ = Certificate.objects.get_or_create(enrollment=enrollment)
        return cert
    return None


@login_required
@require_POST
def toggle_complete_view(request, pk):
    lesson = get_object_or_404(Material.objects.select_related("course"), pk=pk)
    course = lesson.course
    if not course.is_enrolled(request.user):
        raise PermissionDenied("Only enrolled students track progress.")
    progress = LessonProgress.objects.filter(student=request.user, material=lesson)
    if progress.exists():
        progress.delete()
        completed = False
    else:
        LessonProgress.objects.create(student=request.user, material=lesson)
        completed = True
    cert = _maybe_issue_certificate(request.user, course)
    total = course.materials.count()
    done = LessonProgress.objects.filter(student=request.user, material__course=course).count()
    pct = round(done * 100 / total) if total else 0

    if _wants_json(request):
        return JsonResponse({
            "completed": completed, "percent": pct, "done": done, "total": total,
            "certificate_url": cert.get_absolute_url() if cert else None,
        })
    if cert and completed and pct == 100:
        messages.success(request, "Course complete! Your certificate is ready.")
    nxt = request.POST.get("next")
    if nxt and nxt.startswith("/") and not nxt.startswith("//"):
        return redirect(nxt)
    return redirect(lesson.get_absolute_url())


# ---------------------------------------------------------- reviews / wishlist
@login_required
@require_POST
def review_submit_view(request, pk):
    course = get_object_or_404(Course, pk=pk)
    if not course.is_enrolled(request.user):
        raise PermissionDenied("Only enrolled students can review this course.")
    existing = Review.objects.filter(course=course, student=request.user).first()
    form = ReviewForm(request.POST, instance=existing)
    if form.is_valid():
        review = form.save(commit=False)
        review.course = course
        review.student = request.user
        review.save()
        messages.success(request, "Thanks! Your review was saved.")
    else:
        messages.error(request, "Please choose a star rating.")
    return redirect(f"{course.get_absolute_url()}#reviews")


@login_required
@require_POST
def review_delete_view(request, pk):
    review = get_object_or_404(Review, pk=pk)
    if review.student_id != request.user.pk and not request.user.is_admin():
        raise PermissionDenied
    course = review.course
    review.delete()
    messages.info(request, "Review removed.")
    return redirect(f"{course.get_absolute_url()}#reviews")


@login_required
@require_POST
def wishlist_toggle_view(request, pk):
    course = get_object_or_404(Course, pk=pk, is_active=True)
    item = Wishlist.objects.filter(user=request.user, course=course)
    if item.exists():
        item.delete()
        saved = False
    else:
        Wishlist.objects.create(user=request.user, course=course)
        saved = True
    if _wants_json(request):
        return JsonResponse({"saved": saved})
    messages.success(request, "Saved to your wishlist." if saved else "Removed from your wishlist.")
    nxt = request.POST.get("next", "")
    return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else course.get_absolute_url())


@login_required
def wishlist_view(request):
    items = Wishlist.objects.filter(user=request.user).select_related("course__teacher", "course__category")
    return render(request, "courses/wishlist.html", {"items": items})


# ------------------------------------------------------------- certificates
def certificate_view(request, code):
    cert = get_object_or_404(
        Certificate.objects.select_related("enrollment__student", "enrollment__course__teacher"), code=code.upper()
    )
    return render(request, "courses/certificate.html", {"cert": cert})


def certificate_verify_view(request):
    code = request.GET.get("code", "").strip().upper()
    result = None
    if code:
        result = Certificate.objects.filter(code=code).select_related("enrollment__student", "enrollment__course").first()
    return render(request, "courses/certificate_verify.html", {"code": code, "result": result, "searched": bool(code)})


# ------------------------------------------------------------ teacher tools
@teacher_required
def teacher_course_list_view(request):
    courses = Course.objects.filter(teacher=request.user).with_stats().select_related("category")
    return render(request, "courses/teacher_course_list.html", {"courses": courses})


@teacher_required
def course_create_view(request):
    form = CourseForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        course = form.save(commit=False)
        course.teacher = request.user
        course.save()
        messages.success(request, "Course created. Now add your first lesson.")
        return redirect("courses:material_add", course_pk=course.pk)
    return render(request, "courses/course_form.html", {"form": form, "title": "Create a new course"})


def _owned_course(request, pk):
    course = get_object_or_404(Course, pk=pk)
    if not can_manage(request.user, course):
        raise PermissionDenied("You can only manage your own courses.")
    return course


@login_required
def course_update_view(request, pk):
    course = _owned_course(request, pk)
    form = CourseForm(request.POST or None, request.FILES or None, instance=course)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Course updated successfully.")
        return redirect("courses:course_detail", pk=course.pk)
    return render(request, "courses/course_form.html", {"form": form, "title": "Edit course", "course": course})


@login_required
def course_delete_view(request, pk):
    course = _owned_course(request, pk)
    if request.method == "POST":
        course.delete()
        messages.success(request, "Course deleted.")
        return redirect("courses:teacher_course_list" if request.user.is_teacher() else "accounts:dashboard")
    return render(request, "courses/confirm_delete.html", {
        "object_name": course.title, "kind": "course",
        "warning": "All lessons, enrollments, reviews and chat history for this course will be removed.",
        "cancel_url": course.get_absolute_url(),
    })


@login_required
def course_students_view(request, pk):
    course = _owned_course(request, pk)
    enrollments = list(course.enrollments.filter(status="paid").select_related("student"))
    for e in enrollments:
        e.done, e.total, e.pct = e.progress()
    return render(request, "courses/course_students.html", {"course": course, "enrollments": enrollments})


@login_required
def material_create_view(request, course_pk):
    course = _owned_course(request, course_pk)
    initial = {"order": course.materials.count() + 1}
    form = MaterialForm(request.POST or None, request.FILES or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        material = form.save(commit=False)
        material.course = course
        material.save()
        messages.success(request, "Lesson added.")
        if "add_another" in request.POST:
            return redirect("courses:material_add", course_pk=course.pk)
        return redirect("courses:course_detail", pk=course.pk)
    return render(request, "courses/material_form.html", {"form": form, "course": course, "title": "Add a lesson"})


@login_required
def material_update_view(request, pk):
    material = get_object_or_404(Material.objects.select_related("course"), pk=pk)
    course = _owned_course(request, material.course_id)
    form = MaterialForm(request.POST or None, request.FILES or None, instance=material)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Lesson updated.")
        return redirect("courses:course_detail", pk=course.pk)
    return render(request, "courses/material_form.html", {"form": form, "course": course, "title": "Edit lesson", "material": material})


@login_required
def material_delete_view(request, pk):
    material = get_object_or_404(Material.objects.select_related("course"), pk=pk)
    course = _owned_course(request, material.course_id)
    if request.method == "POST":
        material.delete()
        messages.success(request, "Lesson deleted.")
        return redirect("courses:course_detail", pk=course.pk)
    return render(request, "courses/confirm_delete.html", {
        "object_name": material.title, "kind": "lesson",
        "warning": "Students will lose access to this lesson and its progress record.",
        "cancel_url": course.get_absolute_url(),
    })


@login_required
@require_POST
def announcement_create_view(request, pk):
    course = _owned_course(request, pk)
    form = AnnouncementForm(request.POST)
    if form.is_valid():
        ann = form.save(commit=False)
        ann.course = course
        ann.author = request.user
        ann.save()
        messages.success(request, "Announcement posted to your students.")
    else:
        messages.error(request, "Announcements need a title and a message.")
    return redirect(f"{course.get_absolute_url()}#announcements")


@login_required
@require_POST
def announcement_delete_view(request, pk):
    ann = get_object_or_404(Announcement, pk=pk)
    course = _owned_course(request, ann.course_id)
    ann.delete()
    messages.info(request, "Announcement deleted.")
    return redirect(f"{course.get_absolute_url()}#announcements")


# ------------------------------------------------------------------- quizzes
@login_required
def quiz_view(request, pk):
    lesson = get_object_or_404(Material.objects.select_related("course"), pk=pk)
    if not can_learn(request.user, lesson.course):
        raise PermissionDenied("Enroll in this course to take its quizzes.")
    questions = list(lesson.questions.all())
    if not questions:
        raise Http404("This lesson has no quiz yet.")
    results, score = None, 0
    if request.method == "POST":
        results = []
        for q in questions:
            chosen = request.POST.get(f"q{q.pk}", "")
            ok = chosen == q.correct
            score += ok
            results.append({"q": q, "chosen": q.option_text(chosen), "answer": q.option_text(q.correct), "ok": ok})
        # Teachers and admins can try a quiz without it counting as a student attempt.
        if lesson.course.is_enrolled(request.user):
            QuizAttempt.objects.create(student=request.user, material=lesson, score=score, total=len(questions))
    best = QuizAttempt.objects.filter(student=request.user, material=lesson).aggregate(b=Max("score"))["b"]
    return render(request, "courses/quiz.html", {
        "lesson": lesson, "course": lesson.course, "questions": questions,
        "results": results, "score": score, "total": len(questions), "best": best,
    })


@login_required
def quiz_manage_view(request, pk):
    lesson = get_object_or_404(Material, pk=pk)
    course = _owned_course(request, lesson.course_id)
    form = QuestionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        question = form.save(commit=False)
        question.material = lesson
        question.save()
        messages.success(request, "Question added.")
        return redirect("courses:quiz_manage", pk=lesson.pk)
    return render(request, "courses/quiz_manage.html",
                  {"lesson": lesson, "course": course, "form": form, "questions": lesson.questions.all()})


@login_required
@require_POST
def question_delete_view(request, pk):
    question = get_object_or_404(Question.objects.select_related("material"), pk=pk)
    _owned_course(request, question.material.course_id)
    question.delete()
    messages.info(request, "Question deleted.")
    return redirect("courses:quiz_manage", pk=question.material_id)


@login_required
def course_students_csv_view(request, pk):
    course = _owned_course(request, pk)
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="course-{course.pk}-students.csv"'
    writer = csv.writer(response)
    writer.writerow(["Name", "Email", "Enrolled", "Lessons done", "Lessons total", "Progress %", "Quiz points (best)"])
    for e in course.enrollments.filter(status="paid").select_related("student"):
        done, total, pct = e.progress()
        best = (QuizAttempt.objects.filter(student=e.student, material__course=course)
                .values("material").annotate(b=Max("score")))
        row = [e.student.display_name, e.student.email, f"{e.paid_at or e.created_at:%Y-%m-%d}",
               done, total, pct, sum(r["b"] for r in best)]
        # Stop spreadsheet programs from running user-supplied text as formulas.
        writer.writerow(["'" + v if isinstance(v, str) and v[:1] in ("=", "+", "-", "@") else v for v in row])
    return response

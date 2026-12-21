from django.db.models import Avg, Count, Q
from django.shortcuts import render

from accounts.models import CustomUser
from courses.models import Category, Course, Review
from payments.models import Enrollment


def home_view(request):
    courses = Course.objects.published().with_stats().select_related("teacher", "category")
    featured = list(courses.order_by("-is_featured", "-student_count", "-created_at")[:6])
    stats = {
        "courses": Course.objects.published().count(),
        "students": CustomUser.objects.filter(role="student").count(),
        "teachers": CustomUser.objects.filter(role="teacher").count(),
        "enrollments": Enrollment.objects.filter(status="paid").count(),
    }
    categories = Category.objects.annotate(
        n=Count("course", filter=Q(course__is_active=True))
    ).order_by("-n", "name")[:8]
    instructors = (
        CustomUser.objects.filter(role="teacher", is_active=True)
        .annotate(course_count=Count("courses", filter=Q(courses__is_active=True), distinct=True),
                  rating=Avg("courses__reviews__rating"))
        .filter(course_count__gt=0).order_by("-course_count")[:4]
    )
    # Only real reviews written by enrolled students are shown.
    testimonials = Review.objects.filter(rating__gte=4).exclude(comment="").select_related("student", "course")[:3]
    return render(request, "core/home.html", {
        "featured": featured, "stats": stats, "categories": categories,
        "instructors": instructors, "testimonials": testimonials,
    })


def error_404(request, exception=None):
    return render(request, "errors/404.html", status=404)


def error_403(request, exception=None):
    return render(request, "errors/403.html", status=403)


def error_500(request):
    return render(request, "errors/500.html", status=500)

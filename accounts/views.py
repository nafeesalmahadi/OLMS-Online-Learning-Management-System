from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.core.cache import cache
from django.db.models import Avg, Count, Q, Sum
from django.db.models.functions import TruncMonth
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from courses.models import Announcement, Certificate, Course, Review, Wishlist
from messaging.models import Message
from payments.models import Enrollment, Payment

from .forms import ProfileUpdateForm, UserLoginForm, UserRegisterForm
from .models import CustomUser


# --------------------------------------------------------------------------- auth
def register_view(request):
    if request.user.is_authenticated:
        return redirect("accounts:dashboard")
    if request.method == "POST":
        form = UserRegisterForm(request.POST, request.FILES)
        if form.is_valid():
            user = form.save()
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            messages.success(request, f"Welcome to {settings.SITE_NAME}, {user.display_name}! Your account is ready.")
            return redirect("accounts:dashboard")
    else:
        form = UserRegisterForm(initial={"role": request.GET.get("role", "student")})
    return render(request, "accounts/register.html", {"form": form})


def _client_ip(request):
    # Behind a host's proxy the real visitor is the last X-Forwarded-For entry
    # (earlier entries can be faked by the visitor).
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "") if settings.TRUST_PROXY else ""
    return forwarded.split(",")[-1].strip() or request.META.get("REMOTE_ADDR", "unknown")


class CustomLoginView(LoginView):
    authentication_form = UserLoginForm
    template_name = "accounts/login.html"
    redirect_authenticated_user = True

    def _key(self):
        username = (self.request.POST.get("username") or "").strip().lower()
        return f"login-fail:{_client_ip(self.request)}:{username}"

    def post(self, request, *args, **kwargs):
        attempts = cache.get(self._key(), 0)
        if attempts >= settings.LOGIN_MAX_ATTEMPTS:
            form = self.get_form()
            form.errors.clear()
            messages.error(
                request,
                f"Too many failed attempts. Please wait {settings.LOGIN_LOCKOUT_MINUTES} minutes and try again.",
            )
            return self.render_to_response(self.get_context_data(form=form, locked=True), status=429)
        return super().post(request, *args, **kwargs)

    def form_invalid(self, form):
        key = self._key()
        cache.set(key, cache.get(key, 0) + 1, settings.LOGIN_LOCKOUT_MINUTES * 60)
        return super().form_invalid(form)

    def form_valid(self, form):
        cache.delete(self._key())
        response = super().form_valid(form)
        if not form.cleaned_data.get("remember_me"):
            self.request.session.set_expiry(0)  # expire when the browser closes
        messages.success(self.request, f"Welcome back, {self.request.user.display_name}!")
        return response


@require_POST
def logout_view(request):
    logout(request)
    messages.info(request, "You have been signed out.")
    return redirect("core:home")


# ---------------------------------------------------------------------- dashboard
def _monthly_series(queryset, date_field, value_expr=None, months=6):
    """[(label, value), ...] for the last `months` months, zero-filled."""
    now = timezone.localtime()
    year, month = now.year, now.month - (months - 1)
    while month <= 0:
        month += 12
        year -= 1
    start = now.replace(year=year, month=month, day=1, hour=0, minute=0, second=0, microsecond=0)
    rows = (
        queryset.filter(**{f"{date_field}__gte": start})
        .annotate(m=TruncMonth(date_field))
        .values("m")
        .annotate(v=value_expr if value_expr is not None else Count("id"))
    )
    by_month = {r["m"].strftime("%Y-%m"): r["v"] or 0 for r in rows if r["m"]}
    series = []
    cursor = start
    for _ in range(months):
        key = cursor.strftime("%Y-%m")
        series.append({"label": cursor.strftime("%b"), "value": float(by_month.get(key, 0))})
        cursor = (cursor + timedelta(days=32)).replace(day=1)
    peak = max([s["value"] for s in series] + [1])
    for s in series:
        s["pct"] = round(s["value"] * 100 / peak)
    return series


@login_required
def dashboard_view(request):
    user = request.user
    ctx = {}
    if user.is_admin():
        verified = Payment.objects.filter(status="verified")
        ctx.update(
            panel="admin",
            total_users=CustomUser.objects.count(),
            role_counts=dict(CustomUser.objects.values_list("role").annotate(c=Count("id"))),
            total_courses=Course.objects.count(),
            total_enrollments=Enrollment.objects.filter(status="paid").count(),
            revenue=verified.aggregate(s=Sum("amount"))["s"] or Decimal("0"),
            pending_payments=Payment.objects.filter(status="submitted").count(),
            recent_payments=Payment.objects.select_related("enrollment__student", "enrollment__course")[:6],
            top_courses=Course.objects.with_stats().order_by("-student_count", "-avg_rating")[:5],
            newest_users=CustomUser.objects.order_by("-date_joined")[:6],
            chart=_monthly_series(Enrollment.objects.filter(status="paid"), "paid_at"),
            chart_title="Paid enrollments",
            revenue_chart=_monthly_series(verified, "reviewed_at", Sum("amount")),
        )
    elif user.is_teacher():
        courses = Course.objects.filter(teacher=user).with_stats().select_related("category")
        my_payments = Payment.objects.filter(enrollment__course__teacher=user)
        ctx.update(
            panel="teacher",
            courses=courses,
            total_students=Enrollment.objects.filter(course__teacher=user, status="paid")
            .values("student").distinct().count(),
            revenue=my_payments.filter(status="verified").aggregate(s=Sum("amount"))["s"] or Decimal("0"),
            avg_rating=Review.objects.filter(course__teacher=user).aggregate(a=Avg("rating"))["a"],
            pending_payments=my_payments.filter(status="submitted").select_related(
                "enrollment__student", "enrollment__course")[:5],
            pending_count=my_payments.filter(status="submitted").count(),
            recent_reviews=Review.objects.filter(course__teacher=user).select_related("student", "course")[:4],
            chart=_monthly_series(Enrollment.objects.filter(course__teacher=user, status="paid"), "paid_at"),
            chart_title="New students",
        )
    else:
        enrollments = list(
            Enrollment.objects.filter(student=user, status="paid").select_related("course", "course__teacher", "course__category")
        )
        for e in enrollments:
            e.done, e.total, e.pct = e.progress()
        course_ids = [e.course_id for e in enrollments]
        ctx.update(
            panel="student",
            enrollments=enrollments,
            in_progress=[e for e in enrollments if e.pct < 100],
            completed_count=sum(1 for e in enrollments if e.total and e.pct == 100),
            certificates=Certificate.objects.filter(enrollment__student=user).select_related("enrollment__course"),
            wishlist_count=Wishlist.objects.filter(user=user).count(),
            pending=Enrollment.objects.filter(student=user, status="pending").select_related("course"),
            announcements=Announcement.objects.filter(course_id__in=course_ids).select_related("course", "author")[:5],
            recommended=Course.objects.published().with_stats().exclude(pk__in=course_ids)
            .select_related("teacher", "category").order_by("-is_featured", "-student_count")[:3],
        )
    ctx["unread_preview"] = (
        Message.objects.filter(Q(conversation__student=user) | Q(conversation__teacher=user), is_read=False)
        .exclude(sender=user).select_related("sender", "conversation__course")[:4]
    )
    return render(request, "accounts/dashboard.html", ctx)


# ------------------------------------------------------------------------ profile
@login_required
def profile_view(request):
    return render(request, "accounts/profile.html", {"profile_user": request.user})


@login_required
def profile_update_view(request):
    if request.method == "POST":
        form = ProfileUpdateForm(request.POST, request.FILES, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Profile updated successfully.")
            return redirect("accounts:profile")
    else:
        form = ProfileUpdateForm(instance=request.user)
    return render(request, "accounts/profile_edit.html", {"form": form})


def instructor_list_view(request):
    instructors = (
        CustomUser.objects.filter(role="teacher", is_active=True)
        .annotate(
            course_count=Count("courses", filter=Q(courses__is_active=True), distinct=True),
            student_count=Count("courses__enrollments", filter=Q(courses__enrollments__status="paid"), distinct=True),
            rating=Avg("courses__reviews__rating"),
        )
        .order_by("-student_count", "username")
    )
    return render(request, "accounts/instructor_list.html", {"instructors": instructors})


def instructor_detail_view(request, username):
    instructor = get_object_or_404(CustomUser, username=username, role="teacher", is_active=True)
    courses = Course.objects.published().filter(teacher=instructor).with_stats().select_related("category")
    stats = {
        "courses": courses.count(),
        "students": Enrollment.objects.filter(course__teacher=instructor, status="paid").values("student").distinct().count(),
        "rating": Review.objects.filter(course__teacher=instructor).aggregate(a=Avg("rating"))["a"],
        "reviews": Review.objects.filter(course__teacher=instructor).count(),
    }
    return render(request, "accounts/instructor_detail.html",
                  {"instructor": instructor, "courses": courses, "stats": stats})

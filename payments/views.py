from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from core.decorators import staff_or_teacher_required
from courses.models import Course

from .forms import BkashPaymentForm, CouponApplyForm, CouponForm, PaymentReviewForm
from .models import Coupon, Enrollment, Payment


def _enroll_free(enrollment, method="free", coupon=None, original=None):
    payment, _ = Payment.objects.get_or_create(
        enrollment=enrollment, defaults={"amount": 0, "method": method}
    )
    payment.amount = 0
    payment.method = method
    payment.coupon = coupon
    payment.original_amount = original
    payment.mark_verified(note="Free enrollment")
    return payment


@login_required
def start_enrollment_view(request, course_pk):
    """Creates (or resumes) an enrollment. GET just shows the course page again."""
    course = get_object_or_404(Course, pk=course_pk, is_active=True)
    if request.method != "POST":
        return redirect("courses:course_detail", pk=course.pk)

    if request.user.pk == course.teacher_id:
        messages.error(request, "Teachers cannot purchase their own course.")
        return redirect("courses:course_detail", pk=course.pk)
    if not request.user.is_student():
        messages.error(request, "Only student accounts can enroll in courses.")
        return redirect("courses:course_detail", pk=course.pk)

    enrollment, _ = Enrollment.objects.get_or_create(
        student=request.user, course=course, defaults={"status": "pending"}
    )
    if enrollment.is_paid:
        messages.info(request, "You are already enrolled in this course.")
        return redirect("courses:course_detail", pk=course.pk)
    if enrollment.status == "cancelled":
        enrollment.status = "pending"
        enrollment.save(update_fields=["status"])

    if course.is_free:
        _enroll_free(enrollment)
        messages.success(request, f"You're in! Enjoy “{course.title}”.")
        return redirect("courses:course_detail", pk=course.pk)

    return redirect("payments:bkash_checkout", enrollment_id=enrollment.id)


@login_required
def bkash_checkout_view(request, enrollment_id):
    enrollment = get_object_or_404(
        Enrollment.objects.select_related("course__teacher"), id=enrollment_id, student=request.user
    )
    course = enrollment.course
    if enrollment.is_paid:
        messages.info(request, "This course is already unlocked.")
        return redirect("courses:course_detail", pk=course.pk)

    payment, created = Payment.objects.get_or_create(
        enrollment=enrollment, defaults={"amount": course.price, "original_amount": course.price, "method": "bkash"}
    )
    # Keep the price in sync with the course unless a coupon was applied.
    if not payment.coupon_id and payment.status in {"awaiting", "rejected"} and payment.amount != course.price:
        payment.amount = payment.original_amount = course.price
        payment.save(update_fields=["amount", "original_amount"])

    coupon_form = CouponApplyForm()
    form = BkashPaymentForm(payment=payment)

    if request.method == "POST" and payment.status != "submitted":
        action = request.POST.get("action", "pay")
        if action == "coupon":
            coupon_form = CouponApplyForm(request.POST)
            if coupon_form.is_valid():
                coupon = Coupon.objects.filter(code=coupon_form.cleaned_data["code"]).first()
                error = "Coupon code not found." if coupon is None else coupon.check_valid_for(course)
                if error:
                    coupon_form.add_error("code", error)
                else:
                    new_amount = coupon.apply_to(course.price)
                    if new_amount == 0:
                        _enroll_free(enrollment, coupon=coupon, original=course.price)
                        messages.success(request, f"Coupon {coupon.code} applied — the course is free for you. Enjoy!")
                        return redirect("courses:course_detail", pk=course.pk)
                    payment.coupon = coupon
                    payment.original_amount = course.price
                    payment.amount = new_amount
                    payment.save(update_fields=["coupon", "original_amount", "amount"])
                    messages.success(request, f"Coupon {coupon.code} applied: {coupon.percent_off}% off.")
                    return redirect("payments:bkash_checkout", enrollment_id=enrollment.id)
        elif action == "remove_coupon":
            payment.coupon = None
            payment.amount = payment.original_amount = course.price
            payment.save(update_fields=["coupon", "amount", "original_amount"])
            return redirect("payments:bkash_checkout", enrollment_id=enrollment.id)
        else:
            if payment.coupon and payment.coupon.check_valid_for(course):
                payment.coupon = None
                payment.amount = payment.original_amount = course.price
                payment.save(update_fields=["coupon", "amount", "original_amount"])
                messages.warning(request, "Your coupon is no longer valid. Please check the new total.")
                return redirect("payments:bkash_checkout", enrollment_id=enrollment.id)
            form = BkashPaymentForm(request.POST, payment=payment)
            if form.is_valid():
                payment.sender_number = form.cleaned_data["bkash_number"]
                payment.transaction_id = form.cleaned_data["transaction_id"]
                payment.status = "submitted"
                payment.review_note = ""
                try:
                    with transaction.atomic():
                        payment.save()
                except IntegrityError:
                    form.add_error("transaction_id", "This Transaction ID has already been used.")
                else:
                    if settings.PAYMENT_AUTO_APPROVE:
                        payment.mark_verified(note="Auto-approved (demo mode)")
                        messages.success(request, "Payment confirmed! You are now enrolled.")
                        return redirect("payments:invoice_detail", payment_id=payment.id)
                    messages.success(
                        request,
                        "Payment submitted. The instructor will verify your Transaction ID shortly — "
                        "you'll get access as soon as it's confirmed.",
                    )
                    return redirect("payments:my_enrollments")

    return render(request, "payments/bkash_checkout.html", {
        "form": form,
        "coupon_form": coupon_form,
        "course": course,
        "enrollment": enrollment,
        "payment": payment,
        "merchant_number": settings.BKASH_MERCHANT_NUMBER,
    })


@login_required
def my_enrollments_view(request):
    enrollments = list(
        Enrollment.objects.filter(student=request.user).select_related("course__teacher", "course__category", "payment")
    )
    for e in enrollments:
        e.payment_obj = getattr(e, "payment", None)
        e.done, e.total, e.pct = e.progress() if e.is_paid else (0, 0, 0)
    total_spent = Payment.objects.filter(enrollment__student=request.user, status="verified").aggregate(s=Sum("amount"))["s"] or 0
    return render(request, "payments/my_enrollments.html", {"enrollments": enrollments, "total_spent": total_spent})


@login_required
def invoice_detail_view(request, payment_id):
    payment = get_object_or_404(
        Payment.objects.select_related("enrollment__student", "enrollment__course__teacher", "coupon"), id=payment_id
    )
    user = request.user
    allowed = (
        payment.enrollment.student_id == user.pk
        or payment.enrollment.course.teacher_id == user.pk
        or user.is_admin()
    )
    if not allowed:
        raise PermissionDenied
    return render(request, "payments/invoice_detail.html", {
        "payment": payment, "invoice": getattr(payment, "invoice", None),
    })


# ------------------------------------------------------------- review queue
def _reviewable_payments(user):
    qs = Payment.objects.select_related("enrollment__student", "enrollment__course", "coupon", "reviewed_by")
    if user.is_admin():
        return qs
    return qs.filter(enrollment__course__teacher=user)


@staff_or_teacher_required
def payment_review_list_view(request):
    status = request.GET.get("status", "submitted")
    qs = _reviewable_payments(request.user).exclude(method="free")
    counts = {key: qs.filter(status=key).count() for key, _ in Payment.STATUS_CHOICES}
    if status in counts:
        qs = qs.filter(status=status)
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(transaction_id__icontains=q) | Q(enrollment__student__username__icontains=q)
                       | Q(enrollment__course__title__icontains=q) | Q(sender_number__icontains=q))
    return render(request, "payments/review_list.html", {
        "payments": qs[:100], "status": status, "q": q,
        "statuses": [(key, label, counts[key]) for key, label in Payment.STATUS_CHOICES],
    })


@staff_or_teacher_required
@require_POST
def payment_review_action_view(request, pk):
    payment = get_object_or_404(_reviewable_payments(request.user), pk=pk)
    form = PaymentReviewForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Invalid action.")
    elif payment.status == "verified":
        messages.info(request, "This payment was already verified.")
    else:
        note = form.cleaned_data["note"]
        if form.cleaned_data["decision"] == "verify":
            payment.mark_verified(reviewer=request.user, note=note)
            messages.success(request, f"Verified — {payment.enrollment.student.username} now has access.")
        else:
            payment.mark_rejected(reviewer=request.user, note=note or "Transaction ID could not be matched.")
            messages.warning(request, "Payment rejected. The student can submit a corrected Transaction ID.")
    nxt = request.POST.get("next") or ""
    if not url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        nxt = "payments:review_list"
    return redirect(nxt)


# ------------------------------------------------------------------ coupons
def _manageable_coupons(user):
    qs = Coupon.objects.select_related("course")
    return qs if user.is_admin() else qs.filter(course__teacher=user)


@staff_or_teacher_required
def coupon_list_view(request):
    form = CouponForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        coupon = form.save(commit=False)
        coupon.created_by = request.user
        coupon.save()
        messages.success(request, f"Coupon {coupon.code} created.")
        return redirect("payments:coupons")
    return render(request, "payments/coupons.html", {"coupons": _manageable_coupons(request.user), "form": form})


@staff_or_teacher_required
@require_POST
def coupon_toggle_view(request, pk):
    coupon = get_object_or_404(_manageable_coupons(request.user), pk=pk)
    if request.POST.get("delete"):
        coupon.delete()
        messages.info(request, "Coupon deleted.")
    else:
        coupon.is_active = not coupon.is_active
        coupon.save(update_fields=["is_active"])
        messages.success(request, f"Coupon {coupon.code} {'activated' if coupon.is_active else 'paused'}.")
    return redirect("payments:coupons")

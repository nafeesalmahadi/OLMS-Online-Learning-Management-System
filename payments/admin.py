from django.contrib import admin, messages

from .models import Coupon, Enrollment, Invoice, Payment


@admin.register(Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):
    list_display = ("student", "course", "status", "created_at", "paid_at")
    list_filter = ("status", "course")
    search_fields = ("student__username", "course__title")


@admin.action(description="Verify selected payments (grant access)")
def verify_payments(modeladmin, request, queryset):
    n = 0
    for p in queryset.exclude(status="verified"):
        p.mark_verified(reviewer=request.user, note="Verified from admin")
        n += 1
    messages.success(request, f"{n} payment(s) verified.")


@admin.action(description="Reject selected payments")
def reject_payments(modeladmin, request, queryset):
    n = 0
    for p in queryset.exclude(status="verified"):
        p.mark_rejected(reviewer=request.user, note="Rejected from admin")
        n += 1
    messages.warning(request, f"{n} payment(s) rejected.")


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("enrollment", "amount", "method", "transaction_id", "status", "created_at")
    list_filter = ("status", "method")
    search_fields = ("enrollment__student__username", "enrollment__course__title", "transaction_id", "sender_number")
    actions = [verify_payments, reject_payments]
    readonly_fields = ("reviewed_by", "reviewed_at", "created_at", "updated_at")


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ("invoice_number", "payment", "generated_at")
    search_fields = ("invoice_number", "payment__enrollment__student__username")


@admin.register(Coupon)
class CouponAdmin(admin.ModelAdmin):
    list_display = ("code", "percent_off", "course", "used_count", "max_uses", "valid_until", "is_active")
    list_filter = ("is_active",)
    search_fields = ("code",)

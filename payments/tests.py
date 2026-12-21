from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import CustomUser
from courses.models import Category, Course

from .models import Coupon, Enrollment, Invoice, Payment

PASSWORD = "StrongPass!2345"


class Base(TestCase):
    def setUp(self):
        self.student = CustomUser.objects.create_user("student1", password=PASSWORD, role="student")
        self.student2 = CustomUser.objects.create_user("student2", password=PASSWORD, role="student")
        self.teacher = CustomUser.objects.create_user("teacher1", password=PASSWORD, role="teacher")
        self.other_teacher = CustomUser.objects.create_user("teacher2", password=PASSWORD, role="teacher")
        cat = Category.objects.create(name="Programming")
        self.course = Course.objects.create(teacher=self.teacher, title="Paid Course", description="D", category=cat, price=1000)
        self.free = Course.objects.create(teacher=self.teacher, title="Free Course", description="D", price=0)

    def start(self, user, course):
        self.client.force_login(user)
        return self.client.post(reverse("payments:start_enrollment", args=[course.pk]))

    def pay(self, trx="TRX12345AB", number="01712345678"):
        enrollment = Enrollment.objects.get(student=self.student, course=self.course)
        return self.client.post(reverse("payments:bkash_checkout", args=[enrollment.id]),
                                {"action": "pay", "bkash_number": number, "transaction_id": trx})


class EnrollmentFlowTests(Base):
    def test_get_does_not_create_enrollment(self):
        self.client.force_login(self.student)
        self.client.get(reverse("payments:start_enrollment", args=[self.course.pk]))
        self.assertFalse(Enrollment.objects.exists())

    def test_free_course_unlocks_instantly(self):
        self.start(self.student, self.free)
        self.assertEqual(Enrollment.objects.get(course=self.free).status, "paid")

    def test_teacher_cannot_enroll(self):
        self.start(self.teacher, self.course)
        self.assertFalse(Enrollment.objects.exists())

    def test_paid_course_needs_verification(self):
        response = self.start(self.student, self.course)
        enrollment = Enrollment.objects.get(student=self.student, course=self.course)
        self.assertRedirects(response, reverse("payments:bkash_checkout", args=[enrollment.id]))
        self.assertRedirects(self.pay(trx="trx12345ab"), reverse("payments:my_enrollments"))
        payment = Payment.objects.get(enrollment=enrollment)
        self.assertEqual((payment.status, payment.transaction_id), ("submitted", "TRX12345AB"))
        enrollment.refresh_from_db()
        self.assertEqual(enrollment.status, "pending")  # NOT unlocked by a typed TrxID alone

        # The course teacher verifies it.
        self.client.force_login(self.teacher)
        self.assertContains(self.client.get(reverse("payments:review_list")), "TRX12345AB")
        self.client.post(reverse("payments:review_action", args=[payment.pk]), {"decision": "verify"})
        enrollment.refresh_from_db()
        payment.refresh_from_db()
        self.assertEqual((enrollment.status, payment.status), ("paid", "verified"))
        self.assertTrue(payment.is_successful)
        self.assertTrue(Invoice.objects.filter(payment=payment).exists())

    def test_reject_then_resubmit(self):
        self.start(self.student, self.course)
        self.pay()
        payment = Payment.objects.get()
        self.client.force_login(self.teacher)
        self.client.post(reverse("payments:review_action", args=[payment.pk]), {"decision": "reject", "note": "Not found"})
        payment.refresh_from_db()
        self.assertEqual(payment.status, "rejected")
        self.client.force_login(self.student)
        self.pay(trx="NEWTRX9988")
        payment.refresh_from_db()
        self.assertEqual((payment.status, payment.transaction_id), ("submitted", "NEWTRX9988"))

    def test_other_teacher_cannot_verify(self):
        self.start(self.student, self.course)
        self.pay()
        payment = Payment.objects.get()
        self.client.force_login(self.other_teacher)
        self.assertEqual(self.client.post(reverse("payments:review_action", args=[payment.pk]), {"decision": "verify"}).status_code, 404)
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(reverse("payments:review_list")).status_code, 403)

    def test_duplicate_trx_and_bad_number_rejected(self):
        self.start(self.student, self.course)
        self.pay(trx="SAMETRX123")
        self.start(self.student2, self.course)
        enrollment2 = Enrollment.objects.get(student=self.student2)
        r = self.client.post(reverse("payments:bkash_checkout", args=[enrollment2.id]),
                             {"action": "pay", "bkash_number": "01712345678", "transaction_id": "SAMETRX123"})
        self.assertContains(r, "already been used")
        r = self.client.post(reverse("payments:bkash_checkout", args=[enrollment2.id]),
                             {"action": "pay", "bkash_number": "12345", "transaction_id": "OTHERTRX12"})
        self.assertContains(r, "valid Bangladeshi mobile number")

    @override_settings(PAYMENT_AUTO_APPROVE=True)
    def test_auto_approve_demo_mode(self):
        self.start(self.student, self.course)
        self.pay()
        self.assertEqual(Enrollment.objects.get().status, "paid")

    def test_invoice_access_control(self):
        self.start(self.student, self.course)
        self.pay()
        payment = Payment.objects.get()
        payment.mark_verified(self.teacher)
        url = reverse("payments:invoice_detail", args=[payment.pk])
        self.assertContains(self.client.get(url), payment.invoice.invoice_number)
        self.client.force_login(self.student2)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(url).status_code, 200)


class CouponTests(Base):
    def test_percentage_coupon(self):
        Coupon.objects.create(code="half", percent_off=50)
        self.start(self.student, self.course)
        enrollment = Enrollment.objects.get()
        self.client.post(reverse("payments:bkash_checkout", args=[enrollment.id]), {"action": "coupon", "code": "HALF"})
        payment = Payment.objects.get()
        self.assertEqual(payment.amount, 500)
        self.assertEqual(payment.original_amount, 1000)
        payment.mark_verified(self.teacher)
        self.assertEqual(Coupon.objects.get().used_count, 1)

    def test_full_coupon_enrolls(self):
        Coupon.objects.create(code="FREEPASS", percent_off=100, course=self.course)
        self.start(self.student, self.course)
        enrollment = Enrollment.objects.get()
        self.client.post(reverse("payments:bkash_checkout", args=[enrollment.id]), {"action": "coupon", "code": "freepass"})
        enrollment.refresh_from_db()
        self.assertEqual(enrollment.status, "paid")

    def test_invalid_coupons(self):
        Coupon.objects.create(code="OTHER", percent_off=10, course=self.free)
        Coupon.objects.create(code="USEDUP", percent_off=10, max_uses=1, used_count=1)
        self.start(self.student, self.course)
        url = reverse("payments:bkash_checkout", args=[Enrollment.objects.get().id])
        self.assertContains(self.client.post(url, {"action": "coupon", "code": "NOPE"}), "not found")
        self.assertContains(self.client.post(url, {"action": "coupon", "code": "OTHER"}), "not valid for this course")
        self.assertContains(self.client.post(url, {"action": "coupon", "code": "USEDUP"}), "usage limit")

    def test_teacher_coupon_limited_to_own_courses(self):
        foreign = Course.objects.create(teacher=self.other_teacher, title="Theirs", description="d", price=10)
        self.client.force_login(self.teacher)
        r = self.client.post(reverse("payments:coupons"), {"code": "MINE10", "percent_off": 10, "course": foreign.pk, "max_uses": 0})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Coupon.objects.exists())
        self.client.post(reverse("payments:coupons"), {"code": "MINE10", "percent_off": 10, "course": self.course.pk, "max_uses": 0})
        self.assertTrue(Coupon.objects.filter(code="MINE10").exists())

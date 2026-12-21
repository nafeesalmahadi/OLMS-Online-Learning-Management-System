from django.urls import path

from . import views

app_name = "payments"

urlpatterns = [
    path("enroll/<int:course_pk>/", views.start_enrollment_view, name="start_enrollment"),
    path("bkash/<int:enrollment_id>/", views.bkash_checkout_view, name="bkash_checkout"),
    path("my-courses/", views.my_enrollments_view, name="my_enrollments"),
    path("invoice/<int:payment_id>/", views.invoice_detail_view, name="invoice_detail"),
    path("review/", views.payment_review_list_view, name="review_list"),
    path("review/<int:pk>/", views.payment_review_action_view, name="review_action"),
    path("coupons/", views.coupon_list_view, name="coupons"),
    path("coupons/<int:pk>/toggle/", views.coupon_toggle_view, name="coupon_toggle"),
]

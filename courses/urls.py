from django.urls import path

from . import views

app_name = "courses"

urlpatterns = [
    path("", views.course_list_view, name="course_list"),
    path("<int:pk>/", views.course_detail_view, name="course_detail"),
    path("<int:course_pk>/lessons/<int:pk>/", views.lesson_view, name="lesson"),
    path("lessons/<int:pk>/pdf/", views.lesson_pdf_view, name="lesson_pdf"),
    path("lessons/<int:pk>/quiz/", views.quiz_view, name="quiz"),
    path("lessons/<int:pk>/quiz/manage/", views.quiz_manage_view, name="quiz_manage"),
    path("questions/<int:pk>/delete/", views.question_delete_view, name="question_delete"),
    path("teacher/<int:pk>/students.csv", views.course_students_csv_view, name="course_students_csv"),
    path("lessons/<int:pk>/complete/", views.toggle_complete_view, name="lesson_complete"),
    path("<int:pk>/review/", views.review_submit_view, name="review_submit"),
    path("reviews/<int:pk>/delete/", views.review_delete_view, name="review_delete"),
    path("<int:pk>/wishlist/", views.wishlist_toggle_view, name="wishlist_toggle"),
    path("wishlist/", views.wishlist_view, name="wishlist"),

    path("certificates/verify/", views.certificate_verify_view, name="certificate_verify"),
    path("certificates/<str:code>/", views.certificate_view, name="certificate"),

    path("teacher/", views.teacher_course_list_view, name="teacher_course_list"),
    path("teacher/create/", views.course_create_view, name="course_create"),
    path("teacher/<int:pk>/edit/", views.course_update_view, name="course_edit"),
    path("teacher/<int:pk>/delete/", views.course_delete_view, name="course_delete"),
    path("teacher/<int:pk>/students/", views.course_students_view, name="course_students"),
    path("<int:pk>/announcements/new/", views.announcement_create_view, name="announcement_create"),
    path("announcements/<int:pk>/delete/", views.announcement_delete_view, name="announcement_delete"),

    path("<int:course_pk>/materials/add/", views.material_create_view, name="material_add"),
    path("materials/<int:pk>/edit/", views.material_update_view, name="material_edit"),
    path("materials/<int:pk>/delete/", views.material_delete_view, name="material_delete"),
]

from django.urls import path

from . import views

app_name = "messaging"

urlpatterns = [
    path("inbox/", views.inbox_view, name="inbox"),
    path("course/<int:course_pk>/user/<int:other_user_pk>/", views.conversation_detail_view, name="conversation_detail"),
    path("conversation/<int:pk>/poll/", views.conversation_poll_view, name="conversation_poll"),
]

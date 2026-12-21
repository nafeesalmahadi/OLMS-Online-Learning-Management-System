from django.contrib import messages as django_messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Max, OuterRef, Q, Subquery
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.html import escape, linebreaks

from accounts.models import CustomUser
from courses.models import Course
from payments.models import Enrollment

from .forms import MessageForm
from .models import Conversation, Message


def _message_json(msg, me):
    return {
        "id": msg.id,
        "mine": msg.sender_id == me.pk,
        "sender": msg.sender.display_name,
        "initials": msg.sender.initials,
        "html": linebreaks(escape(msg.text)),
        "time": timezone.localtime(msg.created_at).strftime("%b %d, %H:%M"),
    }


@login_required
def inbox_view(request):
    user = request.user
    last = Message.objects.filter(conversation=OuterRef("pk")).order_by("-created_at")
    conversations = (
        Conversation.objects.filter(Q(teacher=user) | Q(student=user))
        .select_related("course", "student", "teacher")
        .annotate(
            last_message_at=Max("messages__created_at"),
            last_text=Subquery(last.values("text")[:1]),
            last_sender=Subquery(last.values("sender_id")[:1]),
            unread_count=Count("messages", filter=Q(messages__is_read=False) & ~Q(messages__sender=user)),
        )
        .order_by("-last_message_at", "-created_at")
    )

    # Contacts you are allowed to start a chat with.
    if user.is_teacher():
        contacts = (
            Enrollment.objects.filter(course__teacher=user, status="paid")
            .select_related("student", "course").order_by("course__title")
        )
        contacts = [{"course": e.course, "user": e.student} for e in contacts]
    elif user.is_student():
        contacts = (
            Enrollment.objects.filter(student=user, status="paid").select_related("course__teacher")
        )
        contacts = [{"course": e.course, "user": e.course.teacher} for e in contacts]
    else:
        contacts = []
    existing = {(c.course_id, c.student_id if user.is_teacher() else c.teacher_id) for c in conversations}
    contacts = [c for c in contacts if (c["course"].pk, c["user"].pk) not in existing]

    return render(request, "messaging/inbox.html", {"conversations": conversations, "contacts": contacts})


def _resolve_conversation(request, course, other_user):
    """Applies the access rules and returns (conversation, error_message)."""
    user = request.user
    if user.is_student():
        if not Enrollment.objects.filter(student=user, course=course, status="paid").exists():
            return None, "You must enroll in this course to message the instructor."
        if other_user.pk != course.teacher_id:
            return None, "You can only message the teacher of this course."
        student, teacher = user, course.teacher
    elif user.is_teacher():
        if user.pk != course.teacher_id:
            return None, "You can only message students of your own course."
        if not Enrollment.objects.filter(student=other_user, course=course, status="paid").exists():
            return None, "This student is not enrolled (paid) in this course."
        student, teacher = other_user, user
    else:
        return None, "Messaging is available for teachers and students only."
    conversation, _ = Conversation.objects.get_or_create(course=course, student=student, teacher=teacher)
    return conversation, None


@login_required
def conversation_detail_view(request, course_pk, other_user_pk):
    course = get_object_or_404(Course, pk=course_pk)
    other_user = get_object_or_404(CustomUser, pk=other_user_pk)
    conversation, error = _resolve_conversation(request, course, other_user)
    if error:
        django_messages.error(request, error)
        return redirect("courses:course_detail", pk=course.pk) if request.user.role in ("student", "teacher") else redirect("accounts:dashboard")

    Message.objects.filter(conversation=conversation, is_read=False).exclude(sender=request.user).update(is_read=True)

    form = MessageForm(request.POST or None)
    if request.method == "POST":
        if form.is_valid():
            msg = form.save(commit=False)
            msg.conversation = conversation
            msg.sender = request.user
            msg.save()
            if request.headers.get("x-requested-with") == "XMLHttpRequest":
                return JsonResponse({"ok": True, "message": _message_json(msg, request.user)})
            return redirect("messaging:conversation_detail", course_pk=course.pk, other_user_pk=other_user.pk)
        if request.headers.get("x-requested-with") == "XMLHttpRequest":
            return JsonResponse({"ok": False, "errors": form.errors.get_json_data()}, status=400)

    # NOTE: named chat_messages (not "messages") so it never collides with Django's
    # flash-message framework used by the base template.
    chat_messages = conversation.messages.select_related("sender").order_by("created_at")
    return render(request, "messaging/conversation_detail.html", {
        "conversation": conversation,
        "chat_messages": chat_messages,
        "form": form,
        "course": course,
        "other_user": other_user,
    })


@login_required
def conversation_poll_view(request, pk):
    conversation = get_object_or_404(Conversation.objects.select_related("course"), pk=pk)
    if request.user.pk not in (conversation.student_id, conversation.teacher_id):
        raise PermissionDenied
    try:
        after = int(request.GET.get("after", 0))
    except ValueError:
        after = 0
    new = list(conversation.messages.filter(id__gt=after).select_related("sender").order_by("created_at")[:50])
    conversation.messages.filter(id__gt=after, is_read=False).exclude(sender=request.user).update(is_read=True)
    return JsonResponse({"messages": [_message_json(m, request.user) for m in new]})

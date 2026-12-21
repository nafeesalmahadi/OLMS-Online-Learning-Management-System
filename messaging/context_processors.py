from django.db import DatabaseError
from django.db.models import Q

from .models import Message


def unread_counts(request):
    """unread_messages_count / unread_conversations_count for the navbar badge."""
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return {"unread_messages_count": 0, "unread_conversations_count": 0}
    try:
        return _counts(user)
    except DatabaseError:  # never let a badge break a page (e.g. on the 500 page)
        return {"unread_messages_count": 0, "unread_conversations_count": 0}


def _counts(user):
    unread = Message.objects.filter(
        Q(conversation__student=user) | Q(conversation__teacher=user), is_read=False
    ).exclude(sender=user)
    return {
        "unread_messages_count": unread.count(),
        "unread_conversations_count": unread.values("conversation_id").distinct().count(),
    }

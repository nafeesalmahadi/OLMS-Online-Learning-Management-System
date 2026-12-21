"""Role checks. Each one returns 403 instead of silently redirecting, so mistakes are visible."""
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


def role_required(*roles):
    def decorator(view):
        @login_required
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            user = request.user
            allowed = (
                ("teacher" in roles and user.is_teacher())
                or ("student" in roles and user.is_student())
                or ("admin" in roles and user.is_admin())
            )
            if not allowed:
                raise PermissionDenied("You do not have access to this page.")
            return view(request, *args, **kwargs)
        return wrapped
    return decorator


teacher_required = role_required("teacher")
admin_required = role_required("admin")
staff_or_teacher_required = role_required("teacher", "admin")

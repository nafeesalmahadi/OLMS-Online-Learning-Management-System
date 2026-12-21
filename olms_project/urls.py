import posixpath

from django.conf import settings
from django.contrib import admin
from django.http import Http404
from django.urls import include, path, re_path
from django.views.static import serve

admin.site.site_header = f"{settings.SITE_NAME} administration"
admin.site.site_title = settings.SITE_NAME
admin.site.index_title = "Platform management"

urlpatterns = [
    path("", include("core.urls")),
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("courses/", include("courses.urls")),
    path("messages/", include("messaging.urls")),
    path("payments/", include("payments.urls")),
]



def public_media(request, path):
    """Serve public uploads. Lesson files go through courses:lesson_pdf, which checks access."""
    clean = posixpath.normpath(path).lstrip("/")  # "./materials" and "x/../materials" must not slip by
    if clean.split("/")[0].lower() == "materials":
        raise Http404
    return serve(request, clean, document_root=settings.MEDIA_ROOT)


if settings.DEBUG or settings.SERVE_MEDIA:
    urlpatterns += [re_path(r"^media/(?P<path>.*)$", public_media)]

handler404 = "core.views.error_404"
handler403 = "core.views.error_403"
handler500 = "core.views.error_500"

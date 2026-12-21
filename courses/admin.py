from django.contrib import admin

from .models import (Announcement, Category, Certificate, Course, LessonProgress, Material,
                     Question, QuizAttempt, Review, Wishlist)


class MaterialInline(admin.TabularInline):
    model = Material
    extra = 0
    fields = ("order", "title", "material_type", "duration_minutes", "is_preview")


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "icon")
    search_fields = ("name",)


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ("title", "teacher", "category", "level", "price", "is_featured", "is_active", "created_at")
    list_filter = ("category", "level", "is_active", "is_featured")
    list_editable = ("is_featured", "is_active")
    search_fields = ("title", "description", "teacher__username")
    autocomplete_fields = ("teacher", "category")
    inlines = [MaterialInline]


@admin.register(Material)
class MaterialAdmin(admin.ModelAdmin):
    list_display = ("title", "course", "material_type", "order", "is_preview", "uploaded_at")
    list_filter = ("material_type", "is_preview", "course")
    search_fields = ("title", "course__title")


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("course", "student", "rating", "updated_at")
    list_filter = ("rating",)
    search_fields = ("course__title", "student__username", "comment")


@admin.register(Announcement)
class AnnouncementAdmin(admin.ModelAdmin):
    list_display = ("title", "course", "author", "created_at")
    search_fields = ("title", "body", "course__title")


@admin.register(Certificate)
class CertificateAdmin(admin.ModelAdmin):
    list_display = ("code", "enrollment", "issued_at")
    search_fields = ("code", "enrollment__student__username", "enrollment__course__title")
    readonly_fields = ("code", "issued_at")


admin.site.register(LessonProgress)
admin.site.register(Wishlist)
admin.site.register(Question)
admin.site.register(QuizAttempt)

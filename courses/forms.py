from django import forms

from .models import Announcement, Course, Material, Question, Review


class CourseForm(forms.ModelForm):
    class Meta:
        model = Course
        fields = [
            "title", "subtitle", "description", "category", "thumbnail", "level", "language",
            "duration_hours", "price", "what_you_learn", "requirements", "is_active",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 6}),
            "what_you_learn": forms.Textarea(attrs={"rows": 4, "placeholder": "Build a REST API\nDeploy to the cloud"}),
            "requirements": forms.Textarea(attrs={"rows": 3, "placeholder": "Basic computer skills"}),
        }
        labels = {"is_active": "Published (visible in the catalog)", "price": "Price (BDT, 0 = free)"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["thumbnail"].widget.attrs["accept"] = "image/*"


class MaterialForm(forms.ModelForm):
    class Meta:
        model = Material
        fields = [
            "title", "material_type", "description", "pdf_file", "video_url", "content",
            "order", "duration_minutes", "is_preview",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 2}),
            "content": forms.Textarea(attrs={"rows": 8}),
        }
        labels = {"is_preview": "Free preview (anyone can open this lesson)", "video_url": "Video link"}
        help_texts = {"video_url": "Paste any online video link — YouTube, Vimeo, Facebook, Google Drive, Loom… "
                                   "Students see a preview card and the video opens in a new tab. "
                                   "YouTube videos are always free — anyone can watch them without paying.",
                      "is_preview": "YouTube video lessons are free automatically."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["pdf_file"].widget.attrs["accept"] = "application/pdf,.pdf"

    def clean(self):
        cleaned = super().clean()
        kind = cleaned.get("material_type")
        pdf_file = cleaned.get("pdf_file") or (self.instance.pdf_file if self.instance.pk else None)
        video_url = cleaned.get("video_url")
        if kind == "pdf" and not pdf_file:
            self.add_error("pdf_file", "Please upload a PDF file.")
        if kind == "video" and not video_url:
            self.add_error("video_url", "Please provide a video URL (YouTube, Vimeo or a direct link).")
        if kind == "article" and not cleaned.get("content"):
            self.add_error("content", "Write the article text for this lesson.")
        return cleaned


class ReviewForm(forms.ModelForm):
    rating = forms.TypedChoiceField(
        choices=[(i, f"{i} star{'s' if i > 1 else ''}") for i in range(5, 0, -1)],
        coerce=int, widget=forms.RadioSelect,
    )

    class Meta:
        model = Review
        fields = ["rating", "comment"]
        widgets = {"comment": forms.Textarea(attrs={"rows": 3, "placeholder": "What did you like? What could be better?"})}


class AnnouncementForm(forms.ModelForm):
    class Meta:
        model = Announcement
        fields = ["title", "body"]
        widgets = {"body": forms.Textarea(attrs={"rows": 4})}


class QuestionForm(forms.ModelForm):
    class Meta:
        model = Question
        fields = ["text", "option_a", "option_b", "option_c", "option_d", "correct", "explanation"]

    def clean(self):
        data = super().clean()
        key = data.get("correct")
        if key and not data.get(f"option_{key}"):
            self.add_error("correct", "The correct option cannot be empty.")
        return data

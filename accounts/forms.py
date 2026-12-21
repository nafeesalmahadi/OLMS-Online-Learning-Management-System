from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from .models import CustomUser


class UserRegisterForm(UserCreationForm):
    # Only student/teacher are offered: nobody can make themselves an admin.
    role = forms.ChoiceField(
        choices=CustomUser.PUBLIC_ROLE_CHOICES, initial="student", widget=forms.RadioSelect
    )
    email = forms.EmailField(required=True)
    first_name = forms.CharField(required=False, max_length=150)
    last_name = forms.CharField(required=False, max_length=150)
    phone = forms.CharField(required=False, max_length=20)
    gender = forms.ChoiceField(
        required=False, choices=(("", "Prefer not to say"),) + CustomUser.GENDER_CHOICES
    )
    qualification = forms.CharField(required=False, max_length=255)
    expertise = forms.CharField(required=False, max_length=255)

    class Meta:
        model = CustomUser
        fields = [
            "username", "first_name", "last_name", "email", "password1", "password2",
            "role", "phone", "gender", "qualification", "expertise", "profile_photo",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["profile_photo"].widget.attrs["accept"] = "image/*"

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if CustomUser.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email

    def clean_phone(self):
        phone = (self.cleaned_data.get("phone") or "").strip().replace(" ", "").replace("-", "")
        if phone and not phone.lstrip("+").isdigit():
            raise forms.ValidationError("Enter digits only, e.g. 01712345678.")
        return phone or None

    def clean_role(self):
        role = self.cleaned_data["role"]
        if role not in dict(CustomUser.PUBLIC_ROLE_CHOICES):
            raise forms.ValidationError("Choose Student or Teacher.")
        return role

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = self.cleaned_data["role"]
        user.is_staff = False
        user.is_superuser = False
        if commit:
            user.save()
        return user


class UserLoginForm(AuthenticationForm):
    username = forms.CharField(
        label="Username or email",
        widget=forms.TextInput(attrs={"autofocus": True, "autocomplete": "username",
                                      "placeholder": "you@example.com"}),
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password", "placeholder": "••••••••"})
    )
    remember_me = forms.BooleanField(required=False, initial=True, label="Keep me signed in")

    def clean(self):
        # Allow logging in with an email address as well as a username.
        username = self.cleaned_data.get("username", "")
        if "@" in username:
            match = CustomUser.objects.filter(email__iexact=username.strip()).first()
            if match:
                self.cleaned_data["username"] = match.get_username()
        return super().clean()


class ProfileUpdateForm(forms.ModelForm):
    class Meta:
        model = CustomUser
        fields = [
            "first_name", "last_name", "email", "phone", "gender", "bio",
            "qualification", "expertise", "profile_photo",
        ]
        widgets = {"bio": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["profile_photo"].widget.attrs["accept"] = "image/*"

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower()
        if email and CustomUser.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Another account already uses this email.")
        return email

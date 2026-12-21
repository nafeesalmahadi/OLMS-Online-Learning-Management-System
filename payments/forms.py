import re

from django import forms

from .models import Coupon, Payment

BD_MOBILE = re.compile(r"^(?:\+?88)?01[3-9]\d{8}$")


class BkashPaymentForm(forms.Form):
    bkash_number = forms.CharField(
        label="Your bKash number", max_length=15,
        widget=forms.TextInput(attrs={"placeholder": "01XXXXXXXXX", "inputmode": "tel", "autocomplete": "tel"}),
    )
    transaction_id = forms.CharField(
        label="Transaction ID (TrxID)", max_length=50,
        widget=forms.TextInput(attrs={"placeholder": "e.g. 9JK4ABCD12", "autocomplete": "off"}),
    )

    def __init__(self, *args, payment=None, **kwargs):
        self.payment = payment
        super().__init__(*args, **kwargs)

    def clean_bkash_number(self):
        number = self.cleaned_data["bkash_number"].replace(" ", "").replace("-", "")
        if not BD_MOBILE.match(number):
            raise forms.ValidationError("Enter a valid Bangladeshi mobile number, e.g. 01712345678.")
        return number[-11:]

    def clean_transaction_id(self):
        trx = self.cleaned_data["transaction_id"].strip().upper()
        if not re.fullmatch(r"[A-Z0-9]{8,20}", trx):
            raise forms.ValidationError("A bKash TrxID is 8-20 letters/numbers, e.g. 9JK4ABCD12.")
        used = Payment.objects.filter(transaction_id=trx)
        if self.payment is not None:
            used = used.exclude(pk=self.payment.pk)
        if used.exists():
            raise forms.ValidationError("This Transaction ID has already been used.")
        return trx


class CouponApplyForm(forms.Form):
    code = forms.CharField(max_length=30, widget=forms.TextInput(attrs={"placeholder": "Coupon code"}))

    def clean_code(self):
        return self.cleaned_data["code"].strip().upper()


class PaymentReviewForm(forms.Form):
    decision = forms.ChoiceField(choices=(("verify", "Verify"), ("reject", "Reject")))
    note = forms.CharField(max_length=255, required=False)


class CouponForm(forms.ModelForm):
    class Meta:
        model = Coupon
        fields = ["code", "percent_off", "course", "max_uses", "valid_until", "is_active"]
        widgets = {"valid_until": forms.DateTimeInput(attrs={"type": "datetime-local"})}

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        from courses.models import Course
        if user is not None and not user.is_admin():
            self.fields["course"].queryset = Course.objects.filter(teacher=user)
            self.fields["course"].required = True
            self.fields["course"].empty_label = None
            self.fields["course"].help_text = "Coupons you create apply to one of your own courses."

    def clean_code(self):
        code = self.cleaned_data["code"].strip().upper()
        if not re.fullmatch(r"[A-Z0-9_-]{3,30}", code):
            raise forms.ValidationError("Use 3-30 letters, numbers, - or _.")
        qs = Coupon.objects.filter(code=code)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError("This code already exists.")
        return code

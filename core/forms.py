"""
Forms for every user-submitted flow.

Validation lives here rather than in views, so the same rules apply
whether a form is posted from the site or from an AJAX call.
"""

from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User

from core.models import ContactMessage, Feedback


# ---------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------

class RegisterForm(UserCreationForm):
    """Django's UserCreationForm with email required and the styling
    classes the existing register page expects.

    Passwords are hashed by Django -- nothing here stores them in plain
    text.
    """

    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={"placeholder": "Email address"}),
    )

    class Meta:
        model = User
        fields = ["username", "email", "password1", "password2"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        placeholders = {
            "username": "Choose a username",
            "password1": "Create a password",
            "password2": "Confirm password",
        }

        for name, field in self.fields.items():
            field.widget.attrs.setdefault("class", "form-control")
            if name in placeholders:
                field.widget.attrs.setdefault("placeholder", placeholders[name])

        self.fields["username"].help_text = ""
        self.fields["password2"].help_text = ""

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()

        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                "An account with this email already exists."
            )

        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data["email"]

        if commit:
            user.save()

        return user


class LoginForm(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["username"].widget.attrs.update({
            "class": "form-control", "placeholder": "Username",
        })
        self.fields["password"].widget.attrs.update({
            "class": "form-control", "placeholder": "Password",
        })


# ---------------------------------------------------------------------
# Contact and feedback
# ---------------------------------------------------------------------

class ContactForm(forms.ModelForm):
    class Meta:
        model = ContactMessage
        fields = ["name", "email", "subject", "message"]
        widgets = {
            "name": forms.TextInput(attrs={
                "class": "form-control", "placeholder": "Your name",
            }),
            "email": forms.EmailInput(attrs={
                "class": "form-control", "placeholder": "you@example.com",
            }),
            "subject": forms.TextInput(attrs={
                "class": "form-control", "placeholder": "What is this about?",
            }),
            "message": forms.Textarea(attrs={
                "class": "form-control", "rows": 5,
                "placeholder": "Tell us more...",
            }),
        }

    def clean_message(self):
        message = self.cleaned_data["message"].strip()

        if len(message) < 10:
            raise forms.ValidationError(
                "Please write at least 10 characters so we can help properly."
            )

        return message

    def clean_name(self):
        name = self.cleaned_data["name"].strip()

        if len(name) < 2:
            raise forms.ValidationError("Please enter your name.")

        return name


class FeedbackForm(forms.ModelForm):
    class Meta:
        model = Feedback
        fields = ["name", "email", "rating", "category", "comment"]
        widgets = {
            "name": forms.TextInput(attrs={
                "class": "form-control", "placeholder": "Your name (optional)",
            }),
            "email": forms.EmailInput(attrs={
                "class": "form-control", "placeholder": "Email (optional)",
            }),
            "rating": forms.Select(attrs={"class": "form-select"}),
            "category": forms.Select(attrs={"class": "form-select"}),
            "comment": forms.Textarea(attrs={
                "class": "form-control", "rows": 5,
                "placeholder": "What worked well? What should we improve?",
            }),
        }

    def clean_comment(self):
        comment = self.cleaned_data["comment"].strip()

        if len(comment) < 5:
            raise forms.ValidationError("Please tell us a little more.")

        return comment


# ---------------------------------------------------------------------
# Search / planner forms
# ---------------------------------------------------------------------

class HotelSearchForm(forms.Form):
    city = forms.ChoiceField(
        choices=[], widget=forms.Select(attrs={"class": "form-select"})
    )
    budget = forms.IntegerField(
        min_value=1,
        widget=forms.NumberInput(attrs={
            "class": "form-control", "placeholder": "e.g. 2000",
        }),
    )

    def __init__(self, *args, cities=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["city"].choices = [(c, c) for c in (cities or [])]


class RestaurantSearchForm(forms.Form):
    city = forms.ChoiceField(
        choices=[], widget=forms.Select(attrs={"class": "form-select"})
    )
    budget = forms.IntegerField(
        min_value=1,
        label="Budget for two",
        widget=forms.NumberInput(attrs={
            "class": "form-control", "placeholder": "e.g. 700",
        }),
    )

    def __init__(self, *args, cities=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["city"].choices = [(c, c) for c in (cities or [])]


class CitySearchForm(forms.Form):
    """Shared by the tourist places and emergency pages."""

    city = forms.ChoiceField(
        choices=[], widget=forms.Select(attrs={"class": "form-select"})
    )

    def __init__(self, *args, cities=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["city"].choices = [(c, c) for c in (cities or [])]


class TravelCostForm(forms.Form):
    source = forms.ChoiceField(
        choices=[], widget=forms.Select(attrs={"class": "form-select"})
    )
    destination = forms.ChoiceField(
        choices=[], widget=forms.Select(attrs={"class": "form-select"})
    )
    transport = forms.ChoiceField(
        choices=[], widget=forms.Select(attrs={"class": "form-select"})
    )

    def __init__(self, *args, cities=None, destinations=None, transports=None, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["source"].choices = [(c, c) for c in (cities or [])]
        self.fields["destination"].choices = [
            (c, c) for c in (destinations or cities or [])
        ]
        self.fields["transport"].choices = [(t, t) for t in (transports or [])]

    def clean(self):
        cleaned = super().clean()

        if cleaned.get("source") and cleaned.get("source") == cleaned.get("destination"):
            raise forms.ValidationError(
                "Source and destination cannot be the same city."
            )

        return cleaned


class TripPlannerForm(forms.Form):
    source = forms.ChoiceField(
        choices=[], widget=forms.Select(attrs={"class": "form-select"})
    )
    destination = forms.ChoiceField(
        choices=[], widget=forms.Select(attrs={"class": "form-select"})
    )
    start_date = forms.DateField(
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"})
    )
    end_date = forms.DateField(
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"})
    )
    budget = forms.IntegerField(
        min_value=1,
        widget=forms.NumberInput(attrs={
            "class": "form-control", "placeholder": "Total budget in Rs.",
        }),
    )
    people = forms.IntegerField(
        min_value=1,
        max_value=50,
        initial=1,
        widget=forms.NumberInput(attrs={"class": "form-control"}),
    )
    transport = forms.ChoiceField(
        choices=[], widget=forms.Select(attrs={"class": "form-select"})
    )

    def __init__(self, *args, cities=None, destinations=None, transports=None, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["source"].choices = [(c, c) for c in (cities or [])]
        self.fields["destination"].choices = [
            (c, c) for c in (destinations or cities or [])
        ]
        self.fields["transport"].choices = [(t, t) for t in (transports or [])]

    def clean(self):
        cleaned = super().clean()

        start = cleaned.get("start_date")
        end = cleaned.get("end_date")

        if start and end and end < start:
            raise forms.ValidationError(
                "End date cannot be earlier than the start date."
            )

        if start and end and (end - start).days > 60:
            raise forms.ValidationError(
                "Please plan a trip of 60 days or less."
            )

        if cleaned.get("source") and cleaned.get("source") == cleaned.get("destination"):
            raise forms.ValidationError(
                "Source and destination cannot be the same city."
            )

        return cleaned


class SavePlaceForm(forms.Form):
    """Used by the map's save-location endpoint."""

    name = forms.CharField(max_length=200)
    kind = forms.CharField(max_length=20, required=False)
    city = forms.CharField(max_length=100, required=False)
    address = forms.CharField(max_length=300, required=False)
    contact = forms.CharField(max_length=100, required=False)
    latitude = forms.FloatField(required=False)
    longitude = forms.FloatField(required=False)
    note = forms.CharField(required=False)

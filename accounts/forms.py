from django import forms
from django.contrib.auth.forms import UserCreationForm

from .models import User


class RegisterForm(UserCreationForm):
    """Username + password (email optional) + required 18+ confirmation."""

    is_adult = forms.BooleanField(
        label="I am 18 or older",
        error_messages={"required": "You need to confirm you are 18 or older to use this site."},
    )

    class Meta:
        model = User
        fields = ("username", "email")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].help_text = (
            "Choose a name that doesn't reveal who you are. You don't need to use your real name."
        )
        self.fields["email"].required = False
        self.fields["email"].help_text = "Optional. Leave it empty if you prefer."

    def save(self, commit=True):
        """Save the user with is_adult_confirmed set (the checkbox is required)."""
        user = super().save(commit=False)
        user.is_adult_confirmed = True
        if commit:
            user.save()
        return user


class ConsentForm(forms.Form):
    """Only the optional research box; pressing the button is the consent."""

    research_use = forms.BooleanField(
        required=False,
        label=(
            "Optional: you may use my data for research, in anonymised form "
            "(my username and email are not attached)."
        ),
    )

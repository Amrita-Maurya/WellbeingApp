from django import forms

from .models import TAG_CHOICES, CheckIn

MOOD = [(1, "😞"), (2, "🙁"), (3, "😐"), (4, "🙂"), (5, "😄")]
ENERGY = [(1, "🪫"), (2, "😴"), (3, "😐"), (4, "⚡"), (5, "🚀")]
STRESS = [(1, "😌"), (2, "🙂"), (3, "😐"), (4, "😟"), (5, "😣")]


def _scale(label, choices, low, high):
    return forms.TypedChoiceField(
        label=label,
        choices=choices,
        coerce=int,
        widget=forms.RadioSelect,
        help_text=f"1 = {low}, 5 = {high}",
        error_messages={"required": "Please pick one."},
    )


class CheckInForm(forms.ModelForm):
    mood = _scale("Mood", MOOD, "very low", "very good")
    energy = _scale("Energy", ENERGY, "drained", "full of energy")
    stress = _scale("Stress", STRESS, "calm", "very stressed")
    tags = forms.MultipleChoiceField(
        label="Anything on your mind? (optional)",
        choices=TAG_CHOICES,
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )

    class Meta:
        model = CheckIn
        fields = ["mood", "energy", "stress", "sleep_hours", "tags", "note"]
        labels = {"sleep_hours": "Hours slept last night", "note": "A note (optional)"}
        widgets = {
            "sleep_hours": forms.NumberInput(
                attrs={"step": "0.5", "min": "0", "max": "24", "inputmode": "decimal"}
            ),
            "note": forms.Textarea(attrs={"rows": 3, "maxlength": 2000}),
        }

    def clean_note(self):
        return (self.cleaned_data.get("note") or "").strip()[:2000]

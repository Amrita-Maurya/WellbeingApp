"""PHQ-9 / GAD-7 pages. Screening questionnaires, not diagnoses.

SAFETY: if PHQ-9 item 9 is above 0 the assessment is saved, then
safety.services.handle_crisis(request, "item9") sends the user to the crisis
page BEFORE any score is shown. Every view filters by request.user.
"""
from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from safety import content as safety_content
from safety.services import handle_crisis

from .instruments import (
    BAND_LABELS, INSTRUMENTS, OPTIONS, STEM, SUGGEST_SUPPORT_BANDS,
    get_instrument, score_answers,
)
from .models import Assessment

RETAKE_DAYS = 14


@login_required
def index(request):
    """Both questionnaires, retake reminders and the user's own history."""
    mine = Assessment.objects.filter(user=request.user)
    cards = []
    for kind, inst in INSTRUMENTS.items():
        last = mine.filter(kind=kind).first()
        next_date = last.created_at + timedelta(days=RETAKE_DAYS) if last else None
        cards.append({
            "inst": inst,
            "last": last,
            "next_date": next_date,
            "retake_due": bool(next_date and timezone.now() >= next_date),
        })
    history = [
        {"a": a, "label": INSTRUMENTS[a.kind].name if a.kind in INSTRUMENTS else a.kind,
         "band_label": BAND_LABELS.get(a.band, a.band)}
        for a in mine[:20]
    ]
    return render(request, "assessments/index.html", {"cards": cards, "history": history})


@login_required
def take(request, slug):
    """Show / submit one questionnaire (all items required)."""
    inst = get_instrument(slug)
    if inst is None:
        raise Http404("Unknown questionnaire")

    selected = {}
    error = None
    if request.method == "POST":
        answers = []
        for i in range(len(inst.items)):
            raw = request.POST.get(f"q{i + 1}")
            if raw in ("0", "1", "2", "3"):
                selected[i + 1] = int(raw)
                answers.append(int(raw))
        try:
            res = score_answers(inst.kind, answers)
        except ValueError:
            error = "Please answer every question. Your other answers have been kept."
        else:
            assessment = Assessment.objects.create(
                user=request.user, kind=inst.kind, answers=answers,
                total=res.total, band=res.band, item9=res.item9,
            )
            # SAFETY BRANCH: saved first, then the crisis page, before any score is shown.
            if inst.kind == "PHQ9" and res.item9 and res.item9 > 0:
                return handle_crisis(request, "item9")
            return redirect("assessments:result", pk=assessment.pk)

    items = [
        {"n": i + 1, "text": text, "selected": selected.get(i + 1)}
        for i, text in enumerate(inst.items)
    ]
    return render(request, "assessments/take.html",
                  {"inst": inst, "stem": STEM, "options": OPTIONS, "items": items, "error": error})


@login_required
def result(request, pk):
    """Result page. Only the owner can open it (filtered by user)."""
    a = get_object_or_404(Assessment, pk=pk, user=request.user)
    inst = INSTRUMENTS[a.kind]
    ctx = {
        "a": a,
        "inst": inst,
        "band_label": BAND_LABELS.get(a.band, a.band),
        "suggest_support": a.band in SUGGEST_SUPPORT_BANDS.get(a.kind, set()),
        "item9_flag": bool(a.item9),
        "helplines": safety_content.HELPLINES,
        "retake_days": RETAKE_DAYS,
    }
    return render(request, "assessments/result.html", ctx)

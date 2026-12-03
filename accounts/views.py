from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme

from .consent import has_current_consent
from .export import export_filename, export_json
from .forms import ConsentForm, RegisterForm
from .models import ConsentRecord


def home(request):
    """Landing page for visitors; placeholder 'today' page when logged in."""
    return render(request, "home.html")


def register(request):
    """Create an account (18+ box required), log the user in, go to consent."""
    if request.user.is_authenticated:
        return redirect("home")
    form = RegisterForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        return redirect("accounts:consent")
    return render(request, "accounts/register.html", {"form": form})


@login_required
def consent(request):
    """Show the consent text and record acceptance of the current version."""
    next_url = request.POST.get("next") or request.GET.get("next") or ""
    if not url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        next_url = ""

    form = ConsentForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        if not has_current_consent(request.user):
            ConsentRecord.objects.create(
                user=request.user,
                version=settings.CONSENT_VERSION,
                research_use=form.cleaned_data["research_use"],
            )
        return redirect(next_url or "home")
    return render(request, "accounts/consent.html", {"form": form, "next": next_url})


def privacy(request):
    """Plain-language privacy page. Public, so people can read it before signing up."""
    return render(request, "accounts/privacy.html")


@login_required
def my_data(request):
    """Where a user can download a copy of their data or delete their account."""
    return render(request, "accounts/my_data.html")


@login_required
def download_data(request):
    """JSON file with the logged-in user's own data. Never takes a user id."""
    response = HttpResponse(export_json(request.user), content_type="application/json")
    response["Content-Disposition"] = f'attachment; filename="{export_filename()}"'
    response["Cache-Control"] = "no-store"
    return response


@login_required
def delete_account(request):
    """Confirm (GET) and permanently delete the account and its data (POST)."""
    if request.method == "POST":
        user = request.user
        logout(request)
        with transaction.atomic():
            user.delete()  # related rows are removed by on_delete=CASCADE
        messages.success(request, "Your account and data have been deleted.")
        return redirect("home")
    return render(request, "accounts/delete.html")

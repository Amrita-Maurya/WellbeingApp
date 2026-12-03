from django.http import HttpResponse
from django.shortcuts import redirect
from django.urls import Resolver404, resolve, reverse
from django.utils.http import urlencode

from .consent import has_current_consent

# Pages a logged-in user may open without current consent. The crisis page must
# always stay reachable; the others are needed to give consent, leave or delete.
EXEMPT_VIEW_NAMES = {
    "accounts:consent",
    "accounts:logout",
    "accounts:delete",
    "accounts:data",
    "accounts:download",
    "accounts:privacy",
    "safety:crisis",
}


class ConsentRequiredMiddleware:
    """Send logged-in users without current-version consent to the consent page."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated and not self._is_exempt(request):
            if not has_current_consent(user):
                return self._redirect_to_consent(request)
        return self.get_response(request)

    @staticmethod
    def _is_exempt(request):
        try:
            return resolve(request.path_info).view_name in EXEMPT_VIEW_NAMES
        except Resolver404:
            return True  # let Django render its normal 404

    @staticmethod
    def _redirect_to_consent(request):
        url = reverse("accounts:consent")
        if request.method == "GET" and not request.headers.get("HX-Request"):
            url += "?" + urlencode({"next": request.get_full_path()})
        if request.headers.get("HX-Request"):
            # HTMX would swap the consent page into a fragment; ask it to navigate.
            return HttpResponse(headers={"HX-Redirect": url})
        return redirect(url)

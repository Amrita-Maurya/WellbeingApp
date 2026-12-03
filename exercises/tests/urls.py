"""URL config used by the view tests ONLY when the project URLs do not include
``exercises`` yet. Once Person A's project urls.py has
``path("exercises/", include("exercises.urls"))`` the tests use that instead.
The stubs below just stop other apps' templates from failing on missing names.
"""

from django.http import HttpResponse
from django.urls import include, path


def _stub(request):
    return HttpResponse("stub")


urlpatterns = [
    path("exercises/", include("exercises.urls")),
    path("", _stub, name="home"),
    path("login/", _stub, name="login"),
    path("crisis/", include(([path("", _stub, name="crisis")], "safety"))),
]

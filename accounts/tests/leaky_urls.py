"""URLconf used only by the isolation test to prove the guard catches a leak."""
from django.http import HttpResponse
from django.urls import path

from tracking.models import CheckIn


def leaky(request, pk):  # BAD on purpose: no user filter
    return HttpResponse(CheckIn.objects.get(pk=pk).note)


def safe(request, pk):
    obj = CheckIn.objects.filter(pk=pk, user=request.user).first()
    return HttpResponse(obj.note if obj else "", status=200 if obj else 404)


urlpatterns = [
    path("leaky/<int:pk>/", leaky),
    path("safe/<int:pk>/", safe),
]

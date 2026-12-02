"""Root URL configuration.

Each app owns its own urls.py; they are mounted here once so teammates
don't edit this file. safety is mounted at the root so /crisis/ exists.
"""
from django.contrib import admin
from django.urls import include, path

from accounts.views import home

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", home, name="home"),
    path("", include("accounts.urls")),
    path("", include("safety.urls")),
    path("tracking/", include("tracking.urls")),
    path("assessments/", include("assessments.urls")),
    path("exercises/", include("exercises.urls")),
    path("research/", include("research.urls")),
]

"""URL routes for the assessments app (mounted at /assessments/)."""
from django.urls import path

from . import views

app_name = "assessments"

urlpatterns = [
    path("", views.index, name="index"),
    path("result/<int:pk>/", views.result, name="result"),
    path("<slug:slug>/", views.take, name="take"),
]

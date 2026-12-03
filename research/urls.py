"""URL routes for the research app (mounted at /research/). Staff only."""
from django.urls import path

from . import views

app_name = "research"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("export/", views.export_index, name="export"),
    path("export/<slug:dataset>.csv", views.export_csv, name="export_csv"),
]

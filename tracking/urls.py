from django.urls import path

from . import views

app_name = "tracking"

urlpatterns = [
    path("check-in/", views.check_in, name="check_in"),
    path("dashboard/", views.dashboard, name="dashboard"),
]

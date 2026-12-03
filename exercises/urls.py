"""URLs for the exercises app.

Include once in the project URLs (Person A's file, not edited here):

    path("exercises/", include("exercises.urls")),

Link to an exercise with:  {% url 'exercises:detail' slug %}
"""

from django.urls import path

from . import views

app_name = "exercises"

urlpatterns = [
    path("done/", views.done, name="done"),
    path("<slug:slug>/", views.exercise_detail, name="detail"),
]

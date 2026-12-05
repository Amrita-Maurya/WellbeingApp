"""URLs for the exercises app.

Include once in the project URLs (Person A's file, not edited here):

    path("exercises/", include("exercises.urls")),

Link to the library with:  {% url 'exercises:index' %}
Link to the practice page with:  {% url 'exercises:practice' %}
Link to an exercise with:  {% url 'exercises:detail' slug %}
"""

from django.urls import path

from . import views

app_name = "exercises"

urlpatterns = [
    path("", views.index, name="index"),
    path("done/", views.done, name="done"),
    path("practice/", views.practice, name="practice"),
    path("<slug:slug>/", views.exercise_detail, name="detail"),
]

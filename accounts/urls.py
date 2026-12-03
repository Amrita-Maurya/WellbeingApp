from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("register/", views.register, name="register"),
    path(
        "login/",
        auth_views.LoginView.as_view(
            template_name="accounts/login.html", redirect_authenticated_user=True
        ),
        name="login",
    ),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("consent/", views.consent, name="consent"),
    path("account/data/", views.my_data, name="data"),
    path("account/download/", views.download_data, name="download"),
    path("account/delete/", views.delete_account, name="delete"),
    path("privacy/", views.privacy, name="privacy"),
]

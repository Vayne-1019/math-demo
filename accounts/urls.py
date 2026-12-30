from django.urls import path

from . import views

urlpatterns = [
    path("login", views.login_page),
    path("login/demo", views.demo_switch),
    path("logout", views.logout_page),
    path("account/password", views.change_password_page),
    path("api/auth/login", views.LoginView.as_view()),
    path("api/auth/logout", views.LogoutView.as_view()),
    path("api/auth/me", views.MeView.as_view()),
]

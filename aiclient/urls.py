from django.urls import path

from . import views

urlpatterns = [
    path("api/problems/<str:problem_id>/chat", views.problem_chat),
    path("api/health/ai", views.health_ai),
    path("api/admin/usage", views.admin_usage),
    path("admin/usage", views.admin_usage_page),
]

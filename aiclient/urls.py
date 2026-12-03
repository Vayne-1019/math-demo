from django.urls import path

from . import reading, views

urlpatterns = [
    path("api/problems/<str:problem_id>/chat", views.problem_chat),
    path("api/problems/<str:problem_id>/read", reading.problem_read),
    path("api/problems/<str:problem_id>/split", reading.problem_split),
    path("api/problems/<str:problem_id>/assist", reading.problem_assist),
    path("api/health/ai", views.health_ai),
    path("api/admin/usage", views.admin_usage),
    path("admin/usage", views.admin_usage_page),
]

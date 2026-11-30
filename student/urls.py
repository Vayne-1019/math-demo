from django.urls import path

from . import views
from .fake_api import fake_api_enabled, fake_urlpatterns

urlpatterns = [
    path("student/problems", views.problems_page, name="student-problems"),
    path("student/problems/new", views.problem_new_page, name="student-problem-new"),
    path("student/problems/<str:problem_id>", views.problem_detail_page, name="student-problem-detail"),
    path("student/history", views.history_page, name="student-history"),
]

# 假 API：只在 DEBUG 且 B2_FAKE_API=1 時掛載；整合時主幹移除
if fake_api_enabled():
    urlpatterns += fake_urlpatterns()

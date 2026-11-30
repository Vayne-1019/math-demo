from django.urls import path
from django.views.generic import RedirectView

from . import uploads, views

urlpatterns = [
    path("student", RedirectView.as_view(url="/student/problems")),
    path("student/", RedirectView.as_view(url="/student/problems")),
    path("student/problems", views.problems_page, name="student-problems"),
    path("student/problems/new", views.problem_new_page, name="student-problem-new"),
    path("student/problems/<str:problem_id>", views.problem_detail_page, name="student-problem-detail"),
    path("student/history", views.history_page, name="student-history"),
    path("api/uploads", uploads.upload),
    path("api/attachments/<str:attachment_id>", uploads.view_attachment),
]

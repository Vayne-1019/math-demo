from django.urls import path
from django.views.generic import RedirectView

from . import api, views

urlpatterns = [
    path("teacher/", RedirectView.as_view(url="/teacher")),
    path("teacher", views.teacher_home, name="teacher-home"),
    path("teacher/classes/<str:class_id>/panel", views.class_panel, name="teacher-panel"),
    path("teacher/classes/<str:class_id>/usage", views.class_usage, name="teacher-usage"),
    path("teacher/students/<str:student_id>/chats", views.student_chats, name="teacher-student-chats"),
    path("teacher/costs", views.teacher_costs, name="teacher-costs"),
    path("teacher/students/<str:student_id>/scopes", views.set_scopes, name="teacher-set-scopes"),
    path("teacher/reviews/submit", views.review_submit, name="teacher-review-submit"),
    path("api/teacher/classes", api.ClassesView.as_view()),
    path("api/teacher/classes/<str:class_id>/summary", api.SummaryView.as_view()),
    path("api/teacher/reviews/pending", api.PendingView.as_view()),
    path("api/teacher/reviews", api.ReviewView.as_view()),
    path("api/teacher/students/<str:student_id>/parent-summary.pdf", api.ParentPdfView.as_view()),
]

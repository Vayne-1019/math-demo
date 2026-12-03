from django.urls import path

from . import views

urlpatterns = [
    path("api/problems", views.problems),
    path("api/problems/<str:problem_id>/check-question", views.check_question),
    path("api/problems/<str:problem_id>/understood", views.understood),
    path("api/problems/<str:problem_id>/delete", views.delete_problem),
    path("api/check-attempts", views.check_attempts),
    path("api/check-attempts/by-submission/<uuid:submission_id>", views.by_submission),
    path("api/me/history", views.my_history),
]

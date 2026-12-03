from django.urls import path
from django.views.generic import RedirectView

from . import card_views, unit_note_views, uploads, views

urlpatterns = [
    path("student", RedirectView.as_view(url="/student/problems")),
    path("student/", RedirectView.as_view(url="/student/problems")),
    path("student/problems", views.problems_page, name="student-problems"),
    path("student/problems/new", views.problem_new_page, name="student-problem-new"),
    path("student/problems/<str:problem_id>", views.problem_detail_page, name="student-problem-detail"),
    path("student/history", views.history_page, name="student-history"),
    path("api/uploads", uploads.upload),
    path("api/me/study-cards", card_views.generate_card),
    path("student/cards", card_views.my_cards_page, name="student-cards"),
    path("student/unit-notes", unit_note_views.unit_notes_index, name="student-unit-notes"),
    path("student/unit-notes/<str:unit_id>", unit_note_views.unit_note_page, name="student-unit-note"),
    path("cards/<str:card_id>", card_views.card_page, name="study-card"),
    path("api/attachments/<str:attachment_id>", uploads.view_attachment),
]

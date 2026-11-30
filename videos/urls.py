from django.urls import path

from . import views

urlpatterns = [
    path("api/me/video-recommendations", views.recommendations),
    path("admin/videos", views.admin_videos),
    path("admin/videos/import", views.admin_videos_import),
    path("admin/videos/<str:video_id>", views.admin_video_update),
]

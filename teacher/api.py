"""B3 教師端 API（DRF APIView）。權限一律走 core.auth，資料歸屬在後端檢查。"""
from django.http import HttpResponse
from rest_framework.response import Response
from rest_framework.views import APIView

from core.auth import auth
from core.auth_api import ApiException
from core.models import ClassStudent, ClassTeacher, User
from core.schemas.api import ReviewReq

from . import services

ROLES = ["TEACHER", "ADMIN"]


def _teacher(request):
    return auth.require_role(request, ROLES)


def visible_student_ids(user) -> list[str]:
    qs = ClassStudent.objects.all()
    if user.role != "ADMIN":
        qs = qs.filter(klass_id__in=ClassTeacher.objects.filter(teacher_id=user.id).values("klass_id"))
    return list(qs.values_list("student_id", flat=True).distinct())


class ClassesView(APIView):
    def get(self, request):
        user = _teacher(request)
        return Response({"classes": services.list_classes(user.id, user.role == "ADMIN")})


class SummaryView(APIView):
    def get(self, request, class_id):
        user = _teacher(request)
        auth.assert_can_access_class(user, class_id)
        return Response(services.class_summary(class_id))


class PendingView(APIView):
    def get(self, request):
        user = _teacher(request)
        return Response(services.pending_reviews(visible_student_ids(user)))


class ReviewView(APIView):
    def post(self, request):
        user = _teacher(request)
        req = ReviewReq.model_validate(request.data)
        result = services.apply_review(user.id, req, lambda sid: auth.assert_can_access_student(user, sid))
        return Response(result)


class ParentPdfView(APIView):
    def get(self, request, student_id):
        user = _teacher(request)
        auth.assert_can_access_student(user, student_id)  # 先查權限，再查是否存在
        if not User.objects.filter(id=student_id, role="STUDENT").exists():
            raise ApiException("NOT_FOUND", "找不到資料")
        resp = HttpResponse(services.render_parent_pdf(student_id), content_type="application/pdf")
        resp["Content-Disposition"] = 'inline; filename="parent-summary.pdf"'
        return resp

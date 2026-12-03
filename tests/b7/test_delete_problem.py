"""學生刪除自己的錯題。"""
from core.models import AiConversation, AiMessage, Attachment, Problem, User

from .test_guided_flow import photo_prob, post  # noqa: F401


def test_owner_can_delete_with_files_and_chat(client_as, photo_prob):  # noqa: F811
    c = client_as("student-a")
    post(c, f"/api/problems/{photo_prob.id}/chat", {"message": "請給我提示", "action": "HINT"})
    r = post(c, f"/api/problems/{photo_prob.id}/delete")
    assert r.status_code == 200
    assert not Problem.objects.filter(id=photo_prob.id).exists()
    assert not Attachment.objects.filter(problem_id=photo_prob.id).exists()
    assert not AiConversation.objects.filter(problem_id=photo_prob.id).exists()


def test_after_check_attempt(client_as, photo_prob):  # noqa: F811
    import uuid

    c = client_as("student-a")
    cq = post(c, f"/api/problems/{photo_prob.id}/check-question").json()
    post(c, "/api/check-attempts", {"checkQuestionId": cq["checkQuestionId"], "answer": "3",
                                    "reasoning": "先算括號再相加", "submissionId": str(uuid.uuid4())})
    assert post(c, f"/api/problems/{photo_prob.id}/delete").status_code == 200
    assert not Problem.objects.filter(id=photo_prob.id).exists()


def test_others_cannot_delete(client_as, photo_prob):  # noqa: F811
    assert post(client_as("student-b"), f"/api/problems/{photo_prob.id}/delete").status_code == 403
    assert post(client_as("teacher-1"), f"/api/problems/{photo_prob.id}/delete").status_code == 403
    assert Problem.objects.filter(id=photo_prob.id).exists()

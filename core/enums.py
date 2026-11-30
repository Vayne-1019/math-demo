"""列舉值（主幹維護，分支不得修改）。對應 v2 src/contracts/enums.ts。"""
from django.db import models


class Role(models.TextChoices):
    STUDENT = "STUDENT", "學生"
    TEACHER = "TEACHER", "教師"
    ADMIN = "ADMIN", "管理者"


class ProblemStatus(models.TextChoices):
    OPEN = "OPEN", "尚未檢核通過"
    PASSED_ONCE = "PASSED_ONCE", "至少一次檢核通過"  # 不等於永久掌握
    PENDING_REVIEW = "PENDING_REVIEW", "待覆核"


class CheckResult(models.TextChoices):
    PASSED = "PASSED", "通過"
    FAILED = "FAILED", "未通過"
    UNDETERMINED = "UNDETERMINED", "無法判定"
    PENDING_REVIEW = "PENDING_REVIEW", "待覆核"


class AssistLevel(models.TextChoices):
    INDEPENDENT = "INDEPENDENT", "獨立完成"
    AFTER_HINT = "AFTER_HINT", "提示後"
    AFTER_SOLUTION = "AFTER_SOLUTION", "看詳解後"


class AiVerdict(models.TextChoices):
    SOUND = "SOUND", "理由合理"
    FLAWED = "FLAWED", "理由有誤"
    UNCLEAR = "UNCLEAR", "看不出來"
    AI_ERROR = "AI_ERROR", "AI 呼叫失敗"


class SaveStatus(models.TextChoices):
    PENDING = "PENDING", "保存中"
    SAVED = "SAVED", "已保存"
    FAILED = "FAILED", "尚未保存"


class ReviewStatus(models.TextChoices):
    UNREVIEWED = "UNREVIEWED", "未覆核"
    REVIEWED = "REVIEWED", "已覆核"


class AiMode(models.TextChoices):
    REAL = "real", "真實串接"
    MOCK = "mock", "模擬模式"


# 前端統一使用的中文顯示名稱（等同 v2 LABELS）。Django 也可直接用 get_xxx_display()。
LABELS = {
    "CheckResult": dict(CheckResult.choices),
    "AssistLevel": dict(AssistLevel.choices),
    "SaveStatus": dict(SaveStatus.choices),
}

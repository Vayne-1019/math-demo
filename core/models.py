"""資料庫結構（主幹維護，分支不得修改）。對應 v2 prisma/schema.prisma，欄位與意義一對一保留。

命名：Python 用 snake_case；API JSON 輸出仍用 v2 的 camelCase（由 core/schemas 負責轉換）。
主鍵：v2 的 cuid 改為 32 碼隨機十六進位字串（new_id）；Unit、ErrorTag 沿用人類可讀 id（如 "7A-1-1"）；
Class 允許 seed 指定 id（如 "class-7a"）。
"""
import uuid

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models

from .enums import (
    AiVerdict,
    AssistLevel,
    CheckResult,
    ProblemStatus,
    ReviewStatus,
    Role,
    SaveStatus,
)


def new_id() -> str:
    return uuid.uuid4().hex


class IdField(models.CharField):
    """統一的字串主鍵欄位。"""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("max_length", 40)
        kwargs.setdefault("primary_key", True)
        kwargs.setdefault("default", new_id)
        kwargs.setdefault("editable", False)
        super().__init__(*args, **kwargs)


# ---------- 身分 ----------
class UserManager(BaseUserManager):
    def create_user(self, login_id, password, display_name, role, is_demo=True):
        user = self.model(login_id=login_id, display_name=display_name, role=role, is_demo=is_demo)
        user.set_password(password)  # Django 內建雜湊（argon2 優先，見 settings.PASSWORD_HASHERS）
        user.save(using=self._db)
        return user


class User(AbstractBaseUser):
    """settings.AUTH_USER_MODEL = "core.User"。不使用 Django admin 的 is_staff/superuser。"""

    id = IdField()
    login_id = models.CharField(max_length=64, unique=True)  # 測試帳號，例如 student-a
    # password 欄位由 AbstractBaseUser 提供（存雜湊，對應 v2 passwordHash）
    display_name = models.CharField(max_length=100)
    role = models.CharField(max_length=16, choices=Role.choices)
    is_demo = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    # 學生用哪套教材（老師端設定）：TW 部定課本、G7 康橋 G7、G8 康橋 G8。決定單元選單與自動歸單元的範圍。
    curriculum = models.CharField(max_length=8, default="TW",
                                  choices=[("TW", "部定課本"), ("G7", "康橋 G7"), ("G8", "康橋 G8")])

    USERNAME_FIELD = "login_id"
    REQUIRED_FIELDS = ["display_name", "role"]
    objects = UserManager()


class AuthSession(models.Model):
    """登入權杖。id = 隨機權杖的 SHA-256 雜湊；資料庫不存原始權杖。（v2 Session）"""

    id = models.CharField(max_length=64, primary_key=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="auth_sessions")
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)


class Class(models.Model):
    id = IdField()
    name = models.CharField(max_length=100)
    students = models.ManyToManyField(User, through="ClassStudent", related_name="student_classes")
    teachers = models.ManyToManyField(User, through="ClassTeacher", related_name="teacher_classes")


class ClassStudent(models.Model):
    klass = models.ForeignKey(Class, on_delete=models.CASCADE, db_column="class_id")
    student = models.ForeignKey(User, on_delete=models.CASCADE)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["klass", "student"], name="uniq_class_student")]


class ClassTeacher(models.Model):
    klass = models.ForeignKey(Class, on_delete=models.CASCADE, db_column="class_id")
    teacher = models.ForeignKey(User, on_delete=models.CASCADE)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["klass", "teacher"], name="uniq_class_teacher")]


# ---------- 教材 ----------
class Unit(models.Model):
    id = models.CharField(max_length=20, primary_key=True)  # 例如 "7A-1-1"
    volume = models.CharField(max_length=20)  # 冊
    chapter = models.CharField(max_length=50)  # 章
    section = models.CharField(max_length=20)  # 節
    title = models.CharField(max_length=100)  # 單元名稱


class ErrorTag(models.Model):
    id = models.CharField(max_length=40, primary_key=True)  # 例如 "SIGN_RULE"
    version = models.CharField(max_length=20)  # 例如 "v0.1-draft"
    label = models.CharField(max_length=50)
    description = models.TextField()
    is_draft = models.BooleanField(default=True)  # 展示草案


class UnitVideo(models.Model):
    id = IdField()
    unit = models.ForeignKey(Unit, on_delete=models.PROTECT, related_name="videos")
    title = models.CharField(max_length=200)
    url = models.URLField()  # 只接受 youtube.com / youtu.be（B6 驗證）
    is_demo = models.BooleanField(default=True)  # 示範連結


# ---------- 錯題 ----------
class Attachment(models.Model):
    id = IdField()
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="attachments")
    storage_key = models.CharField(max_length=255)  # 非公開儲存位置
    mime_type = models.CharField(max_length=100)
    size_bytes = models.IntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    original_name = models.CharField(max_length=255, blank=True, default="")  # 學生上傳時的檔名（只顯示用）
    # 檔案內容直接存資料庫（Render 免費版的磁碟會被清掉）；舊資料可能仍在 storage_key 指的檔案
    data = models.BinaryField(null=True, blank=True, editable=False)
    # 一題可掛多個附件；上傳後、送出問題前為 null
    problem = models.ForeignKey("Problem", null=True, blank=True, on_delete=models.CASCADE, related_name="files")


class Problem(models.Model):
    id = IdField()
    student = models.ForeignKey(User, on_delete=models.PROTECT, related_name="problems")
    question_text = models.TextField()
    attachment = models.ForeignKey(Attachment, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")  # 舊欄位：單一附件；新版用 Attachment.problem（可多個）
    original_answer = models.CharField(max_length=200, null=True, blank=True)  # 學生原題作答
    description = models.TextField(null=True, blank=True)  # 問題闡述：學生自己說卡在哪、怎麼想
    confirmed_ocr_text = models.TextField(null=True, blank=True)  # 學生確認過的辨識內容
    unit = models.ForeignKey(Unit, null=True, blank=True, on_delete=models.PROTECT, related_name="problems")  # null = 單元待確認
    tag_ids = models.JSONField(default=list, blank=True)  # list[str]；空 = 錯因待判定。T10：原 ArrayField，為相容 SQLite 改 JSONField
    tag_version = models.CharField(max_length=20)
    error_evidence = models.TextField(null=True, blank=True)  # 錯誤證據；無作答過程時為 null
    status = models.CharField(max_length=20, choices=ProblemStatus.choices, default=ProblemStatus.OPEN)
    review_status = models.CharField(max_length=20, choices=ReviewStatus.choices, default=ReviewStatus.UNREVIEWED)
    self_understood_at = models.DateTimeField(null=True, blank=True)  # D14：null = 未標記
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=["student", "unit"])]


class SelfMarkLog(models.Model):
    """D14：標記／取消標記的完整紀錄。"""

    id = IdField()
    problem = models.ForeignKey(Problem, on_delete=models.CASCADE, related_name="self_mark_logs")
    action = models.CharField(max_length=10, choices=[("MARK", "MARK"), ("UNMARK", "UNMARK")])
    created_at = models.DateTimeField(auto_now_add=True)


class AssistEvent(models.Model):
    id = IdField()
    problem = models.ForeignKey(Problem, on_delete=models.CASCADE, related_name="assist_events")
    kind = models.CharField(max_length=20, choices=AssistLevel.choices)  # 只記 AFTER_HINT / AFTER_SOLUTION
    stuck_step = models.CharField(max_length=100, null=True, blank=True)  # 「卡在第幾步」
    created_at = models.DateTimeField(auto_now_add=True)


# ---------- 檢核 ----------
class CheckQuestion(models.Model):
    id = IdField()
    problem = models.ForeignKey(Problem, on_delete=models.CASCADE, related_name="check_questions")
    question_text = models.TextField()  # 前端可見
    correct_answer = models.CharField(max_length=20)  # 只存後端，API 不得回傳給學生
    wrong_answers = models.JSONField(default=list)  # [{answer, tagId, explanation}]，只存後端
    unit = models.ForeignKey(Unit, null=True, blank=True, on_delete=models.PROTECT)
    source = models.CharField(max_length=20)  # "maiagent" | "mock"
    created_at = models.DateTimeField(auto_now_add=True)


class CheckAttempt(models.Model):
    id = IdField()
    problem = models.ForeignKey(Problem, on_delete=models.CASCADE, related_name="attempts")
    check_question = models.ForeignKey(CheckQuestion, on_delete=models.PROTECT, related_name="attempts")
    submission_id = models.UUIDField(unique=True)  # 前端產生，防重複（唯一索引）
    payload_hash = models.CharField(max_length=64)  # 同 submission_id 不同內容 → 衝突
    student_answer = models.CharField(max_length=20)
    student_reasoning = models.CharField(max_length=200)
    answer_correct = models.BooleanField(null=True)
    ai_verdict = models.CharField(max_length=20, choices=AiVerdict.choices)
    ai_feedback = models.TextField(null=True, blank=True)
    matched_wrong_tag = models.CharField(max_length=40, null=True, blank=True)
    result = models.CharField(max_length=20, choices=CheckResult.choices)
    assist_level = models.CharField(max_length=20, choices=AssistLevel.choices)
    basis = models.TextField()  # 判定依據（人類可讀）
    save_status = models.CharField(max_length=10, choices=SaveStatus.choices, default=SaveStatus.SAVED)
    created_at = models.DateTimeField(auto_now_add=True)


class ReviewLog(models.Model):
    id = IdField()
    teacher = models.ForeignKey(User, on_delete=models.PROTECT, related_name="review_logs")
    problem = models.ForeignKey(Problem, null=True, blank=True, on_delete=models.CASCADE, related_name="review_logs")
    attempt = models.ForeignKey(CheckAttempt, null=True, blank=True, on_delete=models.CASCADE, related_name="review_logs")
    field = models.CharField(max_length=20)  # "unitId" | "tagIds" | "result"
    before = models.JSONField()
    after = models.JSONField()
    note = models.CharField(max_length=200, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


# ---------- AI ----------
class AiConversation(models.Model):
    """每位學生每道錯題一個；不得跨學生共用。"""

    id = IdField()
    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name="conversations")
    problem = models.ForeignKey(Problem, null=True, blank=True, on_delete=models.CASCADE)
    maiagent_conversation_id = models.CharField(max_length=100, null=True, blank=True)  # 平台回傳的 conversationId
    mode = models.CharField(max_length=10)  # "real" | "mock"
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["student"])]


class AiMessage(models.Model):
    """Claude 模式的對話紀錄（Claude API 不記上下文，要自己保存並每次帶上）。一律以學生＋thread_key 查詢，不跨學生。"""

    id = IdField()
    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name="ai_messages")
    thread_key = models.CharField(max_length=64)
    role = models.CharField(max_length=10)  # "user" | "assistant"
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["student", "thread_key", "created_at"])]


class StudentQuestion(models.Model):
    """學生每次問 AI 的紀錄（老師端「學生提問與使用狀況」用）。只存學生寫的內容，不存 AI 回覆。
    AI 成功回覆後才寫入，所以被上限擋下或失敗的不算一次使用。"""

    id = IdField()
    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name="questions")
    problem = models.ForeignKey(Problem, null=True, blank=True, on_delete=models.CASCADE, related_name="questions")
    action = models.CharField(max_length=20)  # ASK | HINT | SOLUTION | FOLLOW_UP
    stuck_step = models.CharField(max_length=100, null=True, blank=True)  # 學生選的「我卡在…」
    message = models.CharField(max_length=1000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["student", "created_at"])]


class StudyCard(models.Model):
    """AI 客製化重點卡：每個學生、每個單元只保留最新一張（重新產生會覆蓋）。
    data 是驗證、截斷過的結構化 JSON（見 student/cards.py），由我們的模板排版，不存 AI 產生的 HTML。"""

    id = IdField()
    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name="study_cards")
    unit = models.ForeignKey(Unit, null=True, blank=True, on_delete=models.SET_NULL)
    data = models.JSONField()
    source = models.CharField(max_length=20)  # "claude" | "mock" | "seed"
    model = models.CharField(max_length=100, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["student", "unit"], name="uniq_card_student_unit")]


class UsageLog(models.Model):
    id = IdField()
    user = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL)
    purpose = models.CharField(max_length=30)  # "chat" | "generate_check" | "evaluate_reasoning"
    mode = models.CharField(max_length=10)  # "real" | "mock"
    latency_ms = models.IntegerField(null=True)
    input_tokens = models.IntegerField(null=True)  # null = 未取得（不可填 0）
    output_tokens = models.IntegerField(null=True)
    credits_used = models.FloatField(null=True)
    model = models.CharField(max_length=100, null=True, blank=True)
    ok = models.BooleanField()
    error_code = models.CharField(max_length=50, null=True, blank=True)
    error_detail = models.CharField(max_length=300, null=True, blank=True)  # 錯誤細節（例如 usage limits），不含金鑰
    created_at = models.DateTimeField(auto_now_add=True)


class Notification(models.Model):
    """預留：第三版 LINE 重點摘要（D10）。"""

    id = IdField()
    student = models.ForeignKey(User, on_delete=models.CASCADE)
    channel = models.CharField(max_length=20)  # "line"（未來）
    kind = models.CharField(max_length=30)  # "weekly_digest"
    payload = models.JSONField()
    status = models.CharField(max_length=20)  # "planned" | "sent" | "failed"
    created_at = models.DateTimeField(auto_now_add=True)

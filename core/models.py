# core/models.py
from django.db import models
from django.conf import settings
from django.utils import timezone

# ─────────────────────────────────────────────────────────
# 공통 상수(choices)
CALENDAR_CHOICES = (("SOLAR", "SOLAR"), ("LUNAR", "LUNAR"))
TARGET_CHOICES   = (("SELF", "본인"), ("OTHER", "타인"))  # ← 라벨 가독성 개선
ROLE_CHOICES     = (("system", "system"), ("user", "user"), ("assistant", "assistant"))
SESSION_STATUS   = (("OPEN", "OPEN"), ("ENDED", "ENDED"), ("CANCELLED", "CANCELLED"))
EMAIL_STATUS     = (("QUEUED", "QUEUED"), ("SENT", "SENT"), ("FAILED", "FAILED"))

# ─────────────────────────────────────────────────────────
# Managers (읽기 편의)
class CategoryManager(models.Manager):
    def active(self):
        return self.get_queryset().filter(is_active=True).order_by("sort_order", "id")

class ConversationSessionManager(models.Manager):
    def open(self, user_id=None):
        qs = self.get_queryset().filter(status="OPEN")
        return qs.filter(user_id=user_id) if user_id is not None else qs

class EmailQueueManager(models.Manager):
    def due(self, now):
        return self.get_queryset().filter(status="QUEUED").filter(send_at__lte=now)

# ─────────────────────────────────────────────────────────
class Category(models.Model):
    id = models.AutoField(primary_key=True)
    key = models.CharField(max_length=30, unique=True, db_column="key")
    label = models.CharField(max_length=50)
    sort_order = models.SmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    ui_meta = models.JSONField(null=True, blank=True)

    objects = CategoryManager()

    class Meta:
        db_table = "category"
        managed = False
        ordering = ("sort_order", "id")
        indexes = [
            models.Index(fields=["is_active", "sort_order"]),
        ]

    def __str__(self):
        return f"{self.label}({self.key})"

# ─────────────────────────────────────────────────────────
class SajuReading(models.Model):
    """
    ⚠️ managed=False: 실제 컬럼 추가/변경은 마이그레이션이 아닌 DB에서 직접 처리.
       - elements_ratio / ten_gods_ratio / raw_result / computed_at 는 '가상 프로퍼티'
       - set_analysis(...) 헬퍼로 calc_json과 summary_text 등을 한번에 업데이트
       - to_prompt_dict()로 챗 컨텍스트에 투입할 페이로드 생성
    """
    id = models.BigAutoField(primary_key=True)
    user_id = models.IntegerField()  # FK 정수 매핑(원본 보존)

    # ← 길이 문제로 에러가 났던 필드. DB 컬럼도 VARCHAR(6) 이상으로 늘려야 함.
    target_type = models.CharField(
        max_length=6,                # SELF(4), OTHER(5) 커버. 여유분 포함.
        choices=TARGET_CHOICES,
        default="SELF",
    )

    calendar_type = models.CharField(max_length=5, choices=CALENDAR_CHOICES)
    birth_date_input = models.DateField()
    birth_time_input = models.TimeField(null=True, blank=True)

    # 분석/요약 저장 영역
    calc_json = models.JSONField(null=True, blank=True)   # ← ratios/원문/타임스탬프 등 저장
    summary_text = models.TextField(null=True, blank=True)
    full_text = models.TextField(null=True, blank=True)
    model_version = models.CharField(max_length=50, null=True, blank=True)

    created_at = models.DateTimeField()

    class Meta:
        db_table = "saju_reading"
        managed = False
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=["user_id", "created_at"]),
        ]

    def __str__(self):
        return f"SajuReading#{self.id} user={self.user_id} {self.calendar_type}"

    # ── 분석결과 접근 편의 프로퍼티(DB 컬럼 아님) ──────────────────
    @property
    def elements_ratio(self):
        """오행 비율 예: {'목':25,'화':25,'토':37.5,'금':12.5,'수':0}"""
        return (self.calc_json or {}).get("elements_ratio")

    @property
    def ten_gods_ratio(self):
        """십성 비율 예: {'비견':30,'식신':20,...}"""
        return (self.calc_json or {}).get("ten_gods_ratio")

    @property
    def raw_result(self):
        """API 원문/중간산출물 등"""
        return (self.calc_json or {}).get("raw")

    @property
    def computed_at(self):
        """분석 수행 시각(ISO 문자열로 calc_json에 저장)"""
        return (self.calc_json or {}).get("computed_at")

    # ── 저장 헬퍼: 분석 결과를 calc_json/요약 등에 반영 ───────────
    def set_analysis(
        self,
        *,
        elements_ratio=None,
        ten_gods_ratio=None,
        summary_text=None,
        raw_result=None,
        model_version=None,
        save=True,
    ):
        payload = dict(self.calc_json or {})
        if elements_ratio is not None:
            payload["elements_ratio"] = elements_ratio
        if ten_gods_ratio is not None:
            payload["ten_gods_ratio"] = ten_gods_ratio
        if raw_result is not None:
            payload["raw"] = raw_result
        payload["computed_at"] = timezone.now().isoformat(timespec="seconds")

        self.calc_json = payload
        if summary_text is not None:
            self.summary_text = summary_text
        if model_version is not None:
            self.model_version = model_version

        if save:
            self.save(update_fields=["calc_json", "summary_text", "model_version"])

    # ── 챗봇 컨텍스트 투입용 최소 스키마 ─────────────────────────
    def to_prompt_dict(self):
        # birth_time_input: TimeField → "HH:MM"
        bt = None
        if self.birth_time_input:
            bt = self.birth_time_input.strftime("%H:%M")
        return {
            "id": self.id,
            "target_type": self.target_type,
            "calendar_type": self.calendar_type,
            "birth_date": self.birth_date_input.isoformat() if self.birth_date_input else None,
            "birth_time": bt,
            "elements": self.elements_ratio,
            "ten_gods": self.ten_gods_ratio,
            "summary": self.summary_text,
        }

# ─────────────────────────────────────────────────────────
class ConversationSession(models.Model):
    id = models.CharField(primary_key=True, max_length=36)
    user_id = models.IntegerField()
    category_id = models.IntegerField()
    reading_id = models.BigIntegerField()
    status = models.CharField(max_length=10, default="OPEN", choices=SESSION_STATUS)
    email_opt_in = models.BooleanField(default=False)
    email_sent_at = models.DateTimeField(null=True, blank=True)
    started_at = models.DateTimeField()
    ended_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField()

    objects = ConversationSessionManager()

    class Meta:
        db_table = "conversation_session"
        managed = False
        ordering = ("-started_at",)
        indexes = [
            models.Index(fields=["user_id", "status"]),
            models.Index(fields=["category_id", "started_at"]),
            models.Index(fields=["reading_id"]),
        ]

    def __str__(self):
        return f"Session({self.id}) status={self.status}"

    # 관계 편의 프로퍼티(실 FK 대신 가볍게 조회)
    @property
    def category(self):
        return Category.objects.filter(id=self.category_id).first()

    @property
    def reading(self):
        return SajuReading.objects.filter(id=self.reading_id).first()

# ─────────────────────────────────────────────────────────
class ConversationMessage(models.Model):
    id = models.BigAutoField(primary_key=True)
    session_id = models.CharField(max_length=36)
    role = models.CharField(max_length=10, choices=ROLE_CHOICES)
    content = models.TextField()
    model = models.CharField(max_length=50, null=True, blank=True)
    tokens_input = models.IntegerField(null=True, blank=True)
    tokens_output = models.IntegerField(null=True, blank=True)
    created_at = models.DateTimeField()
    is_deleted = models.BooleanField(default=False)

    class Meta:
        db_table = "conversation_message"
        managed = False
        ordering = ("created_at", "id")
        indexes = [
            models.Index(fields=["session_id", "created_at"]),
            models.Index(fields=["role"]),
        ]

    def __str__(self):
        return f"Msg#{self.id} ({self.role})"

# ─────────────────────────────────────────────────────────
class EmailQueue(models.Model):
    id = models.BigAutoField(primary_key=True)
    session_id = models.CharField(max_length=36)
    to_email = models.CharField(max_length=255)
    subject = models.CharField(max_length=200)
    body = models.TextField()
    status = models.CharField(max_length=10, default="QUEUED", choices=EMAIL_STATUS)
    send_at = models.DateTimeField(null=True, blank=True)
    attempt_count = models.IntegerField(default=0)
    last_error = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField()
    updated_at = models.DateTimeField()

    objects = EmailQueueManager()

    class Meta:
        db_table = "email_queue"
        managed = False
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=["status", "send_at"]),
        ]

    def __str__(self):
        return f"EmailQueue#{self.id} {self.status} -> {self.to_email}"
"""상담 도메인 모델.

원본은 팀 MySQL에 손으로 만든 테이블을 `managed=False`로 매핑했다.
고도화에서는 새 DB에서 시작하므로 모든 테이블을 마이그레이션으로 관리하고,
정수 ID 컬럼을 실제 외래 키로 바꿨다. 컬럼 이름(`user_id`, `session_id` 등)은 그대로라
기존 코드의 `filter(user_id=...)` 같은 사용법이 유지된다.
"""

from django.conf import settings
from django.db import models
from django.utils import timezone
from pgvector.django import VectorField

CALENDAR_CHOICES = (("SOLAR", "양력"), ("LUNAR", "음력"))
TARGET_CHOICES = (("SELF", "본인"), ("OTHER", "타인"))
GENDER_CHOICES = (("M", "남성"), ("F", "여성"))
# 함께 볼 사람과의 관계 (F1·F8)
RELATION_CHOICES = (
    ("FAMILY", "가족"),
    ("FRIEND", "친구"),
    ("PARTNER", "연인"),
    ("COWORKER", "직장 동료"),
    ("ETC", "기타"),
)
ROLE_CHOICES = (("system", "system"), ("user", "user"), ("assistant", "assistant"))
SESSION_STATUS = (("OPEN", "OPEN"), ("ENDED", "ENDED"), ("CANCELLED", "CANCELLED"))
EMAIL_STATUS = (("QUEUED", "QUEUED"), ("SENT", "SENT"), ("FAILED", "FAILED"))
# 세션이 끝난 뒤 MemoryWriter 처리 상태 (agents.md 3장 ⑥). 빈 값 = 아직 끝나지 않은 세션
MEMORY_STATUS = (
    ("", "-"),
    ("pending", "대기"),
    ("running", "처리 중"),
    ("done", "완료"),
    ("failed", "실패"),
    ("skipped", "건너뜀"),
)


class CategoryManager(models.Manager):
    def active(self):
        return self.get_queryset().filter(is_active=True).order_by("sort_order", "id")


class ConversationSessionManager(models.Manager):
    def open(self, user_id=None):
        qs = self.get_queryset().filter(status="OPEN")
        return qs.filter(user_id=user_id) if user_id is not None else qs


class EmailQueueManager(models.Manager):
    def due(self, now):
        return self.get_queryset().filter(status="QUEUED", send_at__lte=now)


class Category(models.Model):
    """상담 카테고리. `key`는 화면 URL 슬러그와 프롬프트 템플릿 키의 대문자형이다 (예: LOVE ↔ love)."""

    key = models.CharField(max_length=30, unique=True)
    label = models.CharField(max_length=50)
    sort_order = models.SmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    ui_meta = models.JSONField(null=True, blank=True)

    objects = CategoryManager()

    class Meta:
        db_table = "category"
        ordering = ("sort_order", "id")
        indexes = [models.Index(fields=["is_active", "sort_order"])]
        verbose_name_plural = "categories"

    def __str__(self):
        return f"{self.label}({self.key})"


class SajuReading(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saju_readings")
    target_type = models.CharField(max_length=6, choices=TARGET_CHOICES, default="SELF")
    calendar_type = models.CharField(max_length=5, choices=CALENDAR_CHOICES)
    birth_date_input = models.DateField()
    birth_time_input = models.TimeField(null=True, blank=True)
    # 태어난 도시 (saju_engine/cities.py). 빈 값은 서울. 시태양시를 켰을 때만 계산에 쓴다 (2026-12-17)
    birth_city = models.CharField("태어난 도시", max_length=10, blank=True, default="")

    # F1 입력 (2026-12-12 추가). 기존 행은 빈 값으로 둔다.
    name = models.CharField("이름 또는 닉네임", max_length=20, blank=True, default="")
    gender = models.CharField(max_length=1, choices=GENDER_CHOICES, blank=True, default="")
    is_leap_month = models.BooleanField("윤달", default=False)
    # 계산 설정: 야자시/조자시 적용 (기본 꺼짐 = 자시부터 다음 날). design.md 4.1
    yajasi_split = models.BooleanField("야자시/조자시 적용", default=False)
    # 고급 계산 설정 (design.md 4.3, 2026-12-12). 조후·궁성만 기본으로 켬 (2026-12-20, 엔진 1.2.0)
    true_solar = models.BooleanField("시태양시 적용", default=False)
    hap_transform = models.BooleanField("합에 따른 오행 변화", default=False)
    johu_gungseong = models.BooleanField("조후·궁성 해석", default=True)
    relation = models.CharField(max_length=10, choices=RELATION_CHOICES, blank=True, default="")
    # 함께 볼 사람의 출생 정보 사용 동의 시각 (본인 사주는 비움)
    consent_at = models.DateTimeField(null=True, blank=True)

    calc_json = models.JSONField(null=True, blank=True)
    summary_text = models.TextField(blank=True, default="")
    full_text = models.TextField(blank=True, default="")
    model_version = models.CharField(max_length=50, blank=True, default="")

    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "saju_reading"
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["user", "created_at"])]

    def __str__(self):
        return f"SajuReading#{self.id} user={self.user_id} {self.calendar_type}"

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
        return (self.calc_json or {}).get("raw")

    @property
    def computed_at(self):
        return (self.calc_json or {}).get("computed_at")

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

    @property
    def display_name(self) -> str:
        if self.name:
            return self.name
        return "내 사주" if self.target_type == "SELF" else "함께 볼 사람"

    @property
    def is_stub(self) -> bool:
        """사주 엔진(M1) 전의 예시 결과인지."""
        return self.model_version == "stub"

    def to_prompt_dict(self):
        bt = self.birth_time_input.strftime("%H:%M") if self.birth_time_input else None
        return {
            "id": self.id,
            "target_type": self.target_type,
            "calendar_type": self.calendar_type,
            "birth_date": self.birth_date_input.isoformat() if self.birth_date_input else None,
            "birth_time": bt,
            "is_leap_month": self.is_leap_month,
            "birth_city": self.birth_city,
            "name": self.name,
            "gender": self.gender,
            "relation": self.relation,
            "yajasi_split": self.yajasi_split,
            "true_solar": self.true_solar,
            "hap_transform": self.hap_transform,
            "johu_gungseong": self.johu_gungseong,
            "elements": self.elements_ratio,
            "ten_gods": self.ten_gods_ratio,
            "summary": self.summary_text,
        }


class ConversationSession(models.Model):
    id = models.CharField(primary_key=True, max_length=36)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="conversation_sessions"
    )
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="sessions")
    reading = models.ForeignKey(SajuReading, on_delete=models.CASCADE, related_name="sessions")
    # F8 궁합: 지금 함께 보는 사람 (+ 메뉴로 불러오고 ×로 뺀다). 상대 사주는 같은 사용자가 등록한 것만
    partner_reading = models.ForeignKey(
        SajuReading, on_delete=models.SET_NULL, null=True, blank=True, related_name="partner_sessions"
    )
    # 이 상담에 한 번이라도 불러온 사람. 그 사람을 지우면 이 상담과 상담에서 만든 기억도 함께 지운다 (개인정보처리방침)
    partners_used = models.ManyToManyField(SajuReading, blank=True, related_name="partner_sessions_used")
    status = models.CharField(max_length=10, default="OPEN", choices=SESSION_STATUS)
    email_opt_in = models.BooleanField(default=False)
    email_sent_at = models.DateTimeField(null=True, blank=True)
    started_at = models.DateTimeField(default=timezone.now)
    ended_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    # F5 MemoryWriter (agents/memory_writer.py). 상담이 끝나면(종료·새 상담 시작·오래 멈춤) pending →
    # running → done | failed | skipped(메모리 꺼짐·기억할 것 없음). memory_cursor는 처리한 마지막 메시지 id라,
    # 멈췄던 세션이 이어지면 그 뒤 메시지만 다시 본다. process_ended_sessions(cron)가 빠진 건을 처리한다.
    memory_status = models.CharField(max_length=10, blank=True, default="", choices=MEMORY_STATUS)
    memory_updated_at = models.DateTimeField(null=True, blank=True)  # 상태를 마지막으로 바꾼 시각
    memory_cursor = models.IntegerField(default=0)
    # F6 상담 요약: 상담 기록 화면에서 만들고 다시 본다 (features.md F3 "요약은 상담 기록 화면에서").
    # 세션과 함께 지워진다. summary는 복사·텍스트 저장·메일에 쓰는 글이고, report는 같은 내용의 구조화 리포트
    # (F6 고도화, agents/report.py): {"concern", "points": [{text, basis: [{kind, label, desc}]}],
    # "timing": [{when, advice}], "actions": [...]}. 옛 요약은 report가 비어 있다.
    summary = models.TextField(blank=True, default="")
    summary_updated_at = models.DateTimeField(null=True, blank=True)
    report = models.JSONField(default=dict, blank=True)

    objects = ConversationSessionManager()

    class Meta:
        db_table = "conversation_session"
        ordering = ("-started_at",)
        indexes = [
            models.Index(fields=["user", "status"]),
            models.Index(fields=["category", "started_at"]),
            models.Index(fields=["memory_status"]),
        ]

    def __str__(self):
        return f"Session({self.id}) status={self.status}"


class MemorySetting(models.Model):
    """F5 상담 메모리를 쓸지 (사용자별). 행이 없으면 꺼짐 — 기본값은 꺼짐이고 사용자가 직접 켠다."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memory_setting"
    )
    enabled = models.BooleanField(default=False)
    enabled_at = models.DateTimeField(null=True, blank=True)  # 마지막으로 켠 시각 (동의 기록)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "memory_setting"

    def __str__(self):
        return f"MemorySetting user={self.user_id} {'on' if self.enabled else 'off'}"


class UserMemory(models.Model):
    """`mem_user` 컬렉션의 항목 하나 (design.md 5.1, features.md F5). MemoryWriter가 세션이 끝난 뒤 만든다.

    - 검색은 반드시 `user_id`로 거른다 (`core.memory.search_memories`의 필수 인자).
    - `saju_dependent` 항목(사주 해석에 기대는 내용)은 만들 때의 일간이 지금 일간과 같을 때만 검색한다.
    - 삭제는 행을 바로 지운다 (보관 1년, 탈퇴하면 사용자와 함께 지워진다).
    - 임베딩은 종류마다 차원이 달라(openai 1536, hashing 512) 차원을 정하지 않고 `embedder`로 구분한다.
    """

    KIND_CHOICES = (("fact", "사실"), ("summary", "상담 요약"))

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memories")
    session = models.ForeignKey(
        ConversationSession, on_delete=models.SET_NULL, null=True, blank=True, related_name="memories"
    )
    kind = models.CharField(max_length=10, choices=KIND_CHOICES, default="fact")
    text = models.CharField(max_length=200)
    saju_dependent = models.BooleanField(default=False)
    config_hash = models.CharField(max_length=64, blank=True, default="")
    day_master = models.CharField(max_length=2, blank=True, default="")  # 만들 때의 일간 (예: "甲")
    embedder = models.CharField(max_length=60)
    embedding = VectorField()
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "mem_user"
        ordering = ("-created_at", "-id")
        indexes = [models.Index(fields=["user", "embedder"]), models.Index(fields=["user", "created_at"])]

    def __str__(self):
        return f"UserMemory#{self.id} user={self.user_id} {self.kind}"


class ConversationMessage(models.Model):
    session = models.ForeignKey(ConversationSession, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=10, choices=ROLE_CHOICES)
    content = models.TextField()
    model = models.CharField(max_length=50, blank=True, default="")
    tokens_input = models.IntegerField(null=True, blank=True)
    tokens_output = models.IntegerField(null=True, blank=True)
    # 에이전트 실행 기록 (agents.md): 경로·근거·교정·재작성. F9 피드백이 이 기록과 연결된다.
    # 이름·생년월일 같은 개인 정보는 넣지 않는다.
    trace = models.JSONField(default=dict, blank=True)
    # 화면에 다시 그릴 답변 부속 (F4 근거 카드·추천 질문): {"saju": [{label, desc}], "knowledge": [{n, doc_id,
    # title, heading, summary}], "suggestions": [...]}. 대화를 다시 열어도 같은 카드가 보이게 저장한다.
    cards = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    is_deleted = models.BooleanField(default=False)

    class Meta:
        db_table = "conversation_message"
        ordering = ("created_at", "id")
        indexes = [
            models.Index(fields=["session", "created_at"]),
            models.Index(fields=["role"]),
        ]

    def __str__(self):
        return f"Msg#{self.id} ({self.role})"


class MessageFeedback(models.Model):
    """F9 답변 피드백. 답변 하나에 하나 (다시 누르면 바꾼다). 👎 사례는 평가셋 후보가 된다."""

    REASON_CHOICES = [
        ("wrong", "틀린 정보"),
        ("generic", "너무 뻔함"),
        ("uncomfortable", "불편한 표현"),
        ("other", "기타"),
    ]

    message = models.OneToOneField(ConversationMessage, on_delete=models.CASCADE, related_name="feedback")
    rating = models.SmallIntegerField(choices=[(1, "좋아요"), (-1, "아쉬워요")])
    reason = models.CharField(max_length=20, choices=REASON_CHOICES, blank=True, default="")
    comment = models.CharField(max_length=500, blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "message_feedback"
        indexes = [models.Index(fields=["rating", "created_at"])]

    def __str__(self):
        return f"Feedback#{self.id} msg={self.message_id} {self.rating:+d}"


class EmailQueue(models.Model):
    session = models.ForeignKey(ConversationSession, on_delete=models.CASCADE, related_name="emails")
    to_email = models.CharField(max_length=255)
    subject = models.CharField(max_length=200)
    body = models.TextField()
    status = models.CharField(max_length=10, default="QUEUED", choices=EMAIL_STATUS)
    send_at = models.DateTimeField(null=True, blank=True)
    attempt_count = models.IntegerField(default=0)
    last_error = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    objects = EmailQueueManager()

    class Meta:
        db_table = "email_queue"
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["status", "send_at"])]

    def __str__(self):
        return f"EmailQueue#{self.id} {self.status} -> {self.to_email}"


class DailyLlmUsage(models.Model):
    """서비스 전체의 하루 LLM 사용량 (platform.md 4장 "서비스 전체 하루 상한", design.md 10장 비용 실측).

    상담 메시지 하나(또는 요약 요청 하나)를 처리한 뒤 `core.usage.record_usage`가 F() 더하기로 올린다.
    `calls`는 실제로 공급자에 보낸 요청 수(재시도·대체 모델 포함)라 비용과 같이 움직인다.
    비용은 설정의 단가표(`LLM_PRICES`)로 계산한 추정값이다. 정확한 청구액은 공급자 대시보드에서 본다.
    """

    day = models.DateField(unique=True)
    requests = models.IntegerField("처리한 요청(메시지) 수", default=0)
    calls = models.IntegerField("LLM 요청 수(재시도 포함)", default=0)
    input_tokens = models.BigIntegerField(default=0)
    output_tokens = models.BigIntegerField(default=0)
    cost_usd = models.DecimalField("추정 비용(USD)", max_digits=12, decimal_places=6, default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "daily_llm_usage"
        ordering = ("-day",)
        verbose_name = "하루 LLM 사용량"
        verbose_name_plural = "하루 LLM 사용량"

    def __str__(self):
        return f"{self.day} calls={self.calls} ${self.cost_usd}"


class TrialAccount(models.Model):
    """체험 계정 (platform.md 3·4장). 가입·개인정보 입력 없이 예시 사주로 바로 상담해 본다.

    계정은 `expires_at`(만든 뒤 7일)이 지나면 사주·상담 기록과 함께 지운다 (`core.trial.purge_expired`).
    같은 곳에서 계정을 마구 만들지 못하게 IP를 그대로 두지 않고 SECRET_KEY로 HMAC한 값만 남긴다.
    """

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="trial")
    sample = models.CharField("예시 사주", max_length=20)
    ip_hash = models.CharField(max_length=64, blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()

    class Meta:
        db_table = "trial_account"
        indexes = [models.Index(fields=["expires_at"]), models.Index(fields=["ip_hash", "created_at"])]

    def __str__(self):
        return f"Trial#{self.id} user={self.user_id} ~{self.expires_at:%Y-%m-%d}"


class EvalCandidate(models.Model):
    """평가셋 후보 (agents.md 3장 ⑤ "교정·삭제·재작성이 일어난 사례는 평가셋 후보로 자동 저장").

    답변 하나에 하나. 이유가 여러 번 생기면 `sources`에 더한다. 운영자가 관리 화면에서 보고 `evals/`의 시나리오로
    옮길지 정한다 (사용자 사주를 그대로 옮기지 않고 예시 사주로 바꿔 쓴다). 답변이 지워지면(탈퇴 등) 함께 지워진다.
    """

    SOURCE_LABELS = {
        "fix": "규칙 교정·삭제",
        "rewrite": "재작성",
        "judge_safety": "LLM 안전 판정",
        "judge_tone": "LLM 톤 판정",
        "feedback": "👎 피드백",
    }
    STATUS_CHOICES = [("new", "새로 들어옴"), ("accepted", "평가셋에 넣음"), ("dismissed", "넣지 않음")]

    message = models.OneToOneField(
        ConversationMessage, on_delete=models.CASCADE, related_name="eval_candidate"
    )
    sources = models.JSONField(default=list)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="new")
    note = models.CharField("검토 메모", max_length=500, blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "eval_candidate"
        indexes = [models.Index(fields=["status", "created_at"])]

    def __str__(self):
        return f"EvalCandidate#{self.id} msg={self.message_id} {','.join(self.sources)}"

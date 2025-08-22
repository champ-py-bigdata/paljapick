from django.db import models
from django.conf import settings

class Category(models.Model):
    id = models.AutoField(primary_key=True)
    key = models.CharField(max_length=30, unique=True, db_column="key")
    label = models.CharField(max_length=50)
    sort_order = models.SmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    ui_meta = models.JSONField(null=True, blank=True)
    class Meta: db_table="category"; managed=False; ordering=("sort_order",)

class SajuReading(models.Model):
    id = models.BigAutoField(primary_key=True)
    user_id = models.IntegerField()             # FK는 매핑만
    target_type = models.CharField(max_length=8, default="SELF")
    calendar_type = models.CharField(max_length=5)
    birth_date_input = models.DateField()
    birth_time_input = models.TimeField(null=True, blank=True)
    calc_json = models.JSONField(null=True, blank=True)
    summary_text = models.TextField(null=True, blank=True)
    full_text = models.TextField(null=True, blank=True)
    model_version = models.CharField(max_length=50, null=True, blank=True)
    created_at = models.DateTimeField()
    class Meta: db_table="saju_reading"; managed=False

class ConversationSession(models.Model):
    id = models.CharField(primary_key=True, max_length=36)
    user_id = models.IntegerField()
    category_id = models.IntegerField()
    reading_id = models.BigIntegerField()
    status = models.CharField(max_length=10, default="OPEN")
    email_opt_in = models.BooleanField(default=False)
    email_sent_at = models.DateTimeField(null=True, blank=True)
    started_at = models.DateTimeField()
    ended_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField()
    class Meta: db_table="conversation_session"; managed=False

class ConversationMessage(models.Model):
    id = models.BigAutoField(primary_key=True)
    session_id = models.CharField(max_length=36)
    role = models.CharField(max_length=10)
    content = models.TextField()
    model = models.CharField(max_length=50, null=True, blank=True)
    tokens_input = models.IntegerField(null=True, blank=True)
    tokens_output = models.IntegerField(null=True, blank=True)
    created_at = models.DateTimeField()
    is_deleted = models.BooleanField(default=False)
    class Meta:
        db_table="conversation_message"; managed=False
        indexes=[models.Index(fields=["session_id","created_at"])]

class EmailQueue(models.Model):
    id = models.BigAutoField(primary_key=True)
    session_id = models.CharField(max_length=36)
    to_email = models.CharField(max_length=255)
    subject = models.CharField(max_length=200)
    body = models.TextField()
    status = models.CharField(max_length=10, default="QUEUED")
    send_at = models.DateTimeField(null=True, blank=True)
    attempt_count = models.IntegerField(default=0)
    last_error = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField()
    updated_at = models.DateTimeField()
    class Meta: db_table="email_queue"; managed=False
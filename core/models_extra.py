# core/models_extra.py
from django.db import models

class UserProfile(models.Model):
    id = models.BigAutoField(primary_key=True)
    user_id = models.IntegerField(unique=True)
    name = models.CharField(max_length=50)
    # ENUM('M','F')
    gender = models.CharField(max_length=1, choices=[('M','남자'),('F','여자')])
    # ENUM('SOLAR','LUNAR')
    calendar_type = models.CharField(max_length=6, choices=[('SOLAR','양력'),('LUNAR','음력')])
    birth_date_input = models.DateField()
    birth_time_input = models.TimeField(null=True, blank=True)
    birth_time_unknown = models.BooleanField(default=False)
    # 주의: 너희 DB에서는 user_profile의 birth_timezone 컬럼을 이미 삭제했었음(없음)
    birth_datetime_gregorian = models.DateTimeField(null=True, blank=True)
    has_viewed_saju = models.BooleanField(default=False)
    created_at = models.DateTimeField()
    updated_at = models.DateTimeField()
    is_deleted = models.BooleanField(default=False)

    class Meta:
        db_table = "user_profile"
        managed = False
        verbose_name = "User Profile"
        verbose_name_plural = "User Profiles"


class PromptTemplate(models.Model):
    id = models.BigAutoField(primary_key=True)
    category_id = models.IntegerField(null=True, blank=True)  # 실제 FK 아님(정수)
    name = models.CharField(max_length=50)
    template_text = models.TextField()
    model_hint = models.CharField(max_length=50, null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField()
    updated_at = models.DateTimeField()

    class Meta:
        db_table = "prompt_template"
        managed = False
        unique_together = (("category_id", "name"),)
        verbose_name = "Prompt Template"
        verbose_name_plural = "Prompt Templates"
        
class ConversationMessageInlineModel(models.Model):
    id = models.BigAutoField(primary_key=True)
    # 실제 DB 컬럼은 session_id 그대로 쓰되, 장고에선 FK로 인식시키기
    session = models.ForeignKey(
        'core.ConversationSession',
        db_column='session_id',
        to_field='id',
        on_delete=models.DO_NOTHING,
        db_constraint=False,      # DB에 FK 다시 만들지 않게(이미 있음)
        related_name='+',         # 역참조 안 씀
    )
    role = models.CharField(max_length=10)
    content = models.TextField()
    created_at = models.DateTimeField()
    is_deleted = models.BooleanField()

    class Meta:
        db_table = 'conversation_message'  # 같은 테이블 재사용
        managed = False                    # 마이그레이션 만들지 않음
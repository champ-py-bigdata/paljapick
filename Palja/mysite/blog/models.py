from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
import json

class SajuProfile(models.Model):
    """사주 프로필 모델"""
    
    # 기본 정보
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True)
    name = models.CharField(max_length=100, verbose_name="이름")
    birth_datetime = models.DateTimeField(verbose_name="생년월일시")
    calendar_type = models.CharField(
        max_length=20, 
        choices=[
            ('solar', '양력'),
            ('lunar', '음력'),
            ('lunar_leap', '음력(윤달)')
        ],
        verbose_name="달력 유형"
    )
    gender = models.CharField(
        max_length=10,
        choices=[
            ('남', '남성'),
            ('여', '여성'),
            ('모름', '모름')
        ],
        verbose_name="성별"
    )
    birthplace = models.CharField(max_length=100, blank=True, verbose_name="출생지")
    
    # 사주 데이터 (JSON 형태로 저장)
    saju_data = models.JSONField(verbose_name="사주 데이터")
    
    # 메타 정보
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="생성일")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="수정일")
    is_active = models.BooleanField(default=True, verbose_name="활성화 여부")
    
    class Meta:
        verbose_name = "사주 프로필"
        verbose_name_plural = "사주 프로필"
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.name} ({self.birth_datetime.strftime('%Y-%m-%d %H:%M')})"
    
    def get_birth_date(self):
        """생년월일만 반환"""
        return self.birth_datetime.date()
    
    def get_birth_time(self):
        """생시만 반환"""
        return self.birth_datetime.time()
    
    def get_age(self):
        """나이 계산"""
        today = timezone.now().date()
        birth_date = self.birth_datetime.date()
        age = today.year - birth_date.year
        if today.month < birth_date.month or (today.month == birth_date.month and today.day < birth_date.day):
            age -= 1
        return age

class SajuConsultation(models.Model):
    """사주 상담 기록 모델"""
    
    profile = models.ForeignKey(SajuProfile, on_delete=models.CASCADE, verbose_name="사주 프로필")
    category = models.CharField(
        max_length=20,
        choices=[
            ('love', '연애/인간관계'),
            ('money', '금전/재물'),
            ('career', '진로/학업'),
            ('health', '건강/생활습관'),
            ('self', '성격/자아성찰'),
            ('mind', '심리/감정관리'),
            ('future', '미래예측'),
            ('decide', '결정도우미')
        ],
        verbose_name="상담 카테고리"
    )
    question = models.TextField(verbose_name="질문")
    answer = models.TextField(verbose_name="AI 답변")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="상담일시")
    
    class Meta:
        verbose_name = "사주 상담"
        verbose_name_plural = "사주 상담"
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.profile.name} - {self.get_category_display()} ({self.created_at.strftime('%Y-%m-%d %H:%M')})"

class SajuElement(models.Model):
    """사주 오행 정보 모델"""
    
    profile = models.ForeignKey(SajuProfile, on_delete=models.CASCADE, verbose_name="사주 프로필")
    element_type = models.CharField(
        max_length=20,
        choices=[
            ('year', '년주'),
            ('month', '월주'),
            ('day', '일주'),
            ('hour', '시주')
        ],
        verbose_name="주 유형"
    )
    gan = models.CharField(max_length=10, verbose_name="천간")
    ji = models.CharField(max_length=10, verbose_name="지지")
    gan_element = models.CharField(max_length=10, verbose_name="천간 오행")
    ji_element = models.CharField(max_length=10, verbose_name="지지 오행")
    hidden_gan = models.CharField(max_length=10, blank=True, verbose_name="숨은 천간")
    
    class Meta:
        verbose_name = "사주 오행"
        verbose_name_plural = "사주 오행"
        unique_together = ['profile', 'element_type']
    
    def __str__(self):
        return f"{self.profile.name} - {self.get_element_type_display()} ({self.gan}{self.ji})"

class SajuLuck(models.Model):
    """사주 운세 정보 모델"""
    
    profile = models.ForeignKey(SajuProfile, on_delete=models.CASCADE, verbose_name="사주 프로필")
    year = models.IntegerField(verbose_name="년도")
    month = models.IntegerField(verbose_name="월")
    luck_type = models.CharField(
        max_length=20,
        choices=[
            ('year_luck', '년운'),
            ('month_luck', '월운'),
            ('day_luck', '일운')
        ],
        verbose_name="운세 유형"
    )
    luck_data = models.JSONField(verbose_name="운세 데이터")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="생성일시")
    
    class Meta:
        verbose_name = "사주 운세"
        verbose_name_plural = "사주 운세"
        unique_together = ['profile', 'year', 'month', 'luck_type']
    
    def __str__(self):
        return f"{self.profile.name} - {self.year}년 {self.month}월 {self.get_luck_type_display()}"

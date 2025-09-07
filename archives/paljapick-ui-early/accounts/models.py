from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("이메일은 필수입니다.")
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        if not password:
            raise ValueError("관리자 비밀번호는 필수입니다.")
        return self.create_user(email, password, **extra_fields)


class User(AbstractUser):
    # AbstractUser의 username 제거 → email로 로그인
    username = None
    email = models.EmailField("이메일", unique=True)

    name = models.CharField("이름", max_length=50)
    birth_date = models.DateField("생년월일")
    birth_time = models.TimeField("출생시각", null=True, blank=True)

    GENDER_CHOICES = (("M", "남"), ("F", "여"))
    gender = models.CharField("성별", max_length=1, choices=GENDER_CHOICES)

    CAL_CHOICES = (("SOLAR", "양력"), ("LUNAR", "음력"))
    calendar_type = models.CharField("양/음력", max_length=5, choices=CAL_CHOICES, default="SOLAR")

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["name", "birth_date", "gender", "calendar_type"]  # birth_time은 선택

    objects = UserManager()

    def __str__(self):
        return f"{self.email} ({self.name})"

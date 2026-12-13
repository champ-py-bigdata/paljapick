"""allauth 도입 전에 가입한 사람의 이메일을 allauth 이메일 목록(EmailAddress)에 올린다 (인증 전 상태).

이메일로 로그인하기, 비밀번호 재설정, "확인 메일 보내기"가 기존 계정에서도 같게 동작하게 한다.
같은 이메일을 여러 계정이 썼으면(예전 가입 화면은 중복을 막지 않았다) 가장 먼저 가입한 계정에만 올린다.
"""

from django.conf import settings
from django.db import migrations


def forwards(apps, schema_editor):
    User = apps.get_model(*settings.AUTH_USER_MODEL.split("."))
    EmailAddress = apps.get_model("account", "EmailAddress")
    taken = {e.lower() for e in EmailAddress.objects.values_list("email", flat=True)}
    for user in User.objects.exclude(email="").order_by("date_joined", "id"):
        key = user.email.strip().lower()
        if not key or key in taken:
            continue
        taken.add(key)
        EmailAddress.objects.create(user=user, email=user.email.strip(), primary=True, verified=False)


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0009_memory"),
        ("account", "0009_emailaddress_unique_primary_email"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]

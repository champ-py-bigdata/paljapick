"""조후·궁성 해석을 기본으로 켠다 (2026-12-20, 엔진 1.2.0).

사용자 결정: 오행 비율을 지장간 가중 + 조후·궁성으로 계산한다. 기존 사주도 모두 켜고,
엔진 버전이 바뀌어 읽을 때 다시 계산된다.
"""

from django.db import migrations, models


def turn_on(apps, schema_editor):
    apps.get_model("core", "SajuReading").objects.update(johu_gungseong=True)


class Migration(migrations.Migration):
    dependencies = [("core", "0015_reading_birth_city")]

    operations = [
        migrations.AlterField(
            model_name="sajureading",
            name="johu_gungseong",
            field=models.BooleanField(default=True, verbose_name="조후·궁성 해석"),
        ),
        migrations.RunPython(turn_on, migrations.RunPython.noop),
    ]

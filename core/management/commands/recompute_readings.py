"""저장된 사주를 현재 엔진으로 다시 계산한다.

uv run python manage.py recompute_readings          # 엔진 버전·설정이 바뀐 것만
uv run python manage.py recompute_readings --all    # 전부
"""

from django.core.management.base import BaseCommand

from core.models import SajuReading
from core.saju import apply_analysis, is_fresh


class Command(BaseCommand):
    help = "SajuReading을 현재 사주 엔진으로 다시 계산한다 (예시 결과·옛 엔진 결과 교체)."

    def add_arguments(self, parser):
        parser.add_argument("--all", action="store_true", help="최신 결과도 다시 계산")

    def handle(self, *args, **options):
        done = skipped = failed = 0
        for reading in SajuReading.objects.order_by("id").iterator():
            if not options["all"] and is_fresh(reading):
                skipped += 1
                continue
            try:
                apply_analysis(reading)
                done += 1
            except ValueError as e:
                failed += 1
                self.stderr.write(f"#{reading.id}: {e}")
        self.stdout.write(self.style.SUCCESS(f"다시 계산 {done}건, 건너뜀 {skipped}건, 실패 {failed}건"))

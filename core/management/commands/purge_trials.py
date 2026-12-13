"""만료된 체험 계정을 사주·상담 기록과 함께 지운다 (platform.md 4장 "체험 계정 7일 뒤 자동 삭제").
하루가 지난 로그인 실패 기록도 지운다 (개인정보처리방침, `core/privacy.py`).

    python manage.py purge_trials

하루 한 번 cron으로 돌린다 (Railway Cron 서비스: 같은 이미지, 시작 명령만 이것으로).
새 체험 계정을 만들 때도 먼저 지우므로, cron이 멈춰도 오래 쌓이지는 않는다.
"""

from django.core.management.base import BaseCommand

from core.privacy import purge_login_records
from core.trial import purge_expired


class Command(BaseCommand):
    help = "만료된 체험 계정을 지운다."

    def handle(self, *args, **opts):
        self.stdout.write(f"만료된 체험 계정 {purge_expired()}개를 지웠습니다.")
        self.stdout.write(f"지난 로그인 기록 {purge_login_records()}개를 지웠습니다.")

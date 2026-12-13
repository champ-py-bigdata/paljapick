"""끝난 상담을 기억으로 옮기고, 보관 기간이 지난 기억을 지운다 (features.md F5, tech-stack.md 4.4).

    python manage.py process_ended_sessions            # 처리할 세션 전부 + 보관 기간 정리
    python manage.py process_ended_sessions --limit 50 # 한 번에 처리할 세션 수
    python manage.py process_ended_sessions --dry-run  # 무엇을 처리할지만 본다

하루 한 번 cron으로 돌린다 (Railway Cron 서비스: 같은 이미지, 시작 명령만 이것으로).
세션 종료·새 상담 시작 때 바로 처리하지 못한 건(서버 재시작, LLM 실패, 서비스 하루 상한)과
`MEMORY_IDLE_HOURS`보다 오래 멈춘 열린 세션을 처리한다. 메모리를 켠 사용자만 LLM을 부른다.
"""

from collections import Counter

from django.core.management.base import BaseCommand

from agents.memory_writer import due_sessions, process_session
from core.memory import purge_expired


class Command(BaseCommand):
    help = "끝난 상담을 기억으로 옮기고(MemoryWriter), 보관 기간이 지난 기억을 지운다."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=500, help="한 번에 처리할 세션 수 (기본 500)")
        parser.add_argument("--dry-run", action="store_true", help="처리하지 않고 대상만 보여 준다")

    def handle(self, *args, limit: int, dry_run: bool, **opts):
        due = due_sessions()[:limit]
        if dry_run:
            self.stdout.write(f"처리할 세션 {len(due)}개")
            for sid in due:
                self.stdout.write(f"  {sid}")
            return
        results = Counter()
        for sid in due:
            try:
                results[process_session(sid)] += 1
            except Exception as exc:  # 한 세션 실패가 나머지를 막지 않게
                self.stderr.write(f"{sid}: {exc}")
                results["error"] += 1
        summary = ", ".join(f"{k} {v}" for k, v in sorted(results.items())) or "없음"
        self.stdout.write(f"세션 {len(due)}개 처리: {summary}")
        self.stdout.write(f"보관 기간이 지난 기억 {purge_expired()}개를 지웠습니다.")

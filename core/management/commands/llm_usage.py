"""LLM 사용량·비용 리포트 (design.md 10장 "메시지당 비용 실측 → 모델·예산 결정").

    python manage.py llm_usage                    # 최근 7일
    python manage.py llm_usage --days 30 --monthly-messages 3000

세 가지를 보여 준다.
1. 날짜별 합계 (`DailyLlmUsage`): 요청 수, LLM 요청 수(재시도 포함), 토큰, 추정 비용, 오늘 상한 대비 사용률
2. 스트리밍 응답 시간 (`trace["timing"]`, M4): 첫 문장·전체 시간의 중앙값·95백분위, 첫 문장 3초 이내 비율
   (M4 완료 기준), 시간 상한·연결 오류로 끊긴 답변 수
3. 사후 LLM 판정 (`trace["judge"]`, M4): 판정한 답변 수, 안전 문제 비율과 종류, 톤 평균·2점 이하, 길이 분포,
   평가셋 후보 수 (agents/judge.py)
4. 상담 답변 한 건당 실측 (`ConversationMessage.trace["llm"]`): 평균·95백분위 호출 수·토큰·비용, 경로(intent)별 평균,
   그리고 월 예상 비용 = 메시지당 평균 비용 × 월 메시지 수 (스트리밍 답변의 사후 판정 호출 포함)

비용은 `LLM_PRICES` 단가표로 계산한 추정값이다. 실제 청구액은 공급자 대시보드와 맞춰 본다.
"""

from __future__ import annotations

import statistics
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.management.base import BaseCommand

from core.models import ConversationMessage, DailyLlmUsage
from core.usage import today, usage_cost


def _p95(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(round(0.95 * (len(ordered) - 1))))]


FIRST_SENTENCE_GOAL_MS = 3000  # design.md 1장 목표 4, M4 완료 기준 "첫 문장 ≤ 3초"


def _usd(value: float | Decimal) -> str:
    return f"${float(value):.4f}"


class Command(BaseCommand):
    help = "LLM 사용량과 메시지당 추정 비용을 보여 준다."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=7, help="최근 며칠 (기본 7)")
        parser.add_argument(
            "--monthly-messages",
            type=int,
            default=3000,
            help="월 예상 비용 계산에 쓸 월 메시지 수 (기본 3000)",
        )

    def handle(self, *args, days: int, monthly_messages: int, **opts):
        since = today() - timedelta(days=max(days, 1) - 1)
        out = self.stdout.write
        cap = settings.SERVICE_DAILY_LLM_CALLS

        out(f"■ 날짜별 합계 ({since} ~ {today()}, 서비스 하루 상한 {cap or '없음'}회)")
        rows = list(DailyLlmUsage.objects.filter(day__gte=since).order_by("day"))
        if not rows:
            out("  기록 없음")
        for r in rows:
            share = f"{r.calls / cap:6.1%}" if cap else "   -  "
            out(
                f"  {r.day}  요청 {r.requests:5d}  LLM {r.calls:5d} ({share})  "
                f"토큰 {r.input_tokens:>9,d}/{r.output_tokens:>8,d}  {_usd(r.cost_usd)}"
            )

        traces = list(
            ConversationMessage.objects.filter(role="assistant", created_at__date__gte=since)
            .exclude(trace={})
            .values_list("trace", flat=True)
        )
        out("")
        self._timing(traces)
        out("")
        self._judge(traces, since)

        out("")
        out("■ 상담 답변 한 건당 실측 (trace 기록)")
        samples, by_intent, unknown = [], defaultdict(list), set()
        for trace in traces:
            usage = (trace or {}).get("llm") or {}
            if not usage.get("attempts"):
                continue  # mock·규칙만으로 답한 건은 비용 표본에서 뺀다
            cost, missing = usage_cost(usage)
            unknown.update(missing)
            sample = {
                "calls": usage.get("calls") or 0,
                "attempts": usage.get("attempts") or 0,
                "input": usage.get("input_tokens") or 0,
                "output": usage.get("output_tokens") or 0,
                "cost": float(cost),
            }
            samples.append(sample)
            intent = ((trace.get("route") or {}).get("intent")) or "?"
            by_intent[intent].append(sample)

        if not samples:
            out("  LLM을 부른 답변이 없음 (CONSULT_MOCK=1이었거나 기록 전)")
            return

        def line(name: str, group: list[dict]) -> str:
            mean = {
                k: statistics.fmean(s[k] for s in group)
                for k in ("calls", "attempts", "input", "output", "cost")
            }
            return (
                f"  {name:<12} {len(group):5d}건  호출 {mean['calls']:.2f} (시도 {mean['attempts']:.2f})  "
                f"토큰 {mean['input']:,.0f}/{mean['output']:,.0f}  평균 {_usd(mean['cost'])}"
            )

        out(line("전체", samples))
        out(
            f"  {'95백분위':<12}        호출 {_p95([s['calls'] for s in samples]):.0f}  "
            f"입력 토큰 {_p95([s['input'] for s in samples]):,.0f}  비용 {_usd(_p95([s['cost'] for s in samples]))}"
        )
        for intent in sorted(by_intent):
            out(line(f"· {intent}", by_intent[intent]))
        mean_cost = statistics.fmean(s["cost"] for s in samples)
        out("")
        out(
            f"■ 월 예상 비용: {_usd(mean_cost)} × {monthly_messages:,d}건 ≈ {_usd(mean_cost * monthly_messages)}"
        )
        if unknown:
            self.stderr.write(
                f"단가표에 없는 모델(0으로 계산): {', '.join(sorted(unknown))} → LLM_PRICES에 추가"
            )

    def _judge(self, traces: list[dict], since) -> None:
        from collections import Counter

        from agents.judge import TONE_FLAG_AT
        from core.models import EvalCandidate

        out = self.stdout.write
        out("■ 사후 LLM 판정 (안전 + 톤·길이)")
        judged = [(t or {}).get("judge") for t in traces]
        judged = [j for j in judged if j]
        if not judged:
            out("  판정한 답변 없음 (VERIFIER_JUDGE=0이었거나 LLM 없이 답함)")
        else:
            unsafe = [j for j in judged if j.get("safety_issue")]
            kinds = Counter(k for j in unsafe for k in j.get("safety_kinds") or [])
            tones = [int(j.get("tone_score") or 0) for j in judged]
            lengths = Counter(j.get("length") or "?" for j in judged)
            out(
                f"  {len(judged)}건  안전 문제 {len(unsafe)}건 ({len(unsafe) / len(judged):.1%})"
                + (f" — {', '.join(f'{k} {n}' for k, n in kinds.most_common())}" if kinds else "")
            )
            low = sum(t <= TONE_FLAG_AT for t in tones)
            out(
                f"  톤 평균 {statistics.fmean(tones):.2f}/5 · {TONE_FLAG_AT}점 이하 {low}건  "
                f"길이 {', '.join(f'{k} {n}' for k, n in sorted(lengths.items()))}"
            )
        new = EvalCandidate.objects.filter(created_at__date__gte=since, status="new").count()
        out(f"  평가셋 후보 (검토 전) {new}건 → 관리 화면 '평가셋 후보'")

    def _timing(self, traces: list[dict]) -> None:
        out = self.stdout.write
        out(f"■ 스트리밍 응답 시간 (목표: 첫 문장 {FIRST_SENTENCE_GOAL_MS / 1000:.0f}초 이내)")
        timings = [(t or {}).get("timing") or {} for t in traces]
        first = [t["first_sentence_ms"] for t in timings if t.get("first_sentence_ms") is not None]
        total = [t["total_ms"] for t in timings if t.get("total_ms") is not None]
        if not first:
            out("  스트리밍 답변 없음")
            return
        within = sum(ms <= FIRST_SENTENCE_GOAL_MS for ms in first) / len(first)
        cuts = sum(1 for t in traces if ((t or {}).get("stream") or {}).get("cut"))
        out(
            f"  {len(first)}건  첫 문장 중앙값 {statistics.median(first) / 1000:.2f}초 · 95백분위 {_p95(first) / 1000:.2f}초  "
            f"→ {FIRST_SENTENCE_GOAL_MS / 1000:.0f}초 이내 {within:.0%}"
        )
        out(
            f"  전체 중앙값 {statistics.median(total) / 1000:.2f}초 · 95백분위 {_p95(total) / 1000:.2f}초  "
            f"끊긴 답변 {cuts}건"
        )

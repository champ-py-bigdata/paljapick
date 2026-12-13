"""v2 상담 스트리밍 (SSE) — `POST /api/v2/chat/<sid>/stream` (design.md 8장, agents.md 6장).

요청 본문은 `/messages`와 같다 (`{"message": "…"}`). 응답은 `text/event-stream`:

| 이벤트 | data | 화면 |
|---|---|---|
| `stage` | `{"step": "saju", "label": "사주를 살펴보는 중"}` | 진행 단계 |
| `token` | `{"text": 검사를 통과한 문장, "html": 지금까지의 답변 HTML}` | 말풍선에 이어 붙임 |
| `evidence` | `{"saju_basis": […], "evidence": […]}` | F4 근거 카드 |
| `suggestions` | `["…", …]` | 추천 질문 버튼 |
| `fix` | `{"kind", "before", "after"}` | 관리자(staff)·DEBUG일 때만 보낸다 |
| `done` | `{"message_id", "html", "model", "remaining_today"}` | 끝 (최종 HTML로 말풍선을 바꾼다) |
| `error` | `{"message"}` | 답변을 저장하지도 못했을 때 |

설계와 다른 점 (design.md 8장은 `GET …/stream?q=`):
- **POST로 받는다.** 이 요청은 질문을 저장하고 하루 한도를 쓰는 "상태를 바꾸는" 요청이라 CSRF 검사(S1)를 받아야 하고,
  GET 주소에 질문을 넣으면 서버·프록시 접근 기록에 상담 내용이 남는다. 브라우저 `EventSource`는 GET만 되므로, 화면은
  `fetch` + `ReadableStream`으로 같은 SSE 형식을 읽는다.

동작:
- 그래프는 동기 코드(ORM·LLM SDK)라 **작업 스레드**(크기 제한 있는 풀)에서 돌리고, 이벤트를 `asyncio.Queue`로 넘긴다.
  ASGI 이벤트 루프와 Django의 동기 전용 스레드(`thread_sensitive`)를 20초 가까이 붙잡지 않기 위해서다.
- **답변 저장은 작업 스레드가 한다.** 사용자가 창을 닫아 연결이 끊겨도 그래프는 끝까지 돌고 답변·사용량이 저장된다
  (이미 LLM 비용을 썼고, 다시 열면 대화에 답이 보여야 한다).
- 문장이 하나도 스트리밍되지 않은 답변(Smalltalk·Guardrail·규칙 답변)은 끝에 한 조각으로 보낸다.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor

from asgiref.sync import sync_to_async
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.db import connections
from django.http import StreamingHttpResponse
from django.views.decorators.http import require_POST

from agents.graph import stream_consult
from agents.state import ConsultState

from .markdown import render as render_markdown
from .models import ConversationSession
from .turn import TurnError, finish_turn, read_message, start_turn
from .views import _parse_json, err

logger = logging.getLogger(__name__)

_POOL = ThreadPoolExecutor(max_workers=settings.CHAT_STREAM_WORKERS, thread_name_prefix="chat-stream")


def sse(event: str, data) -> str:
    """SSE 한 덩어리. JSON은 한 줄이라(줄바꿈은 \\n으로 이스케이프) `data:` 한 줄로 충분하다."""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@login_required
@require_POST
async def chat_stream(request, sid):
    received = time.monotonic()
    user = await request.auser()
    try:
        text = read_message(_parse_json(request))
        session, state = await sync_to_async(start_turn)(user, sid, text, streaming=True)
    except TurnError as e:
        return err(e.code, e.message, status=e.status, **e.extra)

    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[str | None] = asyncio.Queue()

    def put(item: str | None) -> None:
        try:
            loop.call_soon_threadsafe(queue.put_nowait, item)
        except RuntimeError:  # 이벤트 루프가 이미 닫혔다 (서버 종료)
            pass

    show_fixes = bool(user.is_staff or settings.DEBUG)
    _POOL.submit(run_turn, session, user, state, put, show_fixes=show_fixes, received=received)

    async def events():
        # 첫 줄을 바로 보내 프록시·브라우저가 응답을 열게 한다 (SSE 주석 줄은 화면이 무시한다)
        yield ": stream\n\n"
        while (item := await queue.get()) is not None:
            yield item

    response = StreamingHttpResponse(events(), content_type="text/event-stream; charset=utf-8")
    response["Cache-Control"] = "no-cache, no-transform"
    response["X-Accel-Buffering"] = "no"  # nginx 계열 프록시가 모아 두지 않게
    return response


def run_turn(
    session: ConversationSession,
    user,
    state: ConsultState,
    put,
    *,
    show_fixes: bool,
    received: float,
) -> None:
    """작업 스레드: 그래프를 돌려 이벤트를 넘기고, 끝나면 답변을 저장해 마지막 이벤트를 보낸다. 마지막에 None."""
    streamed: list[str] = []
    first_ms: int | None = None
    result: ConsultState | None = None
    error: BaseException | None = None
    try:
        for kind, value in stream_consult(state):
            if kind == "result":
                result = value
            elif value.get("type") == "stage":
                put(sse("stage", {"step": value["step"], "label": value["label"]}))
            elif value.get("type") == "sentence":
                streamed.append(value["text"])
                if first_ms is None:
                    first_ms = _ms_since(received)
                put(sse("token", {"text": value["text"], "html": render_markdown("".join(streamed))}))
            elif value.get("type") == "fix" and show_fixes:
                put(sse("fix", value["fix"]))
    except Exception as exc:
        logger.exception("consult graph (stream) failed")
        error = exc
        if streamed:  # 화면에 나간 문장은 그대로 남긴다 (되돌릴 수 없다)
            result = {
                "answer": "".join(streamed),
                "answer_model": "partial",
                "llm_usage": getattr(exc, "llm_usage", None),
            }

    try:
        if not streamed:
            first_ms = _ms_since(received)  # 한 조각 답변은 저장과 함께 바로 보낸다
        timing = {"first_sentence_ms": first_ms, "total_ms": _ms_since(received)}
        _, payload = finish_turn(session, user, result, error, timing=timing)
        if not streamed:  # Smalltalk·Guardrail·규칙 답변·실패 안내
            put(sse("token", {"text": payload["reply"], "html": payload["html"]}))
        put(sse("evidence", {"saju_basis": payload["saju_basis"], "evidence": payload["evidence"]}))
        put(sse("suggestions", payload["suggestions"]))
        put(
            sse(
                "done",
                {
                    "message_id": payload["message_id"],
                    "html": payload["html"],
                    "model": payload["model"],
                    "remaining_today": payload["remaining_today"],
                },
            )
        )
    except Exception:
        logger.exception("consult stream: saving the reply failed")
        put(sse("error", {"message": "답변을 저장하지 못했어요. 잠시 후 다시 시도해 주세요."}))
    finally:
        put(None)
        for conn in connections.all(initialized_only=True):  # 이 작업 스레드의 연결 (풀 스레드는 오래 산다)
            if not conn.in_atomic_block:
                conn.close()


def _ms_since(start: float) -> int:
    return int((time.monotonic() - start) * 1000)

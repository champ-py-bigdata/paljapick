"""진행 단계 이벤트. 스트리밍(stream_mode="custom")일 때만 화면으로 나가고, 아니면 아무 일도 하지 않는다."""

from langgraph.config import get_stream_writer

STAGE_LABELS = {
    "route": "질문을 살펴보는 중",
    "saju": "사주를 살펴보는 중",
    "retrieve": "근거를 찾는 중",
    "counsel": "답변을 쓰는 중",
    "verify": "답변을 확인하는 중",
}


def emit_stage(step: str) -> None:
    try:
        write = get_stream_writer()
    except RuntimeError:  # 그래프 밖에서 노드 함수를 직접 부를 때 (단위 테스트)
        return
    write({"type": "stage", "step": step, "label": STAGE_LABELS.get(step, step)})

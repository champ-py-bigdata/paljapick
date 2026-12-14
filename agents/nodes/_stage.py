"""진행 단계 이벤트. 스트리밍(stream_mode="custom")일 때만 화면으로 나가고, 아니면 아무 일도 하지 않는다."""

from langgraph.config import get_stream_writer

# 화면 문구는 features.md F3 "동작 순서" 표를 따른다
STAGE_LABELS = {
    "route": "질문을 이해하는 중",
    "saju": "사주를 살펴보는 중",
    "retrieve": "관련 해석을 찾는 중",
    "counsel": "답변을 쓰는 중",
    "verify": "답변을 확인하는 중",
}
PAIR_SAJU_LABEL = "두 사람의 사주를 살펴보는 중"  # F8: 함께 보는 사람과의 질문


def emit_stage(step: str, label: str | None = None) -> None:
    try:
        write = get_stream_writer()
    except RuntimeError:  # 그래프 밖에서 노드 함수를 직접 부를 때 (단위 테스트)
        return
    write({"type": "stage", "step": step, "label": label or STAGE_LABELS.get(step, step)})

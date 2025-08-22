# core/services/prompts.py
from typing import List, Dict, Optional, Tuple
from django.db.models import Q
from core.models import Category
from core.models_extra import PromptTemplate  # managed=False 모델

def get_system_and_model(
    category_key: Optional[str],
    fallback_label: str = "일반",
) -> Tuple[List[Dict[str, str]], Optional[str], bool]:
    """
    카테고리별 'system' 메시지와 모델 힌트를 DB 템플릿에서 우선 가져오고,
    없으면 최소한의 중립 라벨 한 줄로 fallback 합니다.

    반환값:
      - msgs:   [{"role":"system", "content":"..."}] 형태의 system 메시지 리스트
      - model_hint: 템플릿에 지정된 모델명(없으면 None)
      - has_db_template: 실제로 DB 템플릿을 적용했는지(있으면 True)
    """
    msgs: List[Dict[str, str]] = []
    model_hint: Optional[str] = None
    has_db_template = False

    # 1) 카테고리 키가 있으면 해당 카테고리의 최신 활성 템플릿을 우선 사용
    if category_key:
        cat = Category.objects.filter(key=category_key).only("id").first()
        if cat:
            t = (
                PromptTemplate.objects
                .filter(Q(category_id=cat.id), Q(is_active=True))
                .order_by("-updated_at")
                .first()
            )
            if t:
                msgs.append({"role": "system", "content": t.template_text})
                mh = (t.model_hint or "").strip()
                model_hint = mh or None
                has_db_template = True

    # 2) 템플릿이 없으면 최소한의 중립 라벨 한 줄로 fallback
    if not msgs and fallback_label:
        msgs.append({"role": "system", "content": f"현재 상담 카테고리: {fallback_label}."})

    return msgs, model_hint, has_db_template
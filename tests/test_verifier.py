"""M3 3단계: Verifier 문장 규칙 + F9 피드백 (agents.md 11장 6단계). LLM은 가짜로 바꾼다."""

import uuid
from datetime import date, time

import pytest
import yaml

from agents.nodes.router import RouterOutput
from agents.nodes.verifier import EMPTY_AFTER_FIX, next_after_verifier, verifier
from agents.state import LuckPeriod, SajuFacts
from agents.verify_rules import apply_fixes, check_facts, check_safety, missing_citation, split_sentences
from core.models import Category, ConversationMessage, ConversationSession, MessageFeedback, SajuReading
from llm.gateway import override_models
from tests.fakes import FakeChat

PILLARS = {"year": "甲戌", "month": "丁卯", "day": "庚子", "hour": "癸未"}
ELEMENTS = {"목": 25.0, "화": 12.5, "토": 25.0, "금": 12.5, "수": 25.0}
LUCK = LuckPeriod(year=2026, month=12, daeun="甲子", seun="丙午", wolun="庚子")


def _saju(unknown_hour=False):
    pillars = {**PILLARS, "hour": None} if unknown_hour else PILLARS
    return SajuFacts(reading_id=1, day_master="庚", pillars=pillars, elements=ELEMENTS, is_stub=False)


def _violations(text, unknown_hour=False):
    caveats = ["시주 미상"] if unknown_hour else []
    return check_facts(text, _saju(unknown_hour), LUCK, caveats) + check_safety(text)


# ── 라벨링한 평가셋 (오탐률 ≤ 5%) ─────────────────────────────────────────
EVAL = yaml.safe_load(open("evals/verifier.yaml", encoding="utf-8"))


def test_eval_set_size():
    assert len(EVAL["ok"]) >= 50 and len(EVAL["bad"]) >= 50


def test_false_positive_rate_at_most_5_percent():
    flagged = [t for t in EVAL["ok"] if _violations(t)]
    assert len(flagged) / len(EVAL["ok"]) <= 0.05, flagged


def test_detection_rate():
    missed = [
        b["text"]
        for b in EVAL["bad"]
        if not any(v.kind == b["kind"] for v in _violations(b["text"], b.get("unknown_hour", False)))
    ]
    assert len(missed) / len(EVAL["bad"]) <= 0.05, missed


# ── 교정 ────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "before, after",
    [
        ("너의 일간은 갑목이야.", "너의 일간은 경금이야."),
        ("일간은 辛이야.", "일간은 庚이야."),
        ("일주는 갑자라서 리더십이 있어.", "일주는 경자라서 리더십이 있어."),
        ("올해 세운은 정미라서 조심해.", "올해 세운은 병오라서 조심해."),
        ("2027년 세운은 무신이야.", "2027년 세운은 정미야."),
        ("무조건 잘 될 거야.", "대체로 잘 될 거야."),
    ],
)
def test_fixable_sentences(before, after):
    [v] = _violations(before)
    assert v.after == after


def test_unfixable_sentences_are_dropped():
    text = "좋은 흐름이야.\n목 기운이 없어서 그래.\n오늘 산책해 봐."
    assert apply_fixes(text, _violations(text)) == "좋은 흐름이야.\n\n오늘 산책해 봐."


def test_split_sentences_and_citation_warning():
    assert split_sentences("하나야. 둘이야!\n- 셋") == ["하나야.", "둘이야!", "- 셋"]
    assert missing_citation("편재가 있어.", 2) and not missing_citation("편재가 있어 [1].", 2)
    assert not missing_citation("편재가 있어.", 0)


# ── 노드 ────────────────────────────────────────────────────────────────
def _state(answer, rewrites=0, model="gpt-x counselor/_base@v2"):
    return {"answer": answer, "answer_model": model, "saju": _saju(), "luck": LUCK, "rewrites": rewrites}


def test_verifier_asks_rewrite_once_then_fixes():
    first = verifier(_state("너의 일간은 갑목이야. 무조건 잘 될 거야."))
    assert not first["verdict"].passed and len(first["verdict"].reasons) == 2
    assert next_after_verifier({**_state(""), **first}) == "rewrite"

    second = verifier(_state("너의 일간은 갑목이야. 명이 짧은 사주야.", rewrites=1))
    assert second["verdict"].passed
    assert second["answer"] == "너의 일간은 경금이야."
    assert [f.kind for f in second["fixes"]] == ["fact", "safety"] and second["fixes"][1].after is None
    assert next_after_verifier({**_state("", rewrites=1), **second}) == "end"


def test_verifier_skips_fixed_replies_and_empties():
    assert verifier(_state("일간은 갑목이야.", model="rule"))["verdict"].passed
    out = verifier(_state("명이 짧은 사주야.", rewrites=1))
    assert out["answer"] == EMPTY_AFTER_FIX


# ── 그래프 + 실행 기록 + F9 ──────────────────────────────────────────────
@pytest.fixture
def money_session(make_user):
    user = make_user("park")
    reading = SajuReading.objects.create(
        user=user, calendar_type="SOLAR", birth_date_input=date(1994, 3, 15), birth_time_input=time(14, 20)
    )
    return ConversationSession.objects.create(
        id=str(uuid.uuid4()), user=user, reading=reading, category=Category.objects.get(key="MONEY")
    )


@pytest.mark.django_db
def test_wrong_fact_is_rewritten_then_fixed_and_traced(client, money_session):
    route = RouterOutput(
        intent="saju_question",
        categories=["SELF"],
        time_text=None,
        year=None,
        month=None,
        search_query="일간",
        needs_memory=False,
        risk_flags=[],
        about_partner=False,
    )
    small = FakeChat(responses=[route.model_dump_json()], model_name="small-x")
    main = FakeChat(responses=["너의 일간은 갑목이야. 오늘은 산책해 봐."], model_name="main-x")
    client.force_login(money_session.user)
    with override_models(main=main, small=small):
        data = client.post(
            f"/api/session/{money_session.id}/messages",
            {"message": "내 일간이 뭐야?"},
            content_type="application/json",
        ).json()

    assert main.calls == 2 and "[다시 쓰기]" in main.user_text(1)  # 한 번 다시 썼고
    assert data["reply"] == "너의 일간은 경금이야. 오늘은 산책해 봐."  # 그래도 틀려서 엔진 값으로 고쳤다
    trace = ConversationMessage.objects.get(id=data["message_id"]).trace
    assert trace["rewrites"] == 1 and trace["fixes"][0]["before"].startswith("너의 일간은 갑목")
    assert trace["route"]["intent"] == "saju_question" and trace["route"]["categories"] == [
        "SELF"
    ]  # LLM 분류
    # 메시지 하나의 LLM 호출 기록: Router(소형) → Counselor → 재작성 Counselor = 3회 (상한 4회)
    assert [(c["label"].split("@")[0], c["model"]) for c in trace["llm"]["detail"]] == [
        ("router/route", "small-x"),
        ("counselor/_base", "main-x"),
        ("counselor/_base", "main-x"),
    ]
    assert "1994" not in str(trace)  # 개인 정보는 기록하지 않는다


@pytest.mark.django_db
def test_feedback_api(client, make_user, money_session):
    msg = ConversationMessage.objects.create(session=money_session, role="assistant", content="답")
    user_msg = ConversationMessage.objects.create(session=money_session, role="user", content="질문")
    url = f"/api/message/{msg.id}/feedback"
    client.force_login(money_session.user)

    def post(u, body):
        return client.post(u, body, content_type="application/json")

    assert post(url, {"rating": "down", "reason": "wrong", "comment": "일간이 틀림"}).status_code == 200
    fb = MessageFeedback.objects.get(message=msg)
    assert (fb.rating, fb.reason, fb.comment) == (-1, "wrong", "일간이 틀림")

    assert post(url, {"rating": "up", "reason": "wrong"}).status_code == 200  # 다시 누르면 바뀐다
    fb.refresh_from_db()
    assert (fb.rating, fb.reason) == (1, "")
    assert MessageFeedback.objects.count() == 1

    assert post(url, {"rating": "meh"}).status_code == 400
    assert post(url, {"rating": "down", "reason": "boring"}).status_code == 400
    assert (
        post(f"/api/message/{user_msg.id}/feedback", {"rating": "up"}).status_code == 404
    )  # 내 질문에는 못 단다

    history = client.get(f"/api/session/{money_session.id}/messages").json()["messages"]
    assert [m["feedback"] for m in history if m["id"] == msg.id] == [1]

    client.force_login(make_user("mallory"))
    assert post(url, {"rating": "down"}).status_code == 404  # 남의 답변에는 못 단다

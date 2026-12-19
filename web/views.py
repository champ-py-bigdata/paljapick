"""화면(템플릿) 뷰.

보안 정리 (platform.md 2장):
- S2: 회원가입에서 비밀번호 검증(validate_password)을 실행한다.
- S3: 로그인 실패 제한은 django-axes가 authenticate() 단계에서 처리한다.
- S5: 회원 탈퇴 시 사주·상담·메시지를 모두 삭제한다 (외래 키 CASCADE).
- 로그인 후 `next`로 외부 사이트에 보내지 않도록 주소를 검사한다.
"""

import logging
import uuid
from datetime import date, time, timedelta

from allauth.account.models import EmailAddress
from axes.helpers import get_client_ip_address
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.mail import EmailMessage
from django.core.validators import validate_email
from django.db import transaction
from django.db.models import OuterRef, Subquery
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from agents import memory_writer
from agents.cards import stem_label
from agents.nodes.saju_analyst import current_luck
from agents.oneliner import get_oneliner
from core.accounts import LOGIN_BACKEND, email_in_use, email_status, verified_email
from core.categories import CATEGORY_GLYPHS, CATEGORY_QUESTIONS, home_topics, normalize_category_key
from core.limits import remaining_today
from core.markdown import render as render_markdown
from core.models import (
    GENDER_CHOICES,
    RELATION_CHOICES,
    Category,
    ConversationMessage,
    ConversationSession,
    SajuReading,
    UserMemory,
)
from core.partner import candidates as partner_candidates
from core.partner import delete_partner, dialog, display_name, sessions_with
from core.privacy import forget_login_records, policy_context
from core.saju import SETTING_FIELDS, apply_analysis, ensure_analysis, self_reading
from core.trial import SAMPLES, TrialUnavailable, create_trial, is_trial
from saju_engine import SajuConfig, seun
from saju_engine.cities import CITIES, DEFAULT_CITY
from saju_engine.engine import STRONG_AT as E_STRONG_AT
from saju_engine.engine import WEAK_AT as E_WEAK_AT
from saju_engine.tables import BRANCH_ELEMENT, BRANCH_KO, STEM_ELEMENT, STEM_KO, main_stem, ten_god
from saju_engine.tables import ELEMENTS as T_ELEMENTS
from web.flow import TEN_GOD_KEYWORDS, flow_for

logger = logging.getLogger(__name__)
User = get_user_model()


def _safe_next(request, fallback="/"):
    nxt = request.POST.get("next") or request.GET.get("next") or ""
    if nxt and url_has_allowed_host_and_scheme(
        nxt, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return nxt
    return fallback


def _parse_birth(post) -> tuple[date | None, time | None, str | None]:
    """폼에서 생년월일·시각을 읽는다. 오류가 있으면 (None, None, 메시지)."""
    raw = (post.get("birth_date_input") or "").strip()
    if not raw:
        y, m, d = (post.get(k, "").strip() for k in ("birth_year", "birth_month", "birth_day"))
        if y and m and d:
            raw = f"{y.zfill(4)}-{m.zfill(2)}-{d.zfill(2)}"
    try:
        yy, mm, dd = (int(x) for x in raw.split("-"))
        birth_date = date(yy, mm, dd)
    except ValueError:
        return None, None, "생년월일 형식이 올바르지 않습니다. (예: 2001-01-23)"
    if not 1900 <= birth_date.year <= 2100:
        return None, None, "1900~2100년 사이의 날짜만 입력할 수 있습니다."

    unknown = bool(post.get("unknown_birth_time") or post.get("birth_time_unknown"))
    raw_time = (post.get("birth_time_input") or post.get("birth_time") or "").strip()
    if not raw_time and (post.get("birth_hour") or "").strip():
        # 등록 화면은 시·분을 따로 고른다
        raw_time = f"{post.get('birth_hour').strip()}:{(post.get('birth_minute') or '0').strip()}"
    birth_time = None
    if raw_time and not unknown:
        try:
            hh, mi = (int(x) for x in raw_time.split(":")[:2])
            birth_time = time(hh, mi)
        except ValueError:
            return None, None, "출생 시각 형식이 올바르지 않습니다. (예: 13:30)"
    return birth_date, birth_time, None


def _calendar_type(post) -> str:
    value = (post.get("calendar_type") or "SOLAR").upper()
    return value if value in ("SOLAR", "LUNAR") else "SOLAR"


def _no_store(response):
    response["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return response


# ── 홈 ───────────────────────────────────────────────────────────────
# 홈에서 적어 둔 주제·질문. 로그인이나 사주 등록을 거쳐 홈으로 돌아오면 다시 채워 준다.
PENDING_CONSULT_KEY = "pending_consult"
# 채팅 화면이 열리자마자 보낼 첫 질문 {"sid": ..., "text": ...}
FIRST_QUESTION_KEY = "consult_first_question"
MAX_QUESTION_LENGTH = 2000  # 메시지 API와 같은 상한


def home_page(request):
    pending = request.session.get(PENDING_CONSULT_KEY) or {}
    # 로그인 뒤에는 "내 사주(乙木 · 己未 대운)를 근거로 답해 드려요" (design v6 홈)
    basis = ""
    if request.user.is_authenticated:
        reading = self_reading(request.user)
        if reading:
            basis = " · ".join(p.removesuffix(" 일간") for p in _basis_parts(reading))
    return render(
        request,
        "core/home.html",
        {
            "topics": home_topics(),
            "pending_category": pending.get("category", ""),
            "pending_question": pending.get("question", ""),
            "max_question_length": MAX_QUESTION_LENGTH,
            "basis": basis,
        },
    )


@require_POST
def start_consult(request):
    """홈의 주제 + 첫 질문으로 상담을 시작한다.

    로그인 전이거나 사주가 없으면 적어 둔 내용을 세션에 남기고 로그인·등록 화면으로 보낸다.
    """
    key = normalize_category_key(request.POST.get("category") or "")
    category = Category.objects.filter(key=key, is_active=True).first() if key else None
    question = (request.POST.get("question") or "").strip()
    if not category or not question:
        messages.error(request, "주제를 고르고 질문을 적어 주세요.")
        return redirect("web:home")
    if len(question) > MAX_QUESTION_LENGTH:
        messages.error(request, f"질문은 {MAX_QUESTION_LENGTH}자 이내로 적어 주세요.")
        return redirect("web:home")

    pending = {"category": category.key.lower(), "question": question}
    if not request.user.is_authenticated:
        request.session[PENDING_CONSULT_KEY] = pending
        messages.info(request, "로그인하면 적어 둔 질문으로 바로 상담을 시작할 수 있어요.")
        return redirect(f"{reverse('web:login')}?next={reverse('web:home')}")

    reading = self_reading(request.user)  # 다른 사람 사주로 상담이 열리지 않게 본인 사주만
    if not reading:
        request.session[PENDING_CONSULT_KEY] = pending
        messages.info(request, "상담 전에 사주 정보를 먼저 등록해 주세요. 적어 둔 질문은 홈에 남겨 둘게요.")
        return redirect("web:reading_new")

    sess = ConversationSession.objects.create(
        id=str(uuid.uuid4()), user=request.user, category=category, reading=reading
    )
    memory_writer.on_new_session(request.user.id, sess.id)  # 이전 상담을 기억으로 (F5)
    request.session.pop(PENDING_CONSULT_KEY, None)
    request.session["consult_session_id"] = sess.id
    request.session["consult_category"] = category.key
    request.session[FIRST_QUESTION_KEY] = {"sid": sess.id, "text": question}
    return redirect("web:chat_sid", sid=sess.id)


# ── 계정 ─────────────────────────────────────────────────────────────
@never_cache
@require_http_methods(["GET", "POST"])
def login_view(request):
    if request.user.is_authenticated:
        return redirect("/")
    if request.method == "POST":
        user = authenticate(
            request,
            username=request.POST.get("username") or "",
            password=request.POST.get("password") or "",
        )
        if user:
            login(request, user, backend=LOGIN_BACKEND)
            return redirect(_safe_next(request))
        messages.error(request, "아이디 또는 비밀번호가 올바르지 않습니다.")
    return _no_store(render(request, "accounts/login.html"))


@never_cache
@require_http_methods(["GET", "POST"])
def signup_view(request):
    if request.user.is_authenticated:
        return redirect("/")
    if request.method != "POST":
        return _no_store(render(request, "accounts/signup.html"))
    # 가입은 계정만 만든다. 출생 정보는 가입 직후 "내 사주 등록" 화면에서 받는다 (F1).
    # (예전 가입 폼처럼 생년월일을 함께 보내면 사주도 같이 만든다)

    post = request.POST
    username = (post.get("username") or "").strip()
    email = (post.get("email") or "").strip()
    password = post.get("password") or ""
    password2 = post.get("password2") or password

    def fail(msg):
        messages.error(request, msg)
        return _no_store(render(request, "accounts/signup.html", status=400))

    if not username or not password:
        return fail("아이디/비밀번호를 입력해주세요.")
    if len(username) > 150:
        return fail("아이디가 너무 깁니다.")
    if password != password2:
        return fail("비밀번호가 일치하지 않습니다.")
    if User.objects.filter(username=username).exists():
        return fail("이미 존재하는 아이디입니다.")
    if email:
        try:
            validate_email(email)
        except ValidationError:
            return fail("이메일 주소 형식이 올바르지 않습니다.")
        if email_in_use(email):
            return fail(
                "이미 가입에 쓰인 이메일입니다. 비밀번호를 잊었다면 로그인 화면에서 재설정할 수 있어요."
            )
    try:
        validate_password(password, user=User(username=username, email=email))
    except ValidationError as e:
        return fail(" ".join(e.messages))

    birth_date, birth_time, birth_error = _parse_birth(post)

    with transaction.atomic():
        user = User.objects.create_user(username=username, email=email, password=password)
        # allauth 이메일 목록에 올린다 (인증 전). 인증 메일은 트랜잭션이 끝난 뒤 보낸다
        address = (
            EmailAddress.objects.create(user=user, email=email, primary=True, verified=False)
            if email
            else None
        )
        if birth_date and not birth_error:
            reading = SajuReading.objects.create(
                user=user,
                target_type="SELF",
                calendar_type=_calendar_type(post),
                birth_date_input=birth_date,
                birth_time_input=birth_time,
            )
            try:
                apply_analysis(reading)
            except ValueError:  # 없는 음력 날짜: 계정만 만들고 등록 화면에서 다시 받는다
                reading.delete()
                birth_error = "없는 날짜"

    login(request, user, backend=LOGIN_BACKEND)
    if address:
        _send_confirmation(request, address, signup=True)
    if birth_date and not birth_error:
        return redirect("web:reading_mine")
    messages.success(request, "가입했어요. 이제 내 사주를 등록해 주세요.")
    return redirect("web:reading_new")


@never_cache
@require_http_methods(["GET", "POST"])
def trial_view(request):
    """체험 계정 (platform.md 3장): 예시 사주를 고르면 임시 계정으로 바로 로그인한다.

    홈에서 적어 둔 질문(PENDING_CONSULT_KEY)은 로그인 뒤에도 세션에 남아 홈에 다시 채워진다.
    """
    if request.user.is_authenticated:
        return redirect("web:home")
    if request.method == "POST":
        try:
            user = create_trial(request.POST.get("sample") or "", get_client_ip_address(request))
        except TrialUnavailable as e:
            messages.error(request, str(e))
        else:
            login(request, user, backend=LOGIN_BACKEND)
            messages.success(request, "체험 계정을 만들었어요. 주제를 고르고 바로 물어보세요.")
            return redirect("web:home")
    return _no_store(
        render(
            request,
            "accounts/trial.html",
            {
                "samples": SAMPLES,
                "trial_days": settings.TRIAL_DAYS,
                "trial_limit": settings.TRIAL_DAILY_MESSAGE_LIMIT,
            },
        )
    )


def _send_confirmation(request, address, *, signup=False) -> bool:
    try:
        address.send_confirmation(request, signup=signup)
    except Exception:  # 메일 서버 오류가 가입·화면을 막지 않게
        logger.exception("email confirmation send failed (user=%s)", address.user_id)
        return False
    return True


@login_required
def profile_view(request):
    from allauth.socialaccount.models import SocialAccount

    providers = {"google": "구글", "kakao": "카카오"}
    social = [
        providers.get(p, p)
        for p in SocialAccount.objects.filter(user=request.user).values_list("provider", flat=True)
    ]
    return render(
        request,
        "accounts/profile.html",
        {
            "email": email_status(request.user),
            "social": social,
            "has_password": request.user.has_usable_password(),
        },
    )


@login_required
@require_POST
def resend_verification(request):
    """내 정보 화면의 "확인 메일 다시 보내기". allauth 도입 전에 가입했으면 이메일 목록 행을 먼저 만든다."""
    user = request.user
    if not user.email:
        messages.error(request, "등록된 이메일이 없어요.")
        return redirect("web:profile")
    address = EmailAddress.objects.filter(user=user, email__iexact=user.email).first()
    if address is None:
        address = EmailAddress.objects.create(user=user, email=user.email, primary=True, verified=False)
    if address.verified:
        messages.info(request, "이미 확인한 이메일이에요.")
    elif _send_confirmation(request, address):
        messages.success(request, f"{address.email}(으)로 확인 메일을 보냈어요. 메일의 링크를 열어 주세요.")
    else:
        messages.error(request, "메일을 보내지 못했어요. 잠시 뒤 다시 시도해 주세요.")
    return redirect("web:profile")


@require_http_methods(["GET", "POST"])
def logout_view(request):
    logout(request)
    return redirect("/")


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def delete_account(request):
    """회원 탈퇴 (S5). 비밀번호를 다시 확인한 뒤 계정과 관련 데이터를 모두 지운다."""
    trial = is_trial(request.user)  # 체험 계정은 비밀번호가 없으므로 확인 없이 끝낸다
    # 소셜 로그인만 쓰는 사람도 비밀번호가 없다: 대신 "모두 지워진다"는 확인 체크를 받는다
    has_password = request.user.has_usable_password()
    if request.method == "POST":
        if not trial and has_password and not request.user.check_password(request.POST.get("password") or ""):
            messages.error(request, "비밀번호가 올바르지 않습니다.")
        elif not trial and not has_password and request.POST.get("confirm") != "1":
            messages.error(request, "탈퇴하려면 확인란에 체크해 주세요.")
        else:
            user = request.user
            logout(request)
            forget_login_records(user.get_username())
            user.delete()  # 사주·세션·메시지·기억·메일 대기열·소셜 연결·이메일은 CASCADE로 함께 삭제
            messages.success(
                request,
                "체험을 끝냈어요. 모든 기록을 지웠어요."
                if trial
                else "탈퇴가 완료되었습니다. 모든 데이터를 삭제했어요.",
            )
            return redirect("/")
    return render(request, "accounts/delete_account.html", {"is_trial": trial, "has_password": has_password})


# ── 옛 카테고리 화면 ─────────────────────────────────────────────────
def categories_page(request):
    """옛 카테고리 화면 주소. 주제는 홈에서 고른다 (design v6 "상담하기" = 홈)."""
    return redirect("web:home")


def _basis_parts(reading: SajuReading) -> list[str]:
    """상담 근거 한 줄에 쓰는 ["庚金 일간", "甲子 대운"]. 계산 결과가 없으면 빈 목록."""
    raw = ensure_analysis(reading)
    if not (raw and raw.get("day_master")):
        return []
    parts = [f"{stem_label(raw['day_master'])} 일간"]
    daeun = current_luck(raw, timezone.localdate(), with_month=False).daeun
    if daeun:
        parts.append(f"{daeun} 대운")
    return parts


def _chat_subtitle(reading: SajuReading) -> str:
    """상담 화면 제목 아래 한 줄: "내 사주 · 庚金 일간 · 甲子 대운" (design v6)."""
    who = "내 사주" if reading.target_type == "SELF" else (reading.name or "함께 볼 사람")
    return " · ".join([who, *_basis_parts(reading)])


def _partners(user, current_id: int | None) -> list[dict]:
    """+ 메뉴 "함께 볼 사람 불러오기" 목록 (design v6, F8). 동의를 확인하고 등록한 사람만."""
    out = []
    for r in partner_candidates(user).order_by("-created_at")[:10]:
        dm = (r.raw_result or {}).get("day_master")
        detail = [r.get_relation_display() or "함께 볼 사람"]
        if dm:
            detail.append(f"{stem_label(dm)} 일간")
        detail.append(f"{r.birth_date_input.year}년 {r.birth_date_input.month}월")
        out.append(
            {
                "id": r.id,
                "name": r.name or "이름 없음",
                "initial": (r.name or "?")[:1],
                "detail": " · ".join(detail),
                "current": r.id == current_id,
            }
        )
    return out


@login_required
def chatbot(request, sid=None):
    """상담 화면 (features.md F3·F4·F9, design v6 "상담"). 대화는 /api/session/<sid>/messages로 주고받는다."""
    if not sid:
        latest = ConversationSession.objects.filter(user=request.user).order_by("-started_at").first()
        return redirect("web:chat_sid", sid=latest.id) if latest else redirect("web:home")
    session = (
        ConversationSession.objects.filter(id=sid, user=request.user)
        .select_related("category", "reading", "partner_reading")
        .first()
    )
    if session is None:
        messages.error(request, "상담 세션을 찾을 수 없습니다.")
        return redirect("web:home")

    first = request.session.get(FIRST_QUESTION_KEY) or {}
    first_question = ""
    if first.get("sid") == sid:
        first_question = first.get("text", "")
        del request.session[FIRST_QUESTION_KEY]  # 새로고침해도 다시 보내지 않게 한 번만 넘긴다

    label = session.category.label
    ctx = {
        "sid": sid,
        "session": session,
        "title": f"{label} 상담",
        "glyph": CATEGORY_GLYPHS.get(session.category.key, "八"),
        "subtitle": _chat_subtitle(session.reading)
        if session.reading
        else "사주를 등록하면 사주를 근거로 답해요",
        "started": session.started_at,
        "is_open": session.status == "OPEN",
        "remaining_today": remaining_today(request.user),
        "partners": _partners(request.user, session.partner_reading_id),
        "partner": (
            {"id": session.partner_reading_id, "name": display_name(session.partner_reading)}
            if session.partner_reading
            else None
        ),
        "first_question": first_question,
        "starter": CATEGORY_QUESTIONS.get(session.category.key, ""),
        "max_length": 2000,
    }
    return render(request, "core/chatbot.html", ctx)


@login_required
def my_sessions_page(request):
    last_message = (
        ConversationMessage.objects.filter(
            session=OuterRef("pk"), is_deleted=False, role__in=("user", "assistant")
        )
        .order_by("-created_at")
        .values("content")[:1]
    )
    sessions = (
        ConversationSession.objects.filter(user=request.user)
        .select_related("category")
        .annotate(last_message=Subquery(last_message))
        .order_by("-started_at")[:50]
    )
    return render(request, "core/my_sessions.html", {"sessions": sessions})


SUMMARY_EMAIL_INTERVAL = timedelta(minutes=10)  # 같은 요약 메일을 연달아 보내지 않게


def _own_session_or_404(request, sid) -> ConversationSession:
    return get_object_or_404(
        ConversationSession.objects.select_related("category", "reading"), id=sid, user=request.user
    )


@login_required
@require_GET
def session_summary(request, sid):
    """상담 요약 (F6, features.md F3 "요약은 상담 기록 화면에서 본다").

    요약은 화면의 버튼이 /api/consult(summarize)로 만들어 세션에 저장하고, 여기서는 저장된 것을 보여 준다.
    구조화 리포트(`session.report`)가 있으면 네 칸으로, 옛 요약은 글 그대로 보여 준다. PDF는 브라우저 인쇄로 저장한다.
    """
    session = _own_session_or_404(request, sid)
    talk = dialog(session.messages.filter(is_deleted=False))  # 함께 보기 알림·카드는 세지 않는다 (F8)
    message_count = talk.count()
    ctx = {
        "session": session,
        "title": f"{session.category.label} 상담",
        "glyph": CATEGORY_GLYPHS.get(session.category.key, "八"),
        "message_count": message_count,
        "summary_html": render_markdown(session.summary, citations=False),
        "report": session.report if session.summary and session.report else None,
        "stale": bool(
            session.summary
            and session.summary_updated_at
            and talk.filter(created_at__gt=session.summary_updated_at).exists()
        ),
        "email": verified_email(request.user),
        "is_trial": is_trial(request.user),
    }
    return render(request, "core/session_summary.html", ctx)


@login_required
@require_POST
def session_summary_email(request, sid):
    """저장된 요약을 인증된 이메일로 보낸다 (platform.md 3장 "이메일 인증").

    화면이 보낸 글이 아니라 서버에 저장된 요약만 보낸다.
    """
    session = _own_session_or_404(request, sid)
    back = redirect("web:session_summary", sid=sid)
    if not session.summary:
        messages.error(request, "먼저 요약을 만들어 주세요.")
        return back
    to_email = verified_email(request.user)
    if not to_email:
        messages.error(
            request, "확인된 이메일이 있어야 요약을 받을 수 있어요. 내 정보에서 이메일을 확인해 주세요."
        )
        return back
    now = timezone.now()
    if session.email_sent_at and now - session.email_sent_at < SUMMARY_EMAIL_INTERVAL:
        messages.info(request, "방금 요약을 보냈어요. 메일함을 확인해 주세요.")
        return back
    body = (
        f"{session.category.label} 상담 ({timezone.localtime(session.started_at):%Y-%m-%d %H:%M})\n\n"
        f"{session.summary}\n\n"
        "사주 상담은 참고용이에요. 중요한 결정은 전문가와 꼭 상의하세요.\n— 팔자픽"
    )
    try:
        EmailMessage(
            "[팔자픽] 상담 리포트" if session.report else "[팔자픽] 상담 요약", body, to=[to_email]
        ).send()
    except Exception:
        logger.exception("summary email failed")
        messages.error(request, "메일을 보내지 못했어요. 잠시 후 다시 시도해 주세요.")
        return back
    session.email_sent_at = now
    session.save(update_fields=["email_sent_at"])
    messages.success(request, f"{to_email}(으)로 요약을 보냈어요.")
    return back


# ── 사주 입력·조회 ───────────────────────────────────────────────────
@login_required
@require_http_methods(["GET", "POST"])
def reading_new(request):
    if is_trial(request.user):
        # 체험 계정에는 실제 출생 정보를 받지 않는다 (platform.md 3장 "개인정보 입력 없음")
        messages.info(request, "체험 계정은 예시 사주로만 상담해요. 내 사주로 보려면 회원가입해 주세요.")
        return redirect("web:reading_mine")
    target_type = (request.POST.get("target_type") or request.GET.get("target") or "SELF").upper()
    if target_type not in ("SELF", "OTHER"):
        target_type = "SELF"

    my_reading = (
        SajuReading.objects.filter(user=request.user, target_type="SELF").order_by("-created_at").first()
    )
    ctx = {
        "target_type": target_type,
        # 처음 열 때는 모델 기본값(조후·궁성 켬)으로 스위치를 채운다
        "form": request.POST if request.method == "POST" else {"johu_gungseong": True},
        "years": range(timezone.localdate().year, 1899, -1),
        "months": range(1, 13),
        "days": range(1, 32),
        "hours": range(24),
        "minutes": range(60),
        "genders": GENDER_CHOICES,
        "relations": RELATION_CHOICES,
        "cities": list(CITIES),
        "has_my_reading": bool(my_reading),
    }

    if request.method == "POST":
        fields, error = _parse_profile(request.POST, target_type)
        birth_date, birth_time, birth_error = _parse_birth(request.POST)
        error = error or birth_error
        if error:
            messages.error(request, error)
            return render(request, "saju/register.html", ctx, status=400)

        if target_type == "OTHER":
            # 함께 볼 사람의 계산 설정은 내 사주와 같게 적용한다 (F1)
            for key in SETTING_FIELDS:
                fields[key] = bool(my_reading and getattr(my_reading, key))
            fields["consent_at"] = timezone.now()

        try:
            with transaction.atomic():
                reading = SajuReading.objects.create(
                    user=request.user,
                    target_type=target_type,
                    calendar_type=_calendar_type(request.POST),
                    birth_date_input=birth_date,
                    birth_time_input=birth_time,
                    **fields,
                )
                apply_analysis(reading)
        except ValueError as e:
            messages.error(request, str(e))
            return render(request, "saju/register.html", ctx, status=400)
        if target_type == "SELF" and request.session.get(PENDING_CONSULT_KEY):
            messages.success(request, "사주를 등록했어요. 적어 둔 질문으로 상담을 시작해 보세요.")
            return redirect("web:home")
        return redirect(reverse("web:reading_detail", args=[reading.id]))

    return render(request, "saju/register.html", ctx)


def _parse_city(post) -> str | None:
    """태어난 도시. 빈 값·서울은 ""(기본 서울), 목록에 없으면 None."""
    city = (post.get("birth_city") or "").strip()
    if not city or city == DEFAULT_CITY:
        return ""
    return city if city in CITIES else None


def _parse_profile(post, target_type: str) -> tuple[dict, str | None]:
    """등록 화면의 이름·성별·윤달·관계·계산 설정을 읽는다. 오류가 있으면 ({}, 메시지)."""
    name = (post.get("name") or "").strip()
    if not name:
        return {}, "이름 또는 닉네임을 적어 주세요."
    if len(name) > 20:
        return {}, "이름 또는 닉네임은 20자 이내로 적어 주세요."
    gender = (post.get("gender") or "").upper()
    if gender not in dict(GENDER_CHOICES):
        return {}, "성별을 골라 주세요."
    if not post.get("unknown_birth_time") and not (post.get("birth_hour") or post.get("birth_time")):
        return {}, "태어난 시간을 고르거나 '시간을 몰라요'를 켜 주세요."
    city = _parse_city(post)
    if city is None:
        return {}, "태어난 도시를 목록에서 골라 주세요."
    fields = {
        "name": name,
        "gender": gender,
        "is_leap_month": _calendar_type(post) == "LUNAR" and bool(post.get("is_leap_month")),
        "birth_city": city,
    }
    if target_type == "OTHER":
        relation = (post.get("relation") or "").upper()
        if relation not in dict(RELATION_CHOICES):
            return {}, "나와의 관계를 골라 주세요."
        if not post.get("consent"):
            return {}, "함께 볼 사람의 출생 정보를 쓰려면 동의가 필요해요."
        fields["relation"] = relation
    else:
        for key in SETTING_FIELDS:
            fields[key] = bool(post.get(key))
    return fields, None


@login_required
def reading_mine(request):
    qs = SajuReading.objects.filter(user=request.user).order_by("-created_at")
    target = qs.filter(target_type="SELF").first() or qs.first()
    if not target:
        return redirect(reverse("web:reading_new"))
    return redirect(reverse("web:reading_detail", args=[target.id]))


@login_required
@ensure_csrf_cookie  # 한 줄 풀이 요청(reading.js)이 쓴다
def reading_detail(request, rid: int):
    reading = get_object_or_404(SajuReading, id=rid, user=request.user)
    people = SajuReading.objects.filter(user=request.user).order_by("target_type", "-created_at")
    raw = ensure_analysis(reading)
    ratio = reading.elements_ratio or {}
    ten_gods = reading.ten_gods_ratio or {}
    ctx = {
        "reading": reading,
        "people": people,
        "cities": list(CITIES),
        "session_count": sessions_with(reading).count() if reading.target_type == "OTHER" else 0,
        "facts": raw,
        "elements": [
            {"name": name, "hanja": hanja, "css": css, "value": ratio.get(name, 0)}
            for name, hanja, css in ELEMENTS
        ],
        "ten_gods": sorted(
            ({"name": k, "value": v} for k, v in ten_gods.items() if v), key=lambda g: -g["value"]
        ),
        "ten_gods_max": max(ten_gods.values(), default=0) or 1,
    }
    if raw:
        ctx.update(_chart_context(raw))
        if reading.true_solar:
            ctx["config_line"] += f" · 출생지 {reading.birth_city or DEFAULT_CITY}"
        ctx.update(_element_views(raw, ratio))
        # F2 한 줄 풀이: 저장된 것이 없으면 화면을 먼저 보여 주고 스크립트가 따로 만들어 온다 (LLM 기다림 없이)
        ctx["oneliner"] = get_oneliner(reading, generate=False)
    return render(request, "saju/reading_detail.html", ctx)


@login_required
def reading_flow(request, rid: int):
    """F7 운세 흐름 타임라인. 구간마다 확장·유지·정비와 한 줄 설명, 본인 사주면 "이 시기 상담하기"."""
    reading = get_object_or_404(SajuReading, id=rid, user=request.user)
    raw = ensure_analysis(reading)
    if raw is None:
        messages.error(request, "출생 정보로 사주를 계산할 수 없어 운세 흐름을 보여 드릴 수 없어요.")
        return redirect("web:reading_detail", rid=reading.id)
    flow = flow_for(raw, timezone.localdate())
    for row in ("daeun", "seun", "wolun"):
        for p in flow[row]:
            p["stem_char"] = _char(p["stem"], p["stem_god"])
            p["branch_char"] = _char(p["branch"], p["branch_god"])
    return render(
        request,
        "saju/flow.html",
        {
            "reading": reading,
            "flow": flow,
            "can_consult": reading.target_type == "SELF",
            "max_question_length": MAX_QUESTION_LENGTH,
        },
    )


@login_required
@require_POST
def reading_delete(request, rid: int):
    """함께 볼 사람의 사주를 지운다 (개인정보처리방침, F8 "제3자 삭제"). 그 사람을 불러온 상담과 그 상담에서 만든
    기억도 함께 지운다 (`core.partner.delete_partner`).

    내 사주는 지우지 않는다: 상담의 기준이라서, 지우려면 탈퇴한다.
    """
    reading = get_object_or_404(SajuReading, id=rid, user=request.user, target_type="OTHER")
    if request.POST.get("confirm") != "1":
        messages.error(request, "지우려면 확인란에 체크해 주세요.")
        return redirect("web:reading_detail", rid=reading.id)
    who = f"{reading.name}님의" if reading.name else "함께 볼 사람의"
    delete_partner(reading)
    messages.success(request, f"{who} 출생 정보와 그 사람을 함께 본 상담을 지웠어요.")
    return redirect("web:reading_mine")


@login_required
@require_POST
def reading_oneliner(request, rid: int):
    """F2 AI 한 줄 풀이를 만들어(이미 있으면 저장된 것을) JSON으로 돌려준다."""
    reading = get_object_or_404(SajuReading, id=rid, user=request.user)
    line = get_oneliner(reading)
    if line is None:
        return JsonResponse({"error": "no_facts"}, status=404)
    return JsonResponse({"text": line.text, "source": line.source})


@login_required
@require_POST
def reading_city(request, rid: int):
    """태어난 도시 바꾸기 (사람마다). 시태양시를 켠 경우에만 계산이 달라지므로 그때만 다시 계산한다."""
    reading = get_object_or_404(SajuReading, id=rid, user=request.user)
    city = _parse_city(request.POST)
    back = redirect(reverse("web:reading_detail", args=[reading.id]) + "#settings")
    if city is None:
        messages.error(request, "태어난 도시를 목록에서 골라 주세요.")
        return back
    if city == reading.birth_city:
        return back
    old_hour = ((reading.raw_result or {}).get("hour") or {}).get("text")
    reading.birth_city = city
    reading.save(update_fields=["birth_city"])
    shown = city or DEFAULT_CITY
    if not reading.true_solar:
        messages.success(
            request, f"태어난 도시를 {shown}(으)로 바꿨어요. 시태양시를 켜면 이 도시로 계산해요."
        )
        return back
    try:
        apply_analysis(reading)
    except ValueError:
        logger.warning("reading_city: cannot compute reading %s", reading.id)
    new_hour = ((reading.raw_result or {}).get("hour") or {}).get("text")
    if old_hour and new_hour and old_hour != new_hour:
        messages.warning(
            request,
            f"태어난 도시를 {shown}(으)로 바꿨어요. 시주가 {old_hour}에서 {new_hour}(으)로 바뀌었어요.",
        )
    else:
        messages.success(request, f"태어난 도시를 {shown}(으)로 바꿨어요. 시주는 그대로예요.")
    return back


@login_required
@require_POST
def reading_settings(request, rid: int):
    """계산 설정 바꾸기. 함께 볼 사람의 설정은 내 사주를 따르므로 내 사주에서만 바꾸고, 모두 다시 계산한다."""
    reading = get_object_or_404(SajuReading, id=rid, user=request.user, target_type="SELF")
    new = {key: bool(request.POST.get(key)) for key in SETTING_FIELDS}
    changed = any(getattr(reading, k) != v for k, v in new.items())
    if changed:
        old_day = (reading.raw_result or {}).get("day", {}).get("text")
        old_dm = (reading.raw_result or {}).get("day_master")
        with transaction.atomic():
            for r in SajuReading.objects.filter(user=request.user):
                for k, v in new.items():
                    setattr(r, k, v)
                r.save(update_fields=list(new))
                try:
                    apply_analysis(r)
                except ValueError:
                    logger.warning("reading_settings: cannot compute reading %s", r.id)
        reading.refresh_from_db()
        new_day = (reading.raw_result or {}).get("day", {}).get("text")
        if old_day and new_day and old_day != new_day:
            text = f"계산 설정을 바꿨어요. 일주가 {old_day}에서 {new_day}(으)로 바뀌었어요."
            new_dm = (reading.raw_result or {}).get("day_master")
            stale = (
                UserMemory.objects.filter(user=request.user, saju_dependent=True, day_master=old_dm).count()
                if old_dm and new_dm != old_dm
                else 0
            )
            if stale:  # design.md 4.4·F5: 이전 일간으로 해석한 기억은 검색에서 빠진다
                text += f" 이전 일간으로 해석한 상담 기억 {stale}개는 이제 상담에 쓰지 않아요."
            messages.warning(request, text)
        else:
            messages.success(request, "계산 설정을 바꿨어요.")
    return redirect(reverse("web:reading_detail", args=[reading.id]))


def privacy(request):
    """개인정보처리방침 (platform.md 4장 고지). 위탁처·보관 기간은 설정에서 읽어 실제 동작과 맞춘다."""
    return render(request, "privacy.html", policy_context())


def calc_rules(request):
    """팔자픽 계산 기준 공개 (design.md 4.1·4.3)."""
    from saju_engine import engine as E

    return render(
        request,
        "saju/calc_rules.html",
        {
            "strong_at": E.STRONG_AT,
            "weak_at": E.WEAK_AT,
            "points": E.STRENGTH_POINTS,
            "root_weight": E.ROOT_WEIGHT,
            "month_weight": E.GUNGSEONG_MONTH_WEIGHT,
            "johu_points": E.JOHU_POINTS,
            "joseup_points": E.JOSEUP_POINTS,
            "engine_version": E.ENGINE_VERSION,
        },
    )


# 화면에 붙이는 짧은 핵심어 (design v4 "내 사주"). 해석 문장이 아니라 명리에서 흔히 쓰는 고정 낱말이라
# LLM 없이 같은 값을 보여 준다. 풀어 쓴 해석은 한 줄 풀이·상담에서 한다.
ELEMENT_KEYWORDS = {
    "목": "성장 · 시작",
    "화": "표현 · 열정",
    "토": "안정 · 중재",
    "금": "결단 · 원칙",
    "수": "지혜 · 유연함",
}
SEUN_YEARS = 5  # 세운: 올해부터 5년 (design v4)


def _element_views(raw: dict, applied: dict) -> dict:
    """F2 오행 토글: 8글자 개수 ↔ 지장간 가중 (features.md F2 ②). 해석 보정을 켰으면 "보정 적용"도.

    applied는 저장된 비율(계산 설정을 따른 값, 상담에 쓰는 값)이다.
    """
    from saju_engine.engine import Pillar, element_ratio

    pillars = {
        k: Pillar(raw[k]["stem"], raw[k]["branch"]) if raw.get(k) else None
        for k in ("year", "month", "day", "hour")
    }
    counts = dict.fromkeys(T_ELEMENTS, 0)
    for p in pillars.values():
        if p:
            counts[STEM_ELEMENT[p.stem]] += 1
            counts[BRANCH_ELEMENT[p.branch]] += 1
    simple, _ = element_ratio(pillars, "simple")
    hidden, _ = element_ratio(pillars, "hidden_weighted")

    def rows(ratio):
        return [
            {
                "name": name,
                "hanja": hanja,
                "css": css,
                "value": ratio.get(name, 0),
                "count": counts[name],
                "keyword": ELEMENT_KEYWORDS[name],
            }
            for name, hanja, css in ELEMENTS
        ]

    views = [
        {"key": "count", "label": "8글자 개수", "rows": rows(simple), "total": sum(counts.values())},
        {"key": "hidden", "label": "지장간 포함", "rows": rows(hidden)},
    ]
    if raw.get("element_notes"):
        # 상담에 쓰는 비율(지장간 + 해석 보정)을 먼저 보여 준다 (1.2.0부터 조후·궁성 기본)
        views.insert(0, {"key": "applied", "label": "보정 적용", "rows": rows(applied)})
    return {"element_views": views, "pentagon": _pentagon(rows(applied))}


def _pentagon(rows: list[dict]) -> dict:
    """상생(실선, 바깥 고리)·상극(점선, 별 모양) 오각형. 점 크기는 상담에 쓰는 비율."""
    import math

    cx, cy, r = 120, 116, 84
    nodes = []
    for i, row in enumerate(rows):  # 목 → 화 → 토 → 금 → 수: 시계 방향이 상생 순서
        a = math.radians(-90 + 72 * i)
        nodes.append(
            {
                **row,
                "x": round(cx + r * math.cos(a), 1),
                "y": round(cy + r * math.sin(a), 1),
                "size": round(14 + row["value"] * 0.32, 1),
            }
        )
    ring = [(nodes[i], nodes[(i + 1) % 5]) for i in range(5)]  # 상생
    star = [(nodes[i], nodes[(i + 2) % 5]) for i in range(5)]  # 상극
    return {"nodes": nodes, "generate": ring, "control": star}


ELEMENT_CSS = {"목": "el-wood", "화": "el-fire", "토": "el-earth", "금": "el-metal", "수": "el-water"}
PILLAR_LABELS = [("hour", "시주"), ("day", "일주"), ("month", "월주"), ("year", "연주")]


def _char(c: str, god: str | None = None) -> dict:
    el = STEM_ELEMENT.get(c) or BRANCH_ELEMENT.get(c)
    ko = STEM_KO.get(c) or BRANCH_KO.get(c)
    return {"char": c, "ko": ko, "element": el, "css": ELEMENT_CSS[el], "god": god}


def _chart_context(raw: dict) -> dict:
    """명식표·대운·세운·신강약 화면용 값 (calc_json["raw"]에서)."""
    columns = []
    for key, label in PILLAR_LABELS:
        p = raw.get(key)
        if not p:
            columns.append({"key": key, "label": label, "empty": True})
            continue
        gods = raw["pillar_ten_gods"][key]
        columns.append(
            {
                "key": key,
                "label": label,
                "me": key == "day",
                "stem": _char(p["stem"], gods["stem"]),
                "branch": _char(p["branch"], gods["branch"]),
                "hidden": [_char(h) for h in raw["hidden_stems"][key]],
                "stage": raw["twelve_stages"][key],
            }
        )

    this_year = timezone.localdate().year
    today = timezone.localdate().isoformat()
    daeun = []
    periods = raw.get("daeun") or []
    for n, d in enumerate(periods):
        nxt = periods[n + 1]["start"] if n + 1 < len(periods) else "9999"
        daeun.append(
            {
                "year": int(d["start"][:4]),
                "age": d["start_age"],
                "stem": _char(d["pillar"]["stem"], d["ten_god_stem"]),
                "branch": _char(d["pillar"]["branch"], d["ten_god_branch"]),
                "current": d["start"] <= today < nxt,
                "end_year": int(nxt[:4]) - 1 if nxt != "9999" else None,
                "keyword": TEN_GOD_KEYWORDS.get(d["ten_god_stem"], ""),
            }
        )
    dm = raw["day_master"]
    seun_rows = []
    for y in range(this_year, this_year + SEUN_YEARS):
        p = seun(y)
        stem_god = ten_god(dm, p.stem)
        seun_rows.append(
            {
                "year": y,
                "now": y == this_year,
                "stem": _char(p.stem, stem_god),
                "branch": _char(p.branch, ten_god(dm, main_stem(p.branch))),
                "keyword": TEN_GOD_KEYWORDS.get(stem_god, ""),
            }
        )
    detail = raw["strength_detail"]
    alt = raw.get("jasi_alternative")
    current = next((d for d in daeun if d["current"]), None)
    return {
        "daeun_now": current,
        "daeun_next": daeun[daeun.index(current) + 1] if current and current is not daeun[-1] else None,
        # 신강·신약 눈금: 0~100점 위 판정 경계 (팔자픽 기준, design.md 4.1)
        "strength_scale": {
            "weak_at": E_WEAK_AT,
            "strong_at": E_STRONG_AT,
            "pos": max(0, min(100, detail["total"])),
            "mid_width": E_STRONG_AT - E_WEAK_AT,
        },
        "columns": columns,
        "daeun": daeun,
        "daeun_forward": raw.get("daeun_forward"),
        "seun": seun_rows,
        "strength": raw["strength"],
        "strength_detail": detail,
        "yongsin": raw.get("yongsin"),
        "strength_groups": [
            {
                "label": label,
                "where": where,
                "ok": detail[flag],
                "points": sum(i["points"] for i in detail["items"] if i["label"] == label),
                "max": sum(i["max_points"] for i in detail["items"] if i["label"] == label),
                "chars": "".join(i["char"] for i in detail["items"] if i["label"] == label),
                "note": " · ".join(i["note"] for i in detail["items"] if i["label"] == label and i["note"]),
            }
            for label, where, flag in (
                ("득령", "월지", "deukryeong"),
                ("득지", "일지", "deukji"),
                ("득세", "나머지", "deukse"),
            )
        ],
        "day_master": _char(dm),
        "relations": raw.get("relations") or [],
        "jasi_alternative": alt["day"]["text"] if alt else None,
        "element_notes": raw.get("element_notes") or [],
        "config_line": SajuConfig(**raw["config"]).describe(),
        "caveats": raw.get("caveats") or [],
    }


# 오행: 이름, 한자, CSS 클래스 (tokens.css의 오행 5색)
ELEMENTS = [
    ("목", "木", "el-wood"),
    ("화", "火", "el-fire"),
    ("토", "土", "el-earth"),
    ("금", "金", "el-metal"),
    ("수", "水", "el-water"),
]

# web/views.py — FINAL (safe kwargs preview + required field diagnostics + int category_id support)

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.utils import timezone
from django.urls import reverse
from django.views.decorators.http import require_GET
from django.conf import settings
from django.core.mail import EmailMessage
from django.db import models, transaction, IntegrityError
from django.apps import apps  # ← 추가
from datetime import date
import json

# 🔧 로깅/정규식
import logging, re
logger = logging.getLogger(__name__)

# ✅ 모델 임포트
from core.models import ConversationSession, SajuReading
from .utils import build_chat_context  # 최신 사주+카테고리 컨텍스트 빌더


# 안전한 프리뷰(메시지/로그에 노출 가능하도록 마스킹/축약)
def _safe_preview(d: dict, maxlen: int = 140) -> dict:
    redact = {"password", "token", "api_key", "email"}
    out = {}
    for k, v in d.items():
        if k in redact:
            out[k] = "***"
        else:
            s = str(v)
            out[k] = (s[:maxlen] + "…") if len(s) > maxlen else s
    return out


# ======================================================================
# Home
# ======================================================================
def home_page(request):
    return render(request, "core/home.html")


# ======================================================================
# Accounts
# ======================================================================
def login_view(request):
    if request.user.is_authenticated:
        return redirect("/")
    if request.method == "POST":
        username = request.POST.get("username") or ""
        password = request.POST.get("password") or ""
        user = authenticate(request, username=username, password=password)
        if user:
            login(request, user)
            next_url = request.GET.get("next") or request.POST.get("next") or "/"
            return redirect(next_url)
        messages.error(request, "아이디 또는 비밀번호가 올바르지 않습니다.")
    response = render(request, "accounts/login.html")
    response["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response["Pragma"] = "no-cache"
    response["Expires"] = "0"
    return response


def signup_view(request):
    """
    회원가입 시 입력된 정보로 '내(SELF)' 사주 리딩을 1건 자동 생성.
    """
    if request.user.is_authenticated:
        return redirect("/")
    if request.method == "POST":
        from django.contrib.auth.models import User
        username = (request.POST.get("username") or "").strip()
        password = (request.POST.get("password") or "").strip()
        password2 = (request.POST.get("password2") or "").strip()
        email = (request.POST.get("email") or "").strip()

        if not username or not password:
            messages.error(request, "아이디/비밀번호를 입력해주세요.")
        elif password != password2:
            messages.error(request, "비밀번호가 일치하지 않습니다.")
        elif User.objects.filter(username=username).exists():
            messages.error(request, "이미 존재하는 아이디입니다.")
        else:
            user = User.objects.create_user(username=username, email=email, password=password)

            birth_date_input = (request.POST.get("birth_date_input") or "").strip()
            if not birth_date_input:
                y = (request.POST.get("birth_year") or "").strip()
                m = (request.POST.get("birth_month") or "").strip()
                d = (request.POST.get("birth_day") or "").strip()
                if y and m and d:
                    birth_date_input = f"{y.zfill(4)}-{m.zfill(2)}-{d.zfill(2)}"

            birth_time_input = (request.POST.get("birth_time_input") or "").strip()
            unknown = bool(request.POST.get("unknown_birth_time"))
            calendar_type = (request.POST.get("calendar_type") or "SOLAR").upper()

            try:
                birth_date_obj = None
                if birth_date_input:
                    yy, mm, dd = [int(x) for x in birth_date_input.split("-")]
                    birth_date_obj = date(yy, mm, dd)
                obj = SajuReading.objects.create(
                    user_id=user.id,
                    target_type="SELF",
                    calendar_type=calendar_type,
                    birth_date_input=birth_date_obj,
                    birth_time_input=(None if unknown else (birth_time_input or None)),
                    summary_text="(가입 시 자동 생성된 첫 결과)",
                    created_at=timezone.now(),
                )
                try:
                    payload = {
                        "target_type": "SELF",
                        "calendar_type": calendar_type,
                        "birth_date": (birth_date_input or None),
                        "birth_time": (None if unknown else (birth_time_input or None)),
                        "user_id": user.id,
                    }
                    data = None
                    api_url = getattr(settings, "SAJU_API_URL", None)
                    timeout = int(getattr(settings, "SAJU_API_TIMEOUT", 15))
                    if api_url:
                        import requests
                        resp = requests.post(api_url, json=payload, timeout=timeout)
                        resp.raise_for_status()
                        data = resp.json()
                    else:
                        data = {
                            "elements_ratio": {"목": 25, "화": 25, "토": 25, "금": 15, "수": 10},
                            "ten_gods_ratio": {"비견": 20, "겁재": 10, "식신": 15, "상관": 15, "정재": 20, "편재": 10, "정관": 5, "편관": 5},
                            "summary": "대체로 토기운이 안정적으로 깔려 있고 재성·식상 조화가 양호합니다.",
                            "model_version": "stub-1.0",
                            "raw": {"debug": "stub"},
                        }
                    elements_ratio = data.get("elements_ratio") or data.get("elements") or {}
                    ten_gods_ratio  = data.get("ten_gods_ratio") or data.get("ten_gods") or {}
                    summary_text    = data.get("summary") or ""
                    model_version   = data.get("model_version") or "v1"
                    if hasattr(obj, "set_analysis"):
                        obj.set_analysis(
                            elements_ratio=elements_ratio,
                            ten_gods_ratio=ten_gods_ratio,
                            summary_text=summary_text,
                            raw_result=data,
                            model_version=model_version,
                            save=True,
                        )
                    else:
                        calc = dict(obj.calc_json or {})
                        calc["elements_ratio"] = elements_ratio
                        calc["ten_gods_ratio"] = ten_gods_ratio
                        calc["raw"] = data
                        calc["computed_at"] = timezone.now().isoformat(timespec="seconds")
                        obj.calc_json = calc
                        obj.summary_text = summary_text
                        obj.model_version = model_version
                        obj.save(update_fields=["calc_json", "summary_text", "model_version"])
                except Exception:
                    pass
            except Exception:
                pass

            messages.success(request, "회원가입이 완료되었습니다. 로그인 해주세요.")
            return redirect("web:login")

    response = render(request, "accounts/signup.html")
    response["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response["Pragma"] = "no-cache"
    response["Expires"] = "0"
    return response


@login_required(login_url="/login")
def profile_view(request):
    return render(request, "accounts/profile.html")


@login_required(login_url="/login")
def logout_view(request):
    logout(request)
    return redirect("/")


# ======================================================================
# Core pages
# ======================================================================
@login_required(login_url="/login")
def categories_page(request):
    return render(request, "core/categories.html")


# ✅ 사용할 수 있는 카테고리 목록(슬러그)
ALLOWED_CATS = {"love","money","career","health","self","mind","future","decide","reading"}


@login_required(login_url="/login")
@require_GET
def choose_category(request, cat: str):
    """
    카테고리 선택 시:
      1) 최신 SajuReading(있으면) 연결해 ConversationSession 생성
      2) 세션/카테고리 값을 Django session에도 저장
      3) /chat/<sid>/ 로 리다이렉트
    """
    cat = (cat or "").strip().lower()
    if cat not in ALLOWED_CATS:
        messages.error(request, "유효하지 않은 카테고리입니다.")
        return redirect("web:categories")

    # 최신 사주 리딩(없어도 동작)
    reading = (
        SajuReading.objects
        .filter(user_id=request.user.id)
        .only("id")
        .order_by("-created_at")
        .first()
    )

    base_kwargs = {
        "user_id": request.user.id,
        "reading_id": (reading.id if reading else None),
    }

    # ───────── ConversationSession 필드 스캔 (FK/Char/Integer) ─────────
    fk_field = None
    char_field = None
    int_category_field = None  # ← 정수형 category_id 지원

    # 이름이 category인 필드 먼저
    try:
        f = ConversationSession._meta.get_field("category")
        if getattr(f, "many_to_one", False) and getattr(f, "remote_field", None):
            fk_field = f
        elif isinstance(f, models.CharField):
            char_field = f
    except Exception:
        pass

    # FK 후보 탐색
    if fk_field is None:
        for f in ConversationSession._meta.local_fields:
            if getattr(f, "many_to_one", False) and getattr(f, "remote_field", None):
                model_name = f.remote_field.model.__name__.lower()
                col = (getattr(f, "column", "") or "").lower()
                if ("category" in model_name) or (col == "category_id"):
                    fk_field = f
                    break

    # CharField 후보 탐색
    if fk_field is None and char_field is None:
        for f in ConversationSession._meta.local_fields:
            if isinstance(f, models.CharField):
                name = f.name.lower()
                col = (getattr(f, "column", "") or "").lower()
                if ("category" in name) or (col == "category"):
                    char_field = f
                    break

    # 정수형 category_id 탐색
    if fk_field is None and char_field is None and int_category_field is None:
        for f in ConversationSession._meta.local_fields:
            if isinstance(f, (models.IntegerField, models.BigIntegerField)):
                name = f.name.lower()
                col = (getattr(f, "column", "") or "").lower()
                if name == "category_id" or col == "category_id":
                    int_category_field = f
                    break

    def resolve_category_id_from_any_model(cat_slug: str):
        """
        앱 레지스트리에서 'category'스러운 모델을 찾아 slug/code/key/name로
        조회(또는 생성)하고 id를 돌려준다. 실패 시 None.
        """
        for Model in apps.get_models():
            mname = Model.__name__.lower()
            if "category" not in mname:
                continue
            # 조회용 필드 우선순위
            query = None
            if hasattr(Model, "slug"):
                query = {"slug": cat_slug}
            elif hasattr(Model, "code"):
                query = {"code": cat_slug.upper()}
            elif hasattr(Model, "key"):
                query = {"key": cat_slug.upper()}
            elif hasattr(Model, "name"):
                query = {"name__iexact": cat_slug}
            if query is None:
                continue

            try:
                obj = Model.objects.filter(**query).only("id").first()
                if obj:
                    return obj.id
                # 생성 시 필드 구성
                create_fields = {}
                if hasattr(Model, "slug"):
                    create_fields["slug"] = cat_slug
                if hasattr(Model, "code"):
                    create_fields["code"] = cat_slug.upper()
                if hasattr(Model, "key"):
                    create_fields["key"] = cat_slug.upper()
                if hasattr(Model, "name"):
                    create_fields.setdefault("name", cat_slug.title())
                if create_fields:
                    with transaction.atomic():
                        obj = Model.objects.create(**create_fields)
                        return obj.id
            except Exception:
                # 다른 후보 모델 계속 시도
                continue
        return None

    def attach_category(kwargs):
        # 1) FK 경로
        if fk_field is not None:
            CategoryModel = fk_field.remote_field.model
            obj = None
            if hasattr(CategoryModel, "slug"):
                obj = CategoryModel.objects.filter(slug=cat).only("id").first()
            if obj is None and hasattr(CategoryModel, "code"):
                obj = CategoryModel.objects.filter(code=cat.upper()).only("id").first()
            if obj is None and hasattr(CategoryModel, "key"):
                obj = CategoryModel.objects.filter(key=cat.upper()).only("id").first()
            if obj is None and hasattr(CategoryModel, "name"):
                obj = CategoryModel.objects.filter(name__iexact=cat).only("id").first()

            if obj is None:
                create_fields = {}
                if hasattr(CategoryModel, "slug"):
                    create_fields["slug"] = cat
                if hasattr(CategoryModel, "code"):
                    create_fields["code"] = cat.upper()
                if hasattr(CategoryModel, "key"):
                    create_fields["key"] = cat.upper()
                if hasattr(CategoryModel, "name"):
                    create_fields.setdefault("name", cat.title())
                try:
                    with transaction.atomic():
                        if create_fields:
                            obj = CategoryModel.objects.create(**create_fields)
                except Exception:
                    obj = CategoryModel.objects.only("id").first()

            if obj:
                kwargs[fk_field.name] = obj

        # 2) CharField 경로
        elif char_field is not None:
            kwargs[char_field.name] = cat.upper()

        # 3) 정수형 category_id 경로
        elif int_category_field is not None:
            cid = resolve_category_id_from_any_model(cat)
            if cid:
                kwargs[int_category_field.name] = cid

        return kwargs

    # ── 1차: 카테고리/타임스탬프 채워서 생성 ──
    create_kwargs = attach_category(dict(base_kwargs))

    # 필요한 타임스탬프 필드 보강(started_at/created_at 등)
    now = timezone.now()
    for fname in ("started_at", "created_at"):
        try:
            f = ConversationSession._meta.get_field(fname)
        except Exception:
            f = None
        if f and not getattr(f, "auto_now", False) and not getattr(f, "auto_now_add", False):
            if fname not in create_kwargs or create_kwargs[fname] is None:
                create_kwargs[fname] = now

    logger.debug("ConversationSession kwargs preview: %s", _safe_preview(create_kwargs))

    # 필수 필드 진단 도우미
    def required_fields(model):
        req = []
        for f in model._meta.local_fields:
            if f.primary_key:
                continue
            if getattr(f, "auto_now", False) or getattr(f, "auto_now_add", False):
                continue
            try:
                has_default = f.has_default()
            except Exception:
                has_default = getattr(f, "default", models.fields.NOT_PROVIDED) is not models.fields.NOT_PROVIDED
            if not getattr(f, "null", True) and not has_default:
                req.append(f)
        return req

    try:
        with transaction.atomic():
            sess = ConversationSession.objects.create(**create_kwargs)

    except IntegrityError as e:
        # 필수 필드/누락 목록 계산
        req = required_fields(ConversationSession)
        missing = []
        for f in req:
            if f.name not in create_kwargs or create_kwargs[f.name] is None:
                missing.append(f.name)

        logger.error("ConversationSession IntegrityError: %s", e, exc_info=True)
        logger.error("required(not null, no default)=%s", [
            {
                "name": f.name,
                "type": f.__class__.__name__,
                "null": getattr(f, "null", True),
                "choices": bool(getattr(f, "choices", None)),
                "rel": (getattr(getattr(f, "remote_field", None), "model", None).__name__
                        if getattr(f, "remote_field", None) else None),
            } for f in req
        ])
        logger.error("missing=%s", missing)
        logger.error("final kwargs=%r", _safe_preview(create_kwargs))

        # category_id가 여전히 없으면 관리자 안내 메시지 강화
        extra = ""
        if "category_id" in missing:
            extra = " (카테고리 테이블에 레코드가 없을 수 있습니다. 관리자에서 기본 카테고리를 1개 이상 만들어 주세요.)"

        msg = "세션 생성에 실패했습니다."
        if settings.DEBUG and missing:
            msg += f" (필수 값 누락: {', '.join(missing)})"
        msg += extra

        if settings.DEBUG and request.user.is_superuser:
            msg += f" | kwargs={_safe_preview(create_kwargs)}"

        messages.error(request, msg)
        return redirect("web:categories")

    except Exception as e:
        logger.exception("ConversationSession unexpected error: %s | kwargs=%s",
                         e, _safe_preview(create_kwargs))
        msg = "세션 생성 중 알 수 없는 오류가 발생했습니다."
        if settings.DEBUG and request.user.is_superuser:
            msg += f" | kwargs={_safe_preview(create_kwargs)}"
        messages.error(request, msg)
        return redirect("web:categories")

    # 성공
    sid = str(sess.id)
    request.session["consult_session_id"] = sid
    request.session["consult_category"] = cat.upper()

    try:
        return redirect("web:chat_sid", sid=sid)       # <str:sid>
    except Exception:
        return redirect("web:chat_sid_uuid", sid=sid)  # <uuid:sid>


@login_required(login_url="/login")
def chatbot(request, sid=None):
    ctx = {"sid": sid}
    ctx.update(build_chat_context(request.user, request.session))
    return render(request, "core/chatbot.html", ctx)


@login_required(login_url="/login")
def my_sessions_page(request):
    return render(request, "core/my_sessions.html")


@login_required(login_url="/login")
def consult_result_page(request):
    return render(request, "core/consult_result.html")


@login_required(login_url="/login")
def send_summary_email(request):
    if request.method != "POST":
        return redirect("consult:consult_result")

    summary = (request.POST.get("summary") or "").strip()
    if not summary:
        messages.error(request, "보낼 요약이 없습니다.")
        return redirect("consult:consult_result")

    user_email = (request.user.email or "").strip()
    if not user_email:
        messages.error(request, "계정에 이메일이 등록되어 있지 않습니다. 프로필에서 이메일을 추가해 주세요.")
    else:
        try:
            EmailMessage("[팔자픽] 상담 요약", summary, to=[user_email]).send()
        except Exception as e:
            messages.error(request, f"이메일 전송 실패: {e}")
        else:
            messages.success(request, "상담 요약을 이메일로 보냈습니다.")
    return redirect("consult:consult_result")


# ======================================================================
# Saju: input / mine / detail
# ======================================================================
@login_required(login_url="/login")
def reading_new(request):
    if request.method == "POST":
        target_type = (request.POST.get("target_type") or "SELF").upper()
        calendar_type = (request.POST.get("calendar_type") or "SOLAR").upper()
        birth_date = (request.POST.get("birth_date_input") or "").strip()
        birth_time = (request.POST.get("birth_time_input") or "").strip()
        birth_time_unknown = bool(request.POST.get("birth_time_unknown"))

        try:
            y, m, d = [int(x) for x in birth_date.split("-")]
            birth_date_obj = date(y, m, d)
        except Exception:
            messages.error(request, "생년월일 형식이 올바르지 않습니다. (예: 2001-01-23)")
            ctx = {"target_type": target_type}
            return render(request, "saju/new_mansae.html", ctx)

        obj = SajuReading.objects.create(
            user_id=request.user.id,
            target_type=target_type,
            calendar_type=calendar_type,
            birth_date_input=birth_date_obj,
            birth_time_input=(None if birth_time_unknown else (birth_time or None)),
            summary_text="(시연용) 입력값 기반 사주 결과입니다.",
            created_at=timezone.now(),
        )

        try:
            payload = {
                "target_type": target_type,
                "calendar_type": calendar_type,
                "birth_date": birth_date,
                "birth_time": (None if birth_time_unknown else (birth_time or None)),
                "user_id": request.user.id,
            }
            data = None
            api_url = getattr(settings, "SAJU_API_URL", None)
            timeout = int(getattr(settings, "SAJU_API_TIMEOUT", 15))
            if api_url:
                import requests
                resp = requests.post(api_url, json=payload, timeout=timeout)
                resp.raise_for_status()
                data = resp.json()
            else:
                data = {
                    "elements_ratio": {"목": 25, "화": 25, "토": 25, "금": 15, "수": 10},
                    "ten_gods_ratio": {"비견": 20, "겁재": 10, "식신": 15, "상관": 15, "정재": 20, "편재": 10, "정관": 5, "편관": 5},
                    "summary": "대체로 토기운이 안정적으로 깔려 있고 재성·식상 조화가 양호합니다.",
                    "model_version": "stub-1.0",
                    "raw": {"debug": "stub"},
                }

            elements_ratio = data.get("elements_ratio") or data.get("elements") or {}
            ten_gods_ratio = data.get("ten_gods_ratio") or data.get("ten_gods") or {}
            summary_text   = data.get("summary") or ""
            model_version  = data.get("model_version") or "v1"

            if hasattr(obj, "set_analysis"):
                obj.set_analysis(
                    elements_ratio=elements_ratio,
                    ten_gods_ratio=ten_gods_ratio,
                    summary_text=summary_text,
                    raw_result=data,
                    model_version=model_version,
                    save=True,
                )
            else:
                calc = dict(obj.calc_json or {})
                calc["elements_ratio"] = elements_ratio
                calc["ten_gods_ratio"] = ten_gods_ratio
                calc["raw"] = data
                calc["computed_at"] = timezone.now().isoformat(timespec="seconds")
                obj.calc_json = calc
                obj.summary_text = summary_text
                obj.model_version = model_version
                obj.save(update_fields=["calc_json", "summary_text", "model_version"])

        except Exception as e:
            import logging
            logging.getLogger(__name__).exception("SAJU compute failed: %s", e)

        return redirect(reverse("web:reading_detail", args=[obj.id]))

    target = (request.GET.get("target") or "SELF").upper()
    ctx = {"target_type": target}
    return render(request, "saju/new_mansae.html", ctx)


@login_required(login_url="/login")
def reading_mine(request):
    qs = (
        SajuReading.objects
        .filter(user_id=request.user.id)
        .order_by("-created_at")
    )
    latest_self = qs.filter(target_type="SELF").first()
    target = latest_self or qs.first()
    if not target:
        return redirect(reverse("web:reading_new"))
    return redirect(reverse("web:reading_detail", args=[target.id]))


@login_required(login_url="/login")
def reading_detail(request, rid: int):
    reading = get_object_or_404(SajuReading, id=rid, user_id=request.user.id)
    v = (request.GET.get("v") or "1").strip()
    if reading.target_type == "OTHER":
        tpl = "saju/mansae_other_table2.html" if v == "2" else "saju/mansae_other_table1.html"
    else:
        tpl = "saju/mansae_self_table2.html" if v == "2" else "saju/mansae_self_table1.html"
    elements = getattr(reading, "elements_ratio", None)
    ten      = getattr(reading, "ten_gods_ratio", None)
    ctx = {
        "reading": reading,
        "elements_json": json.dumps(elements or {}),
        "ten_gods_json": json.dumps(ten or {}),
    }
    return render(request, tpl, ctx)
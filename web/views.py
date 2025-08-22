# web/views.py
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.utils import timezone

from core.models import SajuReading


# ----------------------------------------------------------------------
# Home
# ----------------------------------------------------------------------
def home_page(request):
    """
    Home is public. The center yin-yang button on the template checks
    /api/guard/status and routes to /login, /categories, or /reading/new.
    Template: web/templates/core/home.html
    """
    return render(request, "core/home.html")


# ----------------------------------------------------------------------
# Accounts (templates under web/templates/accounts/)
# ----------------------------------------------------------------------
def login_view(request):
    if request.user.is_authenticated:
        return redirect("/")

    if request.method == "POST":
        username = request.POST.get("username") or ""
        password = request.POST.get("password") or ""
        user = authenticate(request, username=username, password=password)
        if user:
            login(request, user)
            next_url = request.GET.get("next") or "/"
            return redirect(next_url)
        messages.error(request, "아이디 또는 비밀번호가 올바르지 않습니다.")
    return render(request, "accounts/login.html")


def signup_view(request):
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
            login(request, user)
            return redirect("/reading/new")
    return render(request, "accounts/signup.html")


@login_required(login_url="/login")
def profile_view(request):
    # Minimal profile page; extend as needed.
    return render(request, "accounts/profile.html")


@login_required(login_url="/login")
def logout_view(request):
    # Allow both GET/POST for simplicity in this phase.
    logout(request)
    return redirect("/")


# ----------------------------------------------------------------------
# Core pages (templates under web/templates/core/)
# ----------------------------------------------------------------------
@login_required(login_url="/login")
def categories_page(request):
    return render(request, "core/categories.html")


@login_required(login_url="/login")
def chat_page(request, sid: str):
    # The template name is chatbot.html
    return render(request, "core/chatbot.html", {"sid": sid})


@login_required(login_url="/login")
def my_sessions_page(request):
    return render(request, "core/my_sessions.html")


# ----------------------------------------------------------------------
# Saju: input / mine / detail (templates under web/templates/saju/)
# ----------------------------------------------------------------------
@login_required(login_url="/login")
def reading_new(request):
    """
    Minimal input -> create SajuReading
    Template: saju/new_mansae.html
    Expected POST names (minimal form version):
      - target_type: SELF | OTHER
      - calendar_type: SOLAR | LUNAR
      - birth_date_input: YYYY-MM-DD
      - birth_time_input: HH:MM (optional)
      - birth_time_unknown: "1" if unknown (optional)
    """
    if request.method == "POST":
        target_type = (request.POST.get("target_type") or "SELF").upper()
        calendar_type = (request.POST.get("calendar_type") or "SOLAR").upper()
        birth_date = (request.POST.get("birth_date_input") or "").strip()
        birth_time = (request.POST.get("birth_time_input") or "").strip()
        birth_time_unknown = bool(request.POST.get("birth_time_unknown"))

        from datetime import date
        try:
            y, m, d = [int(x) for x in birth_date.split("-")]
            birth_date_obj = date(y, m, d)
        except Exception:
            messages.error(request, "생년월일 형식이 올바르지 않습니다. (예: 2001-01-23)")
            return render(request, "saju/new_mansae.html")

        SajuReading.objects.create(
            user_id=request.user.id,
            target_type=target_type,
            calendar_type=calendar_type,
            birth_date_input=birth_date_obj,
            birth_time_input=(None if birth_time_unknown else (birth_time or None)),
            birth_time_unknown=birth_time_unknown,
            summary_text="(시연용) 입력값 기반 사주 결과입니다.",
            created_at=timezone.now(),
        )
        return redirect("/reading/mine")

    return render(request, "saju/new_mansae.html")


@login_required(login_url="/login")
def reading_mine(request):
    """
    Redirect to the latest reading detail.
    If none exists, go to /reading/new.
    """
    latest = (SajuReading.objects
              .filter(user_id=request.user.id)
              .order_by("-created_at")
              .first())
    if not latest:
        return redirect("/reading/new")
    return redirect(f"/reading/{latest.id}")


@login_required(login_url="/login")
def reading_detail(request, rid: int):
    """
    Detail view with template switching:
      - SELF  -> mansae_self_table1.html (default) or *_table2.html with ?v=2
      - OTHER -> mansae_other_table1.html (default) or *_table2.html with ?v=2
    """
    reading = get_object_or_404(SajuReading, id=rid, user_id=request.user.id)
    v = (request.GET.get("v") or "1").strip()

    if reading.target_type == "OTHER":
        tpl = "saju/mansae_other_table2.html" if v == "2" else "saju/mansae_other_table1.html"
    else:
        tpl = "saju/mansae_self_table2.html" if v == "2" else "saju/mansae_self_table1.html"

    ctx = {
        "reading": reading,
    }
    return render(request, tpl, ctx)
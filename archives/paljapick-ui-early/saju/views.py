import json
from datetime import time as dtime

from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.http import JsonResponse, HttpResponseBadRequest
from django.shortcuts import render, redirect

from .forms import OnetimeSajuForm
from .mansae_service import calculate_mansae
from .models import UserSaju


# ─────────────────────────────
# 내 사주 (회원 정보 기반) - 계산 후 2페이지 흐름
# ─────────────────────────────
@login_required
def my_mansae(request):
    # 이전 결과/플래그 초기화
    for k in ("my_mansae_result", "my_mansae_step1_done", "my_mansae_step2_done", "chat_unlocked"):
        request.session.pop(k, None)

    u = request.user
    birth_time = u.birth_time or dtime(0, 0)
    result_obj = calculate_mansae(u.name, u.birth_date, birth_time, u.gender, u.calendar_type)
    request.session["my_mansae_result"] = result_obj.__dict__
    return redirect("saju:mine_table1")


@login_required
def my_mansae_table1(request):
    result = request.session.get("my_mansae_result")
    if not result:
        return redirect("saju:mine")
    request.session["my_mansae_step1_done"] = True
    return render(request, "saju/mansae_self_table1.html", {"result": result})


@login_required
def my_mansae_table2(request):
    result = request.session.get("my_mansae_result")
    if not result:
        return redirect("saju:mine")

    request.session["my_mansae_step2_done"] = True

    # 사용자 사주 스냅샷 저장/갱신
    profile, _ = UserSaju.objects.get_or_create(user=request.user)
    profile.result = result
    profile.save()

    request.session["chat_unlocked"] = True
    return render(request, "saju/mansae_self_table2.html", {"result": result})


# ─────────────────────────────
# 타인 사주 (한 번 입력) - 입력 페이지 + 2페이지 결과
# ─────────────────────────────
@login_required
def new_mansae(request):
    if request.method == "POST":
        form = OnetimeSajuForm(request.POST)
        if form.is_valid():
            cd = form.cleaned_data

            # 계산
            result_obj = calculate_mansae(
                cd["name"], cd["birth_date"], cd["birth_time"], cd["gender"], cd["calendar_type"]
            )

            # 세션에 "입력값 + 계산요약" 저장
            payload = result_obj.__dict__.copy()
            payload.update({
                "name": cd["name"],
                "birth_date": str(cd["birth_date"]),
                "birth_time": cd["birth_time"].strftime("%H:%M") if cd.get("birth_time") else "",
                "gender": cd["gender"],
                "calendar_type": cd["calendar_type"],
            })
            request.session["other_mansae_result"] = payload

            return redirect("saju:other_table1")
    else:
        form = OnetimeSajuForm()

    return render(request, "saju/new_mansae.html", {"form": form})


@login_required
def other_mansae_table1(request):
    result = request.session.get("other_mansae_result")
    if not result:
        return redirect("saju:new")
    return render(request, "saju/mansae_other_table1.html", {"result": result})


@login_required
def other_mansae_table2(request):
    result = request.session.get("other_mansae_result")
    if not result:
        return redirect("saju:new")
    return render(request, "saju/mansae_other_table2.html", {"result": result})


# ─────────────────────────────
# (스텁) API 엔드포인트 — 팀원분 연동 시 교체
# ─────────────────────────────
@login_required
@require_POST
def api_mansae(request):
    try:
        data = json.loads(request.body.decode("utf-8"))
    except Exception:
        return HttpResponseBadRequest("invalid json")
    return JsonResponse({"ok": True, "echo": data})
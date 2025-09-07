from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect

def home(request):
    chat_unlocked = bool(
        request.session.get("my_mansae_step1_done") and request.session.get("my_mansae_step2_done")
    )
    return render(request, "core/home.html", {"chat_unlocked": chat_unlocked})

@login_required
def chatbot(request):
    # 게이트: 내 사주 표1/표2 모두 열람해야 접근 가능
    if not (request.session.get("my_mansae_step1_done") and request.session.get("my_mansae_step2_done")):
        return redirect("saju:mine")
    return render(request, "core/chatbot.html")
# accounts/views.py
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, LogoutView
from django.shortcuts import render, redirect

from .forms import SignupForm, EmailAuthenticationForm, ProfileUpdateForm


class EmailLoginView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = EmailAuthenticationForm
    # 로그인 성공 후 이동은 settings.LOGIN_REDIRECT_URL = "core:home" 를 사용


class DoLogoutView(LogoutView):
    # 로그아웃 후 이동은 settings.LOGOUT_REDIRECT_URL = "core:home" 를 사용
    next_page = "core:home"


def signup(request):
    if request.method == "POST":
        form = SignupForm(request.POST)
        if form.is_valid():
            user = form.save()
            # 회원가입 직후 자동 로그인(원하면 제거 가능)
            login(request, user)
            return redirect("core:home")
        # 폼 에러 시 그대로 폼 렌더
        return render(request, "accounts/signup.html", {"form": form})
    else:
        form = SignupForm()
        return render(request, "accounts/signup.html", {"form": form})


@login_required
def profile(request):
    """
    프로필 수정: 저장 후 홈으로 리다이렉트 (PRG 패턴)
    """
    if request.method == "POST":
        form = ProfileUpdateForm(request.POST, instance=request.user)
        if form.is_valid():
            form.save()
            return redirect("core:home")  # ✅ 저장 후 홈으로
        # 폼 에러 시 폼과 함께 다시 렌더
        return render(request, "accounts/profile.html", {"form": form})
    else:
        form = ProfileUpdateForm(instance=request.user)
        return render(request, "accounts/profile.html", {"form": form})
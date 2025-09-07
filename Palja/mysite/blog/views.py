from django.shortcuts import render

# 기존 페이지 뷰들
def dashboard_page(request):
    return render(request, "blog/dashboard.html")

def saju_page(request):
    return render(request, "blog/saju.html")

def consult_page(request):
    return render(request, "blog/consult.html")

def categories_page(request):
    return render(request, "blog/categories.html")

# ====== [추가] consult_result 전용 CSRF 쿠키 보장 뷰 ======
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.generic import TemplateView

@method_decorator(ensure_csrf_cookie, name="dispatch")
class ConsultResultView(TemplateView):
    """
    consult_result 페이지 접근 시 CSRF 쿠키를 확실히 심어준다.
    프런트에서 fetch로 POST 보낼 때 X-CSRFToken을 넣으면 403/리다이렉트 방지 가능.
    """
    template_name = "blog/consult_result.html"

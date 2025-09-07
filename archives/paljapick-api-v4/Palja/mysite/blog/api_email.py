# app/api_email.py
import json
from django.conf import settings
from django.http import JsonResponse
from django.utils.html import strip_tags
from django.template.loader import render_to_string
from django.core.mail import EmailMultiAlternatives
from django.views import View
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from django.contrib.auth.decorators import login_required

@method_decorator([login_required, csrf_protect], name="dispatch")
class SendSummaryEmail(View):
    """
    POST /api/send_summary_email/
    body: { category: str, summary: str, profile: dict|null }
    - 수신자: 로그인한 사용자(request.user.email)
    - profile은 화면에는 숨김이지만 있으면 메일 본문에 포함 (없어도 전송 가능)
    """
    def post(self, request):
        try:
            payload = json.loads(request.body.decode("utf-8"))
            category = (payload.get("category") or "-").strip()
            summary  = (payload.get("summary") or "").strip()
            profile  = payload.get("profile") or {}

            if not summary:
                return JsonResponse({"error":"요약이 비어있습니다."}, status=400)

            to_email = (request.user.email or "").strip()
            if not to_email:
                return JsonResponse({"error":"계정에 이메일이 없습니다. 프로필에서 이메일을 등록해주세요."}, status=400)

            subject = f"[팔자픽] 상담 요약 ({category})"
            context = {"category": category, "summary": summary, "profile": profile, "user": request.user}
            html_content = render_to_string("email/consult_summary.html", context)
            text_content = strip_tags(html_content)

            msg = EmailMultiAlternatives(
                subject=subject,
                body=text_content,
                from_email=getattr(settings, "DEFAULT_FROM_EMAIL", None),
                to=[to_email],
            )
            msg.attach_alternative(html_content, "text/html")
            msg.send(fail_silently=False)

            return JsonResponse({"ok": True, "to_email": to_email})
        except Exception as e:
            return JsonResponse({"error": str(e)}, status=500)
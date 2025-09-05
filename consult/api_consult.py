import os
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from core.models import ConversationMessage
from consult.services.llm_openai import chat_complete
from consult.services.prompts_consult import build_prompt

HIST_LIMIT = int(os.getenv("CHAT_HISTORY_LIMIT", 30))

@require_POST
def consult_message(request, sid):
    user_msg = request.POST.get("content","")
    category = request.POST.get("category")
    hist = (ConversationMessage.objects
            .filter(session_id=sid, is_deleted=0)
            .order_by("-created_at")
            .values("role","content")[:HIST_LIMIT])
    hist = list(reversed(hist))
    prompt = build_prompt(hist=hist, category=category, user_msg=user_msg)
    reply = chat_complete(prompt)["content"]
    ConversationMessage.objects.create(session_id=sid, role="assistant", content=reply)
    return JsonResponse({"reply": reply})

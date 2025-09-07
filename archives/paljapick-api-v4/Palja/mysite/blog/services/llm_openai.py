# python-dotenv 
# openai
# korean-lunar-calendar
# djangorestframework 
# lunar-python


# -*- coding: utf-8 -*-
"""
OpenAI ?„ìš© LLM ëª¨ë“ˆ
- .env??OPENAI_API_KEY ê¼??¤ì •
- (? íƒ) OPENAI_MODEL, OPENAI_BASE_URL ì»¤ìŠ¤?°ë§ˆ?´ì¦ˆ ê°€??
"""

import os
import json
from typing import List, Dict, Any
from openai import OpenAI

# ?” ?˜ê²½ë³€?˜ì—?????”ë“œ?¬ì¸???½ê¸° (?˜ë“œì½”ë”© ê¸ˆì?)
client = OpenAI(
    api_key=os.getenv("OPENAI_API_KEY"),
    base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
)

MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
SYSTEM = "?ˆëŠ” ê³µì†???œêµ­???´ì‹œ?¤í„´?¸ë‹¤. ë¶ˆí™•?¤í•˜ë©?ì¶”ì¸¡?˜ì? ë§ê³  ëª¨ë¥´??ë¶€ë¶„ì„ ë¶„ëª…??ë§í•´??"

def chat_reply(messages: List[Dict[str, str]], temperature: float = 0.7, model: str = MODEL) -> str:
    """
    ?¼ë°˜ ?€?”í˜• ?¸ì¶œ
    messages ??
      [{"role":"system","content":SYSTEM}, {"role":"user","content":"..."}]
    system???†ìœ¼ë©??ë™?¼ë¡œ SYSTEM??prepend ?œë‹¤.
    """
    if not messages or messages[0].get("role") != "system":
        messages = [{"role": "system", "content": SYSTEM}] + messages

    r = client.chat.completions.create(
        model=model,
        messages=messages,
        temperature=temperature,
        max_tokens=900,
    )
    return (r.choices[0].message.content or "").strip()

def ask_llm(prompt: str, temperature: float = 0.7, model: str = MODEL) -> str:
    """
    ?¨ë¬¸ ì§ˆë¬¸???˜í¼: ?„ë¡ ?¸ê? messageë§?ë³´ë‚´??ê²½ìš° ?¸í•˜ê²??¬ìš©
    """
    return chat_reply([{"role": "user", "content": prompt.strip()}], temperature=temperature, model=model)

def extract_json(user_text: str, json_schema: Dict[str, Any], system: str, model: str = MODEL) -> Dict[str, Any]:
    """
    êµ¬ì¡°??ì¶”ì¶œ??JSON Schema ê°•ì œ)
    - user_text: ? ì? ?„ë¡¬?„íŠ¸(?ëŠ” ?°ë¦¬ê°€ ë§Œë“  ?œí”Œë¦?
    - json_schema: response_format???£ì„ JSON Schema(dict)
    - system: ?œìŠ¤???„ë¡¬?„íŠ¸(?„ê²© JSON ì§€????
    """
    r = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user_text.strip()},
        ],
        response_format={
            "type": "json_schema",
            "json_schema": {"name": "extract", "schema": json_schema},
        },
        temperature=0,
        max_tokens=1200,
    )
    return json.loads(r.choices[0].message.content)



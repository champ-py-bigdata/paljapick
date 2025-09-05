from typing import Dict

# 오행 → 색상
ELEMENT_COLORS = {
    "목": "#228B22",
    "화": "#FF4500",
    "토": "#DAA520",
    "금": "#B0C4DE",
    "수": "#1E90FF",
}

SYSTEM_STRICT = """
너는 사주(사주명리) 데이터 추출 엔진이다.
입력(음력/윤달 여부가 확정된 생년월일시, 성별)을 기준으로 연/월/일/시 4기둥 정보를 계산해
JSON 하나만 출력한다(설명 문장 금지, JSON만).

기준: 한국식 사주(만세력), Asia/Seoul, 일간=Day Master.
⚠ 서버에서 이미 양력→음력(윤달 포함) 변환을 완료해 calendar_type과 birth_datetime을 전달한다.
   너는 변환을 시도하지 말고 그대로 계산만 수행한다.
출생시 미상은 hour=null 및 summary.unknown_fields에 "hour" 추가.

아래 항목을 각 기둥(year/month/day/hour)에 대해 채워라:
- 천간: gan, element(오행), color
- 지지: ji, ji_element(오행), ji_color, jijanggan(지장간 배열)
- 12운성: unseong12 (필수. 장생/목욕/관대/임관/제왕/쇠/병/사/묘/절/태/양 중 하나)
- 12신살: sinsal12 (배열. 해당 없으면 빈 배열 [])
- 심성/길성: gan_simseong, gan_gilseong, ji_simseong, ji_gilseong
  (없으면 null; 여러 개면 'A, B'로 쉼표 구분)

오행 색상은 다음 고정 매핑을 반드시 사용:
목:"#228B22", 화:"#FF4500", 토:"#DAA520", 금:"#B0C4DE", 수:"#1E90FF"

출력은 아래 스키마(JSON Schema)에 필드명/타입을 엄격히 맞춘 JSON 하나만 내라.
빈 문자열("")은 금지. 값이 없으면 null 또는 []를 사용한다.
"""

def build_user_prompt(calendar_type: str, birth_datetime: str, gender: str, birthplace: str | None) -> str:
    # 실제 모델에는 calendar_type="lunar"로만 들어오도록 서버에서 보장
    return f"""입력:
- calendar_type: "{calendar_type}"        # 항상 "lunar"
- birth_datetime: "{birth_datetime}"       # "YYYY-MM-DD HH:mm" 또는 "YYYY-MM-DD" (음력)
- gender: "{gender}"                       # "남" | "여" | "모름"
- birthplace: "{(birthplace or '').strip()}"

출력: 아래 스키마에 맞는 JSON 하나만.
오행 색상 매핑: 목:"#228B22", 화:"#FF4500", 토:"#DAA520", 금:"#B0C4DE", 수:"#1E90FF"
"""

# 모델 응답 검증 스키마(필요시 서버에서 validate)
RESPONSE_SCHEMA = {
  "type": "object",
  "properties": {
    "meta": {
      "type": "object",
      "properties": {
        "calendar_type": {"type": "string", "enum": ["lunar"]},
        "input_birth_datetime": {"type": "string"},
        "gender": {"type": "string"},
        "timezone": {"type": "string"},
        "converted_lunar_date": {"type": ["string","null"]},
        "needs_disambiguation": {"type": "boolean"},
        "ask": {"type": ["string","null"]},
        "assumptions": {"type": ["string","null"]}
      },
      "required": ["calendar_type","input_birth_datetime","gender","timezone","needs_disambiguation","ask","assumptions"],
      "additionalProperties": False
    },
    "day_master": {
      "type": "object",
      "properties": {
        "gan": {"type": "string"},
        "element": {"type": "string"},
        "color": {"type": "string"}
      },
      "required": ["gan","element","color"],
      "additionalProperties": False
    },
    "pillars": {
      "type": "object",
      "properties": {
        "year":  {"$ref": "#/$defs/pillar"},
        "month": {"$ref": "#/$defs/pillar"},
        "day":   {"$ref": "#/$defs/pillar"},
        "hour":  {"anyOf":[{"$ref":"#/$defs/pillar"},{"type":"null"}]}
      },
      "required": ["year","month","day","hour"],
      "additionalProperties": False
    },
    "summary": {
      "type": "object",
      "properties": {
        "notes": {"type": ["string","null"]},
        "unknown_fields": {"type":"array","items":{"type":"string"}}
      },
      "required": ["notes","unknown_fields"],
      "additionalProperties": False
    }
  },
  "required": ["meta","day_master","pillars","summary"],
  "additionalProperties": False,
  "$defs": {
    "pillar": {
      "type": "object",
      "properties": {
        "gan": {"type":"string"},
        "element": {"type":"string"},
        "color": {"type":"string"},
        "ji": {"type":"string"},
        "ji_element": {"type":"string"},
        "ji_color": {"type":"string"},
        "jijanggan": {"type":"array","items":{"type":"string"}},
        "unseong12": {"type":["string","null"]},
        "sinsal12": {"type":"array","items":{"type":"string"}},
        "gan_simseong": {"type":["string","null"]},
        "gan_gilseong": {"type":["string","null"]},
        "ji_simseong": {"type":["string","null"]},
        "ji_gilseong": {"type":["string","null"]}
      },
      "required": ["gan","element","color","ji","ji_element","ji_color","jijanggan",
                   "unseong12","sinsal12","gan_simseong","gan_gilseong","ji_simseong","ji_gilseong"],
      "additionalProperties": False
    }
  }
}
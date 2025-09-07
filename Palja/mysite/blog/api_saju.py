# -*- coding: utf-8 -*-
from __future__ import annotations
from typing import Dict, Any, List, Tuple, Optional
from zoneinfo import ZoneInfo
import re

from django.http import JsonResponse, HttpRequest
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator

# (선택) DRF
from rest_framework.views import APIView
from rest_framework.response import Response

# 한국식 양↔음력(+윤달)
from .services.lunar import solar_to_lunar, normalize_lunar, lunar_to_solar

# 간지/팔자 계산
from lunar_python import Solar

KST = ZoneInfo("Asia/Seoul")

# ─────────────────────────────────────────────────────────────────────────────
# 간지/오행/색/지장간
GAN_CN = ["甲","乙","丙","丁","戊","己","庚","辛","壬","癸"]
GAN_KR = ["갑","을","병","정","무","기","경","신","임","계"]
GAN_TO_EL = {"갑":"목","을":"목","병":"화","정":"화","무":"토","기":"토","경":"금","신":"금","임":"수","계":"수"}
GAN_YINYANG = {"갑":"양","을":"음","병":"양","정":"음","무":"양","기":"음","경":"양","신":"음","임":"양","계":"음"}

ZHI_CN = ["子","丑","寅","卯","辰","巳","午","未","申","酉","戌","亥"]
ZHI_KR = ["자","축","인","묘","진","사","오","미","신","유","술","해"]
ZHI_TO_EL = {"자":"수","축":"토","인":"목","묘":"목","진":"토","사":"화","오":"화","미":"토","신":"금","유":"금","술":"토","해":"수"}

ZHI_ANIMAL = {"자":"쥐","축":"소","인":"호랑이","묘":"토끼","진":"용","사":"뱀","오":"말","미":"양","신":"원숭이","유":"닭","술":"개","해":"돼지"}

ELEMENT_COLORS = {"목":"#228B22","화":"#FF4500","토":"#DAA520","금":"#B0C4DE","수":"#1E90FF"}
ELEMENT_COLOR_NAME = {"목":"푸른","화":"붉은","토":"노란","금":"흰","수":"검은"}

JIJJANGGAN_TABLE: Dict[str, List[str]] = {
    "자": ["계"], "축": ["기","계","신"], "인": ["갑","병","무"], "묘": ["을"],
    "진": ["무","을","계"], "사": ["병","무","경"], "오": ["정","기"], "미": ["기","정","을"],
    "신": ["경","임","무"], "유": ["신"], "술": ["무","신","정"], "해": ["임","갑"],
}

# 12운성
UNSEONG12_SEQ = ["장생","목욕","관대","임관","제왕","쇠","병","사","묘","절","태","양"]
UNSEONG_START: Dict[str, str] = {
    "갑":"해", "을":"오", "병":"인", "정":"유",
    "무":"인", "기":"유", "경":"사", "신":"자",
    "임":"신", "계":"묘",
}
ZHI_INDEX = {name:i for i,name in enumerate(ZHI_KR)}
def calc_unseong(day_gan_kr: str, target_branch_kr: str) -> str:
    start = UNSEONG_START[day_gan_kr]
    offset = (ZHI_INDEX[target_branch_kr] - ZHI_INDEX[start]) % 12
    return UNSEONG12_SEQ[offset]

# ── 십신
GEN_CYCLE = {"목":"화","화":"토","토":"금","금":"수","수":"목"}   # 생
CTRL_CYCLE = {"목":"토","토":"수","수":"화","화":"금","금":"목"}  # 극
def _ten_gods(day_gan: str, other_gan: str) -> str:
    d_el = GAN_TO_EL[day_gan]; d_yin = GAN_YINYANG[day_gan]
    o_el = GAN_TO_EL[other_gan]; o_yin = GAN_YINYANG[other_gan]
    if o_el == d_el:  return "비견" if o_yin == d_yin else "겁재"
    if GEN_CYCLE[d_el] == o_el:  return "식신" if o_yin == d_yin else "상관"
    if CTRL_CYCLE[d_el] == o_el: return "정재" if o_yin == d_yin else "편재"
    if CTRL_CYCLE[o_el] == d_el: return "정관" if o_yin == d_yin else "편관"
    if GEN_CYCLE[o_el] == d_el:  return "정인" if o_yin == d_yin else "편인"
    return ""

# ── 신살/길성 테이블
CHEONEUL_BY_DAY_GAN = {
    "갑":["축","미"], "기":["축","미"], "을":["자","신"], "경":["자","신"],
    "병":["해","유"], "신":["해","유"], "정":["신","오"], "임":["신","오"], "무":["오","인"], "계":["오","인"],
}
MUNCHANG_BY_DAY_GAN = {  # 甲己:巳, 乙庚:午, 丙辛:申, 丁壬:酉, 戊癸:亥
    "갑":"사","기":"사","을":"오","경":"오","병":"신","신":"신","정":"유","임":"유","무":"해","계":"해",
}
WOLDEOK_BY_DAY_GAN = {
    "갑":["해"], "을":["유"], "병":["오"], "정":["미"], "무":["인"], "기":["축"],
    "경":["자"], "신":["해"], "임":["신"], "계":["묘"],
}
CHEONDEOK_BY_DAY_GAN = {
    "갑":["유"], "을":["신"], "병":["미"], "정":["오"], "무":["사"], "기":["진"],
    "경":["묘"], "신":["인"], "임":["축"], "계":["자"],
}

def _grp(x:str) -> str:
    if x in "신자진": return "신자진"
    if x in "해묘미": return "해묘미"
    if x in "인오술": return "인오술"
    return "사유축"

DOHWA_BY_GRP   = {"신자진":"유","해묘미":"자","인오술":"묘","사유축":"오"}
TIANXI_BY_GRP  = {"신자진":"오","해묘미":"유","인오술":"자","사유축":"묘"}  # = 홍염에 대응하는 판본
HWAGAE_BY_GRP  = {"신자진":"진","해묘미":"미","인오술":"술","사유축":"축"}
YEKMA_BY_GRP   = {"신자진":"인","해묘미":"사","인오술":"신","사유축":"해"}

WONJIN_PAIRS = {("자","미"),("미","자"),("축","오"),("오","축"),("인","사"),("사","인"),
                ("신","해"),("해","신"),("유","진"),("진","유"),("묘","술"),("술","묘")}
LIUHAI_PAIRS = {("자","축"),("축","자"),("인","해"),("해","인"),("묘","술"),("술","묘"),
                ("진","유"),("유","진"),("사","신"),("신","사"),("오","미"),("미","오")}

GOSHIN_BY_GRP  = {"신자진":"인","해묘미":"사","인오술":"신","사유축":"해"}
GWASUK_BY_GRP  = {"신자진":"술","해묘미":"축","인오술":"진","사유축":"미"}

# (옵션) 특정 지지에 벤더 전용 별을 붙이고 싶으면 여기에 추가
EXTRA_BRANCH_STARS: Dict[str, List[str]] = {
    # 예) "술": ["천관성","역모대살"]
}

# ✅ 괴강(일주) 판정: 경庚 + 辰戌丑未
GWAEGANG_DAY_SET = {("경","진"), ("경","술"), ("경","축"), ("경","미")}

# 길성 행에 함께 보여줄 신살(라벨 합치기용) — 실제로 뜬 것만 합칩니다.
SINSAL_AS_GILSEONG = {"도화", "천희", "화개"}  # 필요시 {"역마"} 등 추가

# ─────────────────────────────────────────────────────────────────────────────
# 파서
_DATERE = re.compile(r"^\s*(\d{4}-\d{2}-\d{2})(?:[ T\-](\d{2}):(\d{2}))?\s*$")
def _parse_birth(s: str) -> Tuple[str, Optional[str]]:
    s = (s or "").strip().replace("/", "-")
    m = _DATERE.match(s)
    if not m:
        raise ValueError("birth_datetime must be 'YYYY-MM-DD' or include time like 'YYYY-MM-DD HH:MM'")
    date_part = m.group(1)
    hh, mm = m.group(2), m.group(3)
    time_part = f"{hh}:{mm}" if (hh and mm) else None
    return date_part, time_part

# 팔자 계산(연/월은 라이브러리 절기 보정값 그대로 신뢰)
def _eight_from_solar(solar_date: str, time_hm: Optional[str]) -> Dict[str, Dict[str,str]]:
    y, m, d = map(int, solar_date.split("-"))
    hh, mm = (map(int, time_hm.split(":")) if time_hm else (0, 0))
    sol = Solar.fromYmdHms(y, m, d, hh, mm, 0)
    lunar = sol.getLunar()
    ec = lunar.getEightChar()

    def _gz_to_kr(g: str, z: str) -> Tuple[str,str]:
        gan_kr = GAN_KR[GAN_CN.index(g)]
        zhi_kr = ZHI_KR[ZHI_CN.index(z)]
        return gan_kr, zhi_kr

    yg, yz = ec.getYearGan(), ec.getYearZhi()
    mg, mz = ec.getMonthGan(), ec.getMonthZhi()
    dg, dz = ec.getDayGan(), ec.getDayZhi()
    tg, tz = (ec.getTimeGan(), ec.getTimeZhi()) if time_hm else (None, None)

    ygan, yzhi = _gz_to_kr(yg, yz)
    mgan, mzhi = _gz_to_kr(mg, mz)
    dgan, dzhi = _gz_to_kr(dg, dz)
    if tg and tz: tgan, tzhi = _gz_to_kr(tg, tz)
    else:        tgan = tzhi = None

    return {
        "year": {"gan": ygan, "ji": yzhi},
        "month":{"gan": mgan, "ji": mzhi},
        "day":  {"gan": dgan, "ji": dzhi},
        "hour": {"gan": tgan, "ji": tzhi} if tgan and tzhi else {"gan": None, "ji": None},
        "lunar_ymd": f"{lunar.getYear():04d}-{lunar.getMonth():02d}-{lunar.getDay():02d}",
    }

def _pillar_obj(gan: Optional[str], ji: Optional[str], day_gan_for_unseong: str) -> Dict[str, Any]:
    if gan is None or ji is None:
        return {
            "gan": gan, "element": None, "color": None,
            "ji": ji, "ji_element": None, "ji_color": None,
            "jijanggan": [], "unseong12": None, "sinsal12": [],
            "gan_simseong": None, "gan_gilseong": None,
            "ji_simseong": None, "ji_gilseong": None
        }
    el_g = GAN_TO_EL[gan]; el_j = ZHI_TO_EL[ji]
    jijanggan = JIJJANGGAN_TABLE.get(ji, [])
    gan_simseong = _ten_gods(day_gan_for_unseong, gan)
    ji_main_gan = jijanggan[0] if jijanggan else None
    ji_simseong = _ten_gods(day_gan_for_unseong, ji_main_gan) if ji_main_gan else None
    return {
        "gan": gan, "element": el_g, "color": ELEMENT_COLORS[el_g],
        "ji": ji, "ji_element": el_j, "ji_color": ELEMENT_COLORS[el_j],
        "jijanggan": jijanggan,
        "unseong12": calc_unseong(day_gan_for_unseong, ji),
        "sinsal12": [],
        "gan_simseong": gan_simseong,
        "gan_gilseong": None,
        "ji_simseong": ji_simseong,
        "ji_gilseong": None
    }

def _append_csv_field(p: Dict[str, Any], key: str, name: str) -> None:
    cur = p.get(key)
    if not cur or cur == "None":
        p[key] = name
    else:
        items = [x.strip() for x in str(cur).split(",") if x.strip()]
        if name not in items:
            items.append(name)
        p[key] = ", ".join(items)

# 길성 행 합치기: 실제로 존재하는 값만 합쳐서 'gilseong' 생성 (없으면 None 유지)
def _fold_gilseong_row(p: Dict[str, Any]) -> None:
    parts: List[str] = []
    for key in ("gan_gilseong", "ji_gilseong"):
        v = p.get(key)
        if v:
            parts.extend([x.strip() for x in str(v).split(",") if x.strip()])
    for nm in p.get("sinsal12", []) or []:
        if nm in SINSAL_AS_GILSEONG:
            parts.append(nm)
    # dedupe (keep order)
    seen, ordered = set(), []
    for x in parts:
        if x not in seen:
            seen.add(x); ordered.append(x)
    p["gilseong"] = ", ".join(ordered) if ordered else None

# 신살/길성 적용
def _apply_gilseong_shinsal(
    pillars: Dict[str, Dict[str, Any]],
    day_gan: str, day_ji: str, year_ji: str
) -> None:
    dgrp = _grp(day_ji)
    ygrp = _grp(year_ji)

    # 1) 천을귀인
    noble = CHEONEUL_BY_DAY_GAN.get(day_gan, [])
    for k in ("year","month","day","hour"):
        ji = pillars[k].get("ji")
        if ji in noble: _append_csv_field(pillars[k], "ji_gilseong", "천을귀인")

    # 2) 문창
    mc = MUNCHANG_BY_DAY_GAN.get(day_gan)
    if mc:
        for k in ("year","month","day","hour"):
            if pillars[k].get("ji") == mc:
                _append_csv_field(pillars[k], "ji_gilseong", "문창")

    # 3) 월덕/천덕
    for k in ("year","month","day","hour"):
        ji = pillars[k].get("ji")
        if ji in WOLDEOK_BY_DAY_GAN.get(day_gan, []):
            _append_csv_field(pillars[k], "ji_gilseong", "월덕귀인")
        if ji in CHEONDEOK_BY_DAY_GAN.get(day_gan, []):
            _append_csv_field(pillars[k], "ji_gilseong", "천덕귀인")

    # 4) 도화/천희/역마/화개 (sinsal12에 표기)
    for k in ("year","month","day","hour"):
        ji = pillars[k].get("ji")
        if not ji: continue
        pillars[k].setdefault("sinsal12", [])
        if ji == DOHWA_BY_GRP[dgrp] and "도화" not in pillars[k]["sinsal12"]:
            pillars[k]["sinsal12"].append("도화")
        if ji == TIANXI_BY_GRP[dgrp] and "천희" not in pillars[k]["sinsal12"]:
            pillars[k]["sinsal12"].append("천희")
        if ji == YEKMA_BY_GRP[dgrp] and "역마" not in pillars[k]["sinsal12"]:
            pillars[k]["sinsal12"].append("역마")
        if ji == HWAGAE_BY_GRP[dgrp] and "화개" not in pillars[k]["sinsal12"]:
            pillars[k]["sinsal12"].append("화개")
        # 연지 그룹 기반 화개 추가(스샷에 맞추는 버전 유지)
        if ji == HWAGAE_BY_GRP[ygrp] and "화개" not in pillars[k]["sinsal12"]:
            pillars[k]["sinsal12"].append("화개")

    # 5) 원진/육해 (일지 ↔ 각 기둥 지지)
    for k in ("year","month","hour"):
        a = day_ji; b = pillars[k].get("ji")
        if not a or not b: continue
        pillars[k].setdefault("sinsal12", [])
        if (a, b) in WONJIN_PAIRS and "원진" not in pillars[k]["sinsal12"]:
            pillars[k]["sinsal12"].append("원진")
        if (a, b) in LIUHAI_PAIRS and "육해" not in pillars[k]["sinsal12"]:
            pillars[k]["sinsal12"].append("육해")

    # 6) 고신/과숙 (연지 그룹 기준)
    g1 = GOSHIN_BY_GRP[ygrp]; g2 = GWASUK_BY_GRP[ygrp]
    for k in ("year","month","day","hour"):
        ji = pillars[k].get("ji")
        if not ji: continue
        pillars[k].setdefault("sinsal12", [])
        if ji == g1 and "고신" not in pillars[k]["sinsal12"]:
            pillars[k]["sinsal12"].append("고신")
        if ji == g2 and "과숙" not in pillars[k]["sinsal12"]:
            pillars[k]["sinsal12"].append("과숙")

    # 7) (옵션) 벤더 추가 별
    for k in ("year","month","day","hour"):
        ji = pillars[k].get("ji")
        if not ji: continue
        extra = EXTRA_BRANCH_STARS.get(ji, [])
        if not extra: continue
        pillars[k].setdefault("sinsal12", [])
        for nm in extra:
            if nm not in pillars[k]["sinsal12"]:
                pillars[k]["sinsal12"].append(nm)

    # 8) 괴강(일주)
    dgan = pillars["day"].get("gan"); dji = pillars["day"].get("ji")
    if dgan and dji and (dgan, dji) in GWAEGANG_DAY_SET:
        _append_csv_field(pillars["day"], "gan_gilseong", "괴강")

    # 9) 길성 행 합치기(각 기둥) — 존재하는 값만 합치고, 없으면 None
    for k in ("year","month","day","hour"):
        _fold_gilseong_row(pillars[k])

# ─────────────────────────────────────────────────────────────────────────────
def _hour_candidates(solar_date: str) -> List[Dict[str, Any]]:
    centers = [
        ("자","01:00"),("축","03:00"),("인","05:00"),("묘","07:00"),
        ("진","09:00"),("사","11:00"),("오","13:00"),("미","15:00"),
        ("신","17:00"),("유","19:00"),("술","21:00"),("해","23:00"),
    ]
    out=[]; base=_eight_from_solar(solar_date,"12:00"); day_gan=base["day"]["gan"]
    for _zhi, hm in centers:
        ec = _eight_from_solar(solar_date, hm)
        hour = ec["hour"]; cand = _pillar_obj(hour["gan"], hour["ji"], day_gan)
        out.append({"time_hint": hm, "hour_pillar": cand})
    return out

def _day_nickname(gan: str, ji: str) -> str:
    el = GAN_TO_EL[gan]; return f"{ELEMENT_COLOR_NAME[el]} {ZHI_ANIMAL[ji]}"

# ─────────────────────────────────────────────────────────────────────────────
@csrf_exempt
def saju_api(request: HttpRequest):
    if request.method != "POST":
        return JsonResponse({"error":"POST only"}, status=405)
    try:
        payload = request.json if hasattr(request,"json") else None
        if payload is None:
            import json as _json; payload=_json.loads(request.body.decode("utf-8"))

        cal_type = (payload.get("calendar_type") or "solar").lower()
        birth_dt = payload.get("birth_datetime")
        gender = payload.get("gender") or "모름"

        date_part, time_part = _parse_birth(birth_dt)

        # 한국식 변환: 입력 기준에 따라 확정 음력/윤달
        if cal_type == "solar":
            lunar_date, is_leap = solar_to_lunar(date_part)
            solar_for_calc = date_part
        else:
            lunar_date, is_leap = normalize_lunar(date_part)
            solar_for_calc = lunar_to_solar(lunar_date, is_leap)

        # 팔자 계산(연/월=절기 보정값 신뢰)
        ec = _eight_from_solar(solar_for_calc, time_part)

        # 일간/일지
        day_gan = ec["day"]["gan"]; day_ji = ec["day"]["ji"]
        year_ji = ec["year"]["ji"]
        day_element = GAN_TO_EL[day_gan]
        day_master = {"gan":day_gan,"element":day_element,"color":ELEMENT_COLORS[day_element]}

        # 기둥 조립
        pillars = {
            "year":  _pillar_obj(ec["year"]["gan"],  ec["year"]["ji"],  day_gan),
            "month": _pillar_obj(ec["month"]["gan"], ec["month"]["ji"], day_gan),
            "day":   _pillar_obj(ec["day"]["gan"],   ec["day"]["ji"],   day_gan),
            "hour":  _pillar_obj(ec["hour"]["gan"],  ec["hour"]["ji"],  day_gan),
        }

        # 신살/길성 주입
        _apply_gilseong_shinsal(pillars, day_gan=day_gan, day_ji=day_ji, year_ji=year_ji)

        # 별칭
        pretty = {"day_pillar_name": f"{day_gan}{day_ji}일주({_day_nickname(day_gan, day_ji)})"}

        # 메타/요약
        meta = {
            "calendar_type":"lunar",
            "input_birth_datetime": date_part + (f" {time_part}" if time_part else ""),
            "gender": gender,
            "timezone":"Asia/Seoul",
            "converted_lunar_date": lunar_date,
            "is_leap": is_leap,
            "needs_disambiguation": False,
            "ask": None, "assumptions": None
        }
        summary = {
            "notes": f"입력 변환: {cal_type} → lunar {lunar_date}" + (" (윤달)" if is_leap else "") + ".",
            "unknown_fields": ([] if time_part else ["hour"])
        }

        result: Dict[str, Any] = {
            "meta": meta, "pretty": pretty,
            "day_master": day_master, "pillars": pillars, "summary": summary
        }
        if not time_part:
            result["hour_candidates"] = _hour_candidates(solar_for_calc)
        return JsonResponse(result)

    except Exception as e:
        return JsonResponse({"ok": False, "error": str(e)}, status=400)

# ─────────────────────────────────────────────────────────────────────────────
@method_decorator(csrf_exempt, name="dispatch")
class ExtractData(APIView):
    def post(self, request: HttpRequest):
        django_json = saju_api(request)
        import json as _json
        data = _json.loads(django_json.content.decode("utf-8"))
        return Response(data, status=django_json.status_code)
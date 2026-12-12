"""명리 기본 표. 글자는 한자로 다루고, 화면용 한글 이름은 따로 둔다."""

STEMS = "甲乙丙丁戊己庚辛壬癸"
BRANCHES = "子丑寅卯辰巳午未申酉戌亥"
STEM_KO = dict(zip(STEMS, "갑을병정무기경신임계", strict=True))
BRANCH_KO = dict(zip(BRANCHES, "자축인묘진사오미신유술해", strict=True))

ELEMENTS = ["목", "화", "토", "금", "수"]
ELEMENT_HANJA = {"목": "木", "화": "火", "토": "土", "금": "金", "수": "水"}
STEM_ELEMENT = dict(zip(STEMS, ["목", "목", "화", "화", "토", "토", "금", "금", "수", "수"], strict=True))
BRANCH_ELEMENT = dict(
    zip(BRANCHES, ["수", "토", "목", "목", "토", "화", "화", "토", "금", "금", "토", "수"], strict=True)
)
STEM_YANG = {s: i % 2 == 0 for i, s in enumerate(STEMS)}

# 지장간: 월률분야 표 (design.md 4장 — 하나로 고정). (천간, 일수) 여기 → 중기 → 정기 순.
HIDDEN_STEMS: dict[str, list[tuple[str, int]]] = {
    "子": [("壬", 10), ("癸", 20)],
    "丑": [("癸", 9), ("辛", 3), ("己", 18)],
    "寅": [("戊", 7), ("丙", 7), ("甲", 16)],
    "卯": [("甲", 10), ("乙", 20)],
    "辰": [("乙", 9), ("癸", 3), ("戊", 18)],
    "巳": [("戊", 7), ("庚", 7), ("丙", 16)],
    "午": [("丙", 10), ("己", 9), ("丁", 11)],
    "未": [("丁", 9), ("乙", 3), ("己", 18)],
    "申": [("戊", 7), ("壬", 7), ("庚", 16)],
    "酉": [("庚", 10), ("辛", 20)],
    "戌": [("辛", 9), ("丁", 3), ("戊", 18)],
    "亥": [("戊", 7), ("甲", 7), ("壬", 16)],
}
HIDDEN_ROLE = {3: ["여기", "중기", "정기"], 2: ["여기", "정기"]}


def main_stem(branch: str) -> str:
    """지지의 본기(정기) 천간. 십성은 이 글자로 본다 (子→癸, 午→丁, 巳→丙, 亥→壬)."""
    return HIDDEN_STEMS[branch][-1][0]


# 오행 상생: 목 → 화 → 토 → 금 → 수 → 목
def generates(a: str, b: str) -> bool:
    return ELEMENTS[(ELEMENTS.index(a) + 1) % 5] == b


def controls(a: str, b: str) -> bool:
    return ELEMENTS[(ELEMENTS.index(a) + 2) % 5] == b


TEN_GODS = ["비견", "겁재", "식신", "상관", "편재", "정재", "편관", "정관", "편인", "정인"]


def ten_god(day_master: str, stem: str) -> str:
    """일간 기준 다른 천간의 십성."""
    me, other = STEM_ELEMENT[day_master], STEM_ELEMENT[stem]
    same = STEM_YANG[day_master] == STEM_YANG[stem]
    if me == other:
        group = 0
    elif generates(me, other):
        group = 1
    elif controls(me, other):
        group = 2
    elif controls(other, me):
        group = 3
    else:  # other가 나를 생한다
        group = 4
    return TEN_GODS[group * 2 + (0 if same else 1)]


TWELVE_STAGES = ["장생", "목욕", "관대", "건록", "제왕", "쇠", "병", "사", "묘", "절", "태", "양"]
# 장생 자리. 양간은 순행, 음간은 역행 (양생음사)
LONG_LIFE = {
    "甲": "亥", "丙": "寅", "戊": "寅", "庚": "巳", "壬": "申",
    "乙": "午", "丁": "酉", "己": "酉", "辛": "子", "癸": "卯",
}  # fmt: skip


def twelve_stage(stem: str, branch: str, method: str = "yang_saeng_eum_sa") -> str:
    if method == "eum_yang_dong_saeng" and not STEM_YANG[stem]:
        stem = STEMS[STEMS.index(stem) - 1]  # 음간을 같은 오행 양간처럼 (음양동생)
    start = BRANCHES.index(LONG_LIFE[stem])
    pos = BRANCHES.index(branch)
    step = (pos - start) % 12 if STEM_YANG[stem] else (start - pos) % 12
    return TWELVE_STAGES[step]


# 합·충
STEM_COMBOS = {
    frozenset("甲己"): "토",
    frozenset("乙庚"): "금",
    frozenset("丙辛"): "수",
    frozenset("丁壬"): "목",
    frozenset("戊癸"): "화",
}
BRANCH_COMBOS = {
    frozenset("子丑"): "토", frozenset("寅亥"): "목", frozenset("卯戌"): "화",
    frozenset("辰酉"): "금", frozenset("巳申"): "수", frozenset("午未"): "화",
}  # fmt: skip
BRANCH_CLASHES = [frozenset(p) for p in ["子午", "丑未", "寅申", "卯酉", "辰戌", "巳亥"]]
STEM_CLASHES = [frozenset(p) for p in ["甲庚", "乙辛", "丙壬", "丁癸"]]


def ganzhi(index: int) -> str:
    """60갑자 번호(0 = 甲子) → 두 글자."""
    return STEMS[index % 10] + BRANCHES[index % 12]


def ganzhi_index(stem: str, branch: str) -> int:
    s, b = STEMS.index(stem), BRANCHES.index(branch)
    for i in range(60):
        if i % 10 == s and i % 12 == b:
            return i
    raise ValueError(f"없는 간지: {stem}{branch}")

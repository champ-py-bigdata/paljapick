"""템플릿 공통 값."""

from .trial import trial_of


def trial(request):
    """체험 계정이면 `trial`(TrialAccount): 머리줄 안내·메뉴 이름에 쓴다."""
    return {"trial": trial_of(getattr(request, "user", None))}

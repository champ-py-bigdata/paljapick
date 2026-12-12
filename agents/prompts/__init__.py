"""에이전트 프롬프트 (agents.md 8장). `agents/prompts/<agent>/<name>.yaml`, 본문은 Jinja2.

    version: 1            # 바꿀 때마다 올린다. 답변 기록(answer_model)에 함께 남긴다
    model_tier: main      # main | small
    temperature: 0.7
    max_tokens: 900
    system: | ...
    user: | ...

카테고리 파일처럼 다른 프롬프트에 끼워 넣는 조각은 `perspective` 같은 임의 키를 쓴다.
"""

from __future__ import annotations

import functools
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from jinja2 import Environment, StrictUndefined

PROMPT_DIR = Path(__file__).resolve().parent

# HTML이 아니라 LLM 프롬프트라 자동 이스케이프를 끈다. tojson은 한글을 그대로 둔다 (\uXXXX는 토큰 낭비).
_env = Environment(undefined=StrictUndefined, autoescape=False, trim_blocks=True, lstrip_blocks=True)  # noqa: S701
_env.policies["json.dumps_kwargs"] = {"ensure_ascii": False, "sort_keys": False}


@dataclass(frozen=True)
class Prompt:
    name: str
    version: int
    model_tier: str = "main"
    temperature: float = 0.7
    max_tokens: int = 900
    parts: dict[str, str] = field(default_factory=dict)  # system, user, perspective …

    def render(self, part: str, **context) -> str:
        return _env.from_string(self.parts[part]).render(**context).strip()

    @property
    def tag(self) -> str:
        return f"{self.name}@v{self.version}"


@functools.cache
def load_prompt(agent: str, name: str) -> Prompt:
    path = PROMPT_DIR / agent / f"{name}.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    meta = {k: data.pop(k) for k in ("version", "model_tier", "temperature", "max_tokens") if k in data}
    return Prompt(name=f"{agent}/{name}", parts={k: str(v) for k, v in data.items()}, **meta)

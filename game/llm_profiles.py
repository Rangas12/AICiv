"""Профили ИИ (LLM-профили).

В корневой папке проекта лежит каталог ``LLM_profiles`` с текстовыми
файлами формата INI (без секций, ``ключ = значение``). Каждый файл — один
профиль: тип провайдера, Base_URL, API_Key, настройки reasoning и промпт.

Пример файла ``LLM_profiles/OpenRouter_GPT.txt``::

    # Название, отображаемое в меню выбора профиля
    name = GPT via OpenRouter
    provider = openrouter
    base_url = https://openrouter.ai/api/v1
    api_key = sk-or-...
    model = openai/gpt-4o-mini
    reasoning = true
    reasoning_effort = medium
    temperature = 0.7
    max_tokens = 2048
    system_prompt = |
        Ты — разумный человек в симуляции. Описывай свои действия кратко.

Поддерживаемые ключи:
    name / title            — отображаемое имя (по умолчанию — имя файла)
    provider                — anthropic | openai | ollama | ... (произвольно)
    base_url / baseurl      — адрес API
    api_key / apikey        — ключ
    model                   — модель
    reasoning               — bool: включён ли режим рассуждений
    reasoning_effort        — low | medium | high (сила reasoning)
    reasoning_budget        — int: бюджет токенов на размышления
    temperature             — float
    max_tokens              — int
    system_prompt / prompt  — системный промпт; многострочный через ``|``
                              (последующие более отступлённые строки — тело)

Неизвестные ключи сохраняются в ``profile.extra``. Файлы без расширения и
с расширениями .txt / .ini / .cfg / .json читаются как INI; .json — как JSON.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

_TRUE = {"true", "yes", "on", "1", "да"}
_FALSE = {"false", "no", "off", "0", "нет"}


def _parse_bool(value: str) -> bool:
    return value.strip().lower() in _TRUE


@dataclass
class LLMProfile:
    """Один профиль ИИ из папки LLM_profiles."""

    name: str
    file_name: str = ""
    path: Path | None = None
    provider: str = "openai"
    base_url: str = ""
    api_key: str = ""
    model: str = ""
    reasoning: bool = False
    reasoning_effort: str = ""          # low / medium / high
    reasoning_budget: int | None = None
    temperature: float | None = None
    max_tokens: int | None = None
    system_prompt: str = ""
    extra: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        d = {
            "name": self.name,
            "file": self.file_name,
            "provider": self.provider,
            "base_url": self.base_url,
            "api_key": self.api_key,
            "model": self.model,
            "reasoning": self.reasoning,
            "reasoning_effort": self.reasoning_effort,
            "system_prompt": self.system_prompt,
        }
        if self.reasoning_budget is not None:
            d["reasoning_budget"] = self.reasoning_budget
        if self.temperature is not None:
            d["temperature"] = self.temperature
        if self.max_tokens is not None:
            d["max_tokens"] = self.max_tokens
        if self.extra:
            d["extra"] = dict(self.extra)
        return d


# ------------------------------------------------------------------ parsing
def _split_lines_with_continuations(text: str):
    """Отдаёт пары (ключ, значение); поддерживает многострочные значения.

    Многострочное значение начинается с ``|`` на строке после ``=``; телом
    считаются все последующие строки, идущие с бо́льшим отступом, чем ключ.
    """
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        raw = lines[i]
        stripped = raw.strip()
        if not stripped or stripped.startswith("#") or stripped.startswith(";"):
            i += 1
            continue
        if "=" not in stripped:
            i += 1
            continue
        key, _, first = stripped.partition("=")
        key = key.strip().lower()
        first = first.strip()
        if first == "|":
            body_indent = len(raw) - len(raw.lstrip())
            i += 1
            body: list[str] = []
            while i < len(lines):
                cont = lines[i]
                if not cont.strip():
                    body.append("")
                    i += 1
                    continue
                indent = len(cont) - len(cont.lstrip())
                if indent <= body_indent:
                    break
                body.append(cont[body_indent + 1:].rstrip())
                i += 1
            value = "\n".join(body).strip("\n")
            # убираем общий левый отступ тела (удобно для промптов)
            nonblank = [ln for ln in value.splitlines() if ln.strip()]
            if nonblank:
                indent = min(len(ln) - len(ln.lstrip()) for ln in nonblank)
                if indent:
                    value = "\n".join(ln[indent:] if ln.strip() else ""
                                      for ln in value.splitlines())
            yield key, value.strip()
        else:
            yield key, first
            i += 1


def _parse_ini(text: str) -> dict:
    result: dict[str, str] = {}
    for key, value in _split_lines_with_continuations(text):
        result[key] = value
    return result


def _flatten_json(obj: dict) -> dict:
    flat: dict[str, str] = {}

    def walk(prefix, d):
        for k, v in d.items():
            key = f"{prefix}.{k}" if prefix else k
            if isinstance(v, dict):
                walk(key, v)
            elif isinstance(v, list):
                flat[key] = ", ".join(str(x) for x in v)
            else:
                flat[key] = "" if v is None else str(v)

    walk("", obj)
    return flat


def _to_profile(data: dict, path: Path) -> LLMProfile:
    def pick(*names, default=""):
        for n in names:
            if n in data and str(data[n]) != "":
                return str(data[n])
        return default

    name = pick("name", "title", "display_name",
                default=path.stem if path else "profile")

    effort = pick("reasoning_effort", "reasoning_effort_level",
                  "reasoning_strength", "thinking_effort").lower()
    budget_raw = pick("reasoning_budget", "thinking_budget",
                      "reasoning_max_tokens")
    temp_raw = pick("temperature", "temp")
    maxtok_raw = pick("max_tokens", "max_output_tokens", "output_limit")

    extra = {}
    known_prefixes = ("name", "title", "display_name", "provider", "base_url",
                      "baseurl", "api_key", "apikey", "model", "reasoning",
                      "thinking", "temperature", "temp", "max_tokens",
                      "max_output_tokens", "output_limit", "system_prompt",
                      "prompt")
    for k, v in data.items():
        if not any(k.startswith(p) for p in known_prefixes):
            extra[k] = v

    return LLMProfile(
        name=name,
        file_name=path.name,
        path=path,
        provider=pick("provider", "type", "api", "api_type",
                      default="openai").lower(),
        base_url=pick("base_url", "baseurl", "url", "endpoint"),
        api_key=pick("api_key", "apikey", "key", "token"),
        model=pick("model", "model_name"),
        reasoning=_parse_bool(pick("reasoning", "think", "thinking",
                                   default="false")),
        reasoning_effort=effort,
        reasoning_budget=int(budget_raw) if budget_raw.isdigit() else None,
        temperature=float(temp_raw) if _is_float(temp_raw) else None,
        max_tokens=int(maxtok_raw) if maxtok_raw.isdigit() else None,
        system_prompt=pick("system_prompt", "prompt", "instructions"),
        extra=extra,
    )


def _is_float(s: str) -> bool:
    try:
        float(s)
        return True
    except (TypeError, ValueError):
        return False


def load_profile(path: Path) -> LLMProfile:
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".json":
        data = _flatten_json(json.loads(text))
    else:
        data = _parse_ini(text)
    return _to_profile(data, path)


# ---------------------------------------------------------------- collection
class ProfileCollection:
    """Набор профилей из папки; ленивое сканирование и выбор одного."""

    SUFFIXES = {".txt", ".ini", ".cfg", ".conf", ".json", ""}

    def __init__(self, directory: Path | str):
        self.directory = Path(directory)
        self._profiles: list[LLMProfile] = []
        self.selected_index: int | None = None
        self.reload()

    def reload(self) -> list[LLMProfile]:
        profiles: list[LLMProfile] = []
        errors = 0
        if self.directory.exists():
            for p in sorted(self.directory.iterdir()):
                if not p.is_file() or p.name.startswith("."):
                    continue
                if p.suffix.lower() not in self.SUFFIXES:
                    continue
                try:
                    profiles.append(load_profile(p))
                except Exception as e:  # битый профиль не роняет игру
                    errors += 1
                    print(f"[llm_profiles] error in {p.name}: {e}")
        else:
            print(f"[llm_profiles] no profiles dir at {self.directory}")
        self._profiles = profiles
        total = len(profiles)
        msg = f"[llm_profiles] loaded {total} profile(s)"
        if errors:
            msg += f", {errors} skipped with errors"
        print(msg)
        if self.selected_index is not None:
            self.selected_index = min(self.selected_index, total - 1) \
                if total else None
        return profiles

    def __len__(self) -> int:
        return len(self._profiles)

    @property
    def profiles(self) -> list[LLMProfile]:
        return list(self._profiles)

    def get(self, index: int) -> LLMProfile | None:
        if 0 <= index < len(self._profiles):
            return self._profiles[index]
        return None

    @property
    def selected(self) -> LLMProfile | None:
        return self.get(self.selected_index) if self.selected_index is not None \
            else None

    def select(self, index: int) -> LLMProfile | None:
        prof = self.get(index)
        if prof is not None:
            self.selected_index = index
            print(f"[llm_profiles] selected: {prof.name} ({prof.file_name})")
        return prof

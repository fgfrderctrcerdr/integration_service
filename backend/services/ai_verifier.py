"""
ИИ-проверка спорных совпадений ФИО через NVIDIA NIM (OpenAI-совместимый API).

Зачем: фуззи-алгоритм хорошо ставит уверенные совпадения, но в «серой зоне»
(счёт ~78–85%) бывают сомнительные. Там мы дополнительно спрашиваем у LLM,
один ли это человек (с учётом узбекской/русской транслитерации).

Надёжность (по просьбе): список моделей пробуется по очереди — упала/недоступна
одна, берём следующую (failover), цикл не останавливается. Если ВСЕ модели
недоступны или ответ неясен — возвращаем None, и вызывающий код оставляет
решение фуззи-алгоритма (матчинг не ломается из-за внешнего сервиса).

Фича включается только при заданном NVIDIA_API_KEY. Нет ключа → is_enabled()=False
и матчинг работает как раньше, без обращений наружу.
"""
from __future__ import annotations

import json
import logging
import os
import urllib.request
from typing import Optional

logger = logging.getLogger(__name__)

NVIDIA_URL = os.getenv(
    "NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1/chat/completions"
)

# Сильные многоязычные instruct-модели NIM, в порядке предпочтения (failover).
# Переопределяется env NVIDIA_MODELS (через запятую).
# Проверено вживую на NIM (06.2026): эти модели доступны и дают верные вердикты
# на узбекской транслитерации. nemotron-super-49b — быстрый и точный (primary).
# (8b-модель ошибалась → исключена; qwen2.5-72b/mixtral-8x22b/nemotron-70b — 404/410.)
_DEFAULT_MODELS = (
    "nvidia/llama-3.3-nemotron-super-49b-v1,"
    "meta/llama-3.3-70b-instruct,"
    "meta/llama-3.1-70b-instruct"
)

_SYSTEM = (
    "You decide whether two name strings refer to the SAME real person. "
    "Names are Uzbek or Russian and may differ by transliteration "
    "(x<->h, o'<->o, g'<->g, q<->k, j<->dj, sh/ch variants), by word order, "
    "by missing middle name, and one string may contain a job title or "
    "department which you must ignore. Different first names (e.g. Nasiba vs "
    "Alibek) or different surnames (e.g. Azizova vs Alimova) mean DIFFERENT "
    "people. Answer with exactly one word: YES or NO."
)


def _api_key() -> str:
    return os.getenv("NVIDIA_API_KEY", "").strip()


def is_enabled() -> bool:
    return bool(_api_key())


def _models() -> list[str]:
    raw = os.getenv("NVIDIA_MODELS", _DEFAULT_MODELS)
    return [m.strip() for m in raw.split(",") if m.strip()]


def _call_model(model: str, fio_excel: str, fio_photo: str, timeout: float) -> Optional[bool]:
    payload = {
        "model": model,
        "temperature": 0,
        "top_p": 1,
        "max_tokens": 3,
        "messages": [
            {"role": "system", "content": _SYSTEM},
            {
                "role": "user",
                "content": (
                    f"Name A (employee record): {fio_excel}\n"
                    f"Name B (photo file name): {fio_photo}\n"
                    "Same person? Answer YES or NO."
                ),
            },
        ],
    }
    req = urllib.request.Request(
        NVIDIA_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {_api_key()}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    content = (data["choices"][0]["message"]["content"] or "").strip().upper()
    if "YES" in content and "NO" not in content:
        return True
    if "NO" in content and "YES" not in content:
        return False
    return None  # неясный ответ → пробуем следующую модель


def verify_same_person(fio_excel: str, fio_photo: str, timeout: float = 12.0) -> Optional[bool]:
    """True/False — вердикт ИИ; None — все модели недоступны/ответ неясен
    (вызывающий оставляет решение фуззи-алгоритма)."""
    if not is_enabled():
        return None
    for model in _models():
        try:
            verdict = _call_model(model, fio_excel, fio_photo, timeout)
            if verdict is not None:
                logger.info("ai_verify model=%s -> %s", model, verdict)
                return verdict
            logger.info("ai_verify model=%s -> неясно, failover", model)
        except Exception as exc:  # сеть/таймаут/лимит/4xx-5xx → следующая модель
            logger.warning("ai_verify model=%s failed: %r — failover", model, exc)
            continue
    logger.warning("ai_verify: все модели недоступны — оставляю решение фуззи")
    return None

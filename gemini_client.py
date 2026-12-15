from __future__ import annotations

import hashlib
import json
from datetime import date
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from pydantic import ValidationError

from policies import COMPLAINT_RESPONSES_AR, DOCTORS_AR, POLICIES_AR
from schemas import AssistantIntent

GEMINI_MODELS = (
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-2.0-flash",
)
GEMINI_API_BASE = "".join([
    "https://",
    "generativelanguage.googleapis",
    ".com/v1beta/models",
])
REQUEST_TIMEOUT_SECONDS = 12
MODEL_DISCOVERY_TIMEOUT_SECONDS = 8

class GeminiError(RuntimeError):
    """Raised when Gemini cannot return a valid assistant intent."""


def _request_error(exc: HTTPError) -> GeminiError:
    if exc.code == 429:
        return GeminiError(
            "بلغت حصة Gemini المجانية حد الاستخدام المؤقت. تحقق من الحصة أو حاول لاحقًا."
        )
    if exc.code in {400, 401, 403}:
        return GeminiError(
            "رفض Gemini مفتاح API أو إعداد المشروع. تحقق من GEMINI_API_KEY "
            "وتفعيل Generative Language API للمفتاح."
        )
    if exc.code == 404:
        return GeminiError(
            "لم يتمكن Gemini من إيجاد مورد API. تحقق من أن المفتاح من Google AI Studio "
            "وأن Generative Language API مفعّلة."
        )
    return GeminiError(f"رفض Gemini الطلب (HTTP {exc.code}). حاول لاحقًا.")


def _list_available_flash_models(api_key: str) -> list[str]:
    request = Request(
        GEMINI_API_BASE,
        headers={"x-goog-api-key": api_key},
        method="GET",
    )
    try:
        with urlopen(request, timeout=MODEL_DISCOVERY_TIMEOUT_SECONDS) as response:
            data = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        raise _request_error(exc) from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise GeminiError(
            "تعذر التحقق من نماذج Gemini المتاحة. تحقق من الاتصال وحاول مجددًا."
        ) from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise GeminiError("تعذر قراءة قائمة نماذج Gemini.") from exc

    if not isinstance(data, dict):
        raise GeminiError("أعاد Gemini قائمة نماذج بصيغة غير متوقعة.")
    models = data.get("models", [])
    available = {
        model["name"].removeprefix("models/")
        for model in models
        if isinstance(model, dict)
        and isinstance(model.get("name"), str)
        and "flash" in model["name"].lower()
        and isinstance(model.get("supportedGenerationMethods"), list)
        and "generateContent" in model["supportedGenerationMethods"]
    }
    preferred = [model for model in GEMINI_MODELS if model in available]
    additional = sorted(available.difference(preferred), reverse=True)
    if not available:
        raise GeminiError(
            "لم يُرجع Gemini أي نموذج Flash يدعم generateContent لهذا المفتاح. "
            "أنشئي مفتاحًا من Google AI Studio وتحققي من تفعيل Gemini API."
        )
    return (preferred + additional)[:2]


def _available_flash_models(api_key: str, state: Any) -> list[str]:
    key_fingerprint = hashlib.sha256(api_key.encode("utf-8")).hexdigest()
    if (
        state.get("_gemini_models_key") == key_fingerprint
        and isinstance(state.get("_gemini_models"), list)
        and state["_gemini_models"]
    ):
        return state["_gemini_models"]

    models = _list_available_flash_models(api_key)
    state["_gemini_models_key"] = key_fingerprint
    state["_gemini_models"] = models
    return models


def _recent_messages(state: Any, user_text: str) -> list[dict[str, str]]:
    messages = state.get("messages", [])
    recent = [
        {"role": "model" if item["role"] == "assistant" else "user",
         "parts": [{"text": item["content"][:1500]}]}
        for item in messages[-8:]
        if item.get("role") in {"user", "assistant"}
        and isinstance(item.get("content"), str)
    ]
    if not recent or recent[-1].get("parts", [{}])[0].get("text") != user_text:
        recent.append({"role": "user", "parts": [{"text": user_text}]})
    return recent


def classify_message(api_key: str, user_text: str, state: Any) -> AssistantIntent:
    active_flow = state.get("flow")
    system_instruction = (
        "أنت محلل نوايا لمساعد عيادة أسنان افتراضي. أعد كائن JSON فقط "
        "بالمفاتيح intent, service, appointment_date, appointment_time, "
        "booking_id, policy_topic, complaint_type, reported_no_show, reply."
        "القيم المسموحة لـ intent هي create_booking وreschedule وcancel وrefund "
        "وno_show_policy وpolicy_query وcomplaint وgeneral."
        "عند سؤال عن سياسة، استخدم policy_query وحدد policy_topic من "
        "general, services, booking, cancellation, reschedule, refund, "
        "no_show, doctors, complaints, unknown."
        "للشكاوى استخدم complaint وحدد complaint_type من appointment, "
        "waiting_time, staff, billing, service, other."
        "إذا قال المستخدم إنه لم يحضر، اجعل reported_no_show=true."
        "الخدمات المعتمدة: فحص أسنان، تنظيف أسنان، استشارة."
        f" تاريخ اليوم: {date.today().isoformat()}."
        f" مرجع السياسات: {json.dumps(POLICIES_AR, ensure_ascii=False)}."
        f" الأطباء الخياليون: {json.dumps(DOCTORS_AR, ensure_ascii=False)}."
        f" ردود الشكاوى: {json.dumps(COMPLAINT_RESPONSES_AR, ensure_ascii=False)}."
        f" حالة المحادثة الحالية: {json.dumps(active_flow, ensure_ascii=False)}."
        " لا تخترع مواعيد أو حجزًا أو سياسات. إذا كانت البيانات ناقصة اترك "
        "القيمة null. اجعل التواريخ YYYY-MM-DD والأوقات HH:MM."
    )

    payload = {
        "system_instruction": {"parts": [{"text": system_instruction}]},
        "contents": _recent_messages(state, user_text),
        "generationConfig": {
            "temperature": 0.1,
            "maxOutputTokens": 800,
            "responseMimeType": "application/json",
        },
    }

    available_models = _available_flash_models(api_key, state)
    last_http_error: HTTPError | None = None
    for model in available_models:
        url = f"{GEMINI_API_BASE}/{model}:generateContent"
        request = Request(
            url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "x-goog-api-key": api_key,
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
                response_body = response.read()
            break
        except HTTPError as exc:
            last_http_error = exc
            if exc.code == 404:
                continue
            raise _request_error(exc) from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise GeminiError(
                f"تعذر الاتصال بـGemini خلال {REQUEST_TIMEOUT_SECONDS} ثانية."
            ) from exc
    else:
        raise GeminiError(
            "النماذج التي أتاحها Gemini لهذا المفتاح أعادت 404. تحققي من تفعيل "
            "Generative Language API وصلاحية المفتاح في Google AI Studio."
        ) from last_http_error

    try:
        envelope = json.loads(response_body.decode("utf-8"))
        parts = envelope["candidates"][0]["content"]["parts"]
        content = "".join(
            part["text"] for part in parts if isinstance(part, dict)
        ).strip()
        if content.startswith("```"):
            content = content.removeprefix("```json").removeprefix("```").strip()
            if content.endswith("```"):
                content = content[:-3].strip()
        result = json.loads(content)
        return AssistantIntent.model_validate(result)
    except (
        UnicodeDecodeError,
        json.JSONDecodeError,
        KeyError,
        IndexError,
        TypeError,
        ValidationError,
    ) as exc:
        raise GeminiError(
            "وصل رد غير صالح من Gemini. أعد إرسال الرسالة."
        ) from exc

from __future__ import annotations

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
)
GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
REQUEST_TIMEOUT_SECONDS = 15


class GeminiError(RuntimeError):
    """Raised when Gemini cannot return a valid assistant intent."""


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
            "maxOutputTokens": 500,
            "responseMimeType": "application/json",
        },
    }

    last_http_error: HTTPError | None = None
    for model in GEMINI_MODELS:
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
            if exc.code == 429:
                raise GeminiError(
                    "بلغت حصة Gemini المجانية حد الاستخدام المؤقت. حاول لاحقًا."
                ) from exc
            if exc.code in {400, 401, 403}:
                raise GeminiError(
                    "رفض Gemini مفتاح API أو إعداد المشروع. تحقق من "
                    "GEMINI_API_KEY وتفعيل Gemini API للمفتاح."
                ) from exc
            raise GeminiError(
                f"رفض Gemini الطلب (HTTP {exc.code}). حاول مرة أخرى لاحقًا."
            ) from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise GeminiError(
                f"تعذر الاتصال بـGemini خلال {REQUEST_TIMEOUT_SECONDS} ثانية."
            ) from exc
    else:
        raise GeminiError(
            "لا يتوفر حاليًا نموذج Gemini مدعوم بهذا المفتاح "
            "(خطأ 404). استخدم Gemini 2.5 Flash أو تحقق من تفعيل Gemini API."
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

from __future__ import annotations

import json
from datetime import date
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from pydantic import ValidationError

from policies import COMPLAINT_RESPONSES_AR, DOCTORS_AR, POLICIES_AR
from schemas import AssistantIntent

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
FREE_MODEL = "openrouter/free"
REQUEST_TIMEOUT_SECONDS = 15


class OpenRouterError(RuntimeError):
    """Raised when the LLM provider cannot return a valid assistant intent."""


def _recent_messages(state: Any, user_text: str) -> list[dict[str, str]]:
    messages = state.get("messages", [])
    recent = [
        {"role": item["role"], "content": item["content"][:1500]}
        for item in messages[-8:]
        if item.get("role") in {"user", "assistant"}
        and isinstance(item.get("content"), str)
    ]
    if not recent or recent[-1] != {"role": "user", "content": user_text}:
        recent.append({"role": "user", "content": user_text})
    return recent


def classify_message(api_key: str, user_text: str, state: Any) -> AssistantIntent:
    active_flow = state.get("flow")
    system_prompt = (
        "أنت محلل نوايا لمساعد عيادة أسنان افتراضي. حلل الرسالة وسياق المحادثة "
        "وأعد كائن JSON فقط بالمفاتيح intent, service, appointment_date, "
        "appointment_time, booking_id, policy_topic, complaint_type, "
        "reported_no_show, reply. "
        "القيم المسموحة لـ intent هي create_booking وreschedule وcancel وrefund "
        "وno_show_policy وpolicy_query وcomplaint وgeneral. عند السؤال عن شرط أو سياسة، "
        "استخدم policy_query وحدد policy_topic من: general, services, booking, "
        "cancellation, reschedule, refund, no_show, doctors, complaints, unknown. "
        "إذا عبّر المستخدم عن شكوى، استخدم intent=complaint وحدد complaint_type "
        "من appointment, waiting_time, staff, billing, service, other. "
        "إذا طلب استردادًا وقال إنه لم يحضر الموعد، اجعل reported_no_show=true "
        "ولا تعتبره ملغيًا. "
        "الخدمات المعتمدة: فحص أسنان، تنظيف أسنان، استشارة. اكتب التاريخ بصيغة "
        "YYYY-MM-DD والوقت بصيغة HH:MM، واستخدم null لما لا تعرفه. التاريخ "
        f"اليوم هو {date.today().isoformat()}. حالة المحادثة الحالية: "
        f"{json.dumps(active_flow, ensure_ascii=False)}. "
        f"مرجع السياسات المعتمد: {json.dumps(POLICIES_AR, ensure_ascii=False)}. "
        f"قائمة الأطباء الخيالية: {json.dumps(DOCTORS_AR, ensure_ascii=False)}. "
        f"ردود الشكاوى المعتمدة: "
        f"{json.dumps(COMPLAINT_RESPONSES_AR, ensure_ascii=False)}. "
        "عند سؤال المستخدم عن السياسة، لا تصغ شرطًا من عندك؛ اختر موضوع السياسة "
        "وسيُستخدم النص المعتمد كما هو. إذا لم تجد الجواب في المرجع، اختر unknown. "
        "استخرج فقط ما ذكره المستخدم صراحة أو ما يفهم بوضوح من السياق. لا تدّع "
        "أن حجزًا أو إلغاءً أو استردادًا نُفذ. اجعل reply ردًا عربيًا موجزًا "
        "للاستفسارات العامة فقط؛ لا تقدم تشخيصًا طبيًا ولا تطلب بيانات مريض."
    )
    payload = {
        "model": FREE_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            *_recent_messages(state, user_text),
        ],
        "response_format": {"type": "json_object"},
        "temperature": 0.1,
        "max_tokens": 500,
    }
    request = Request(
        OPENROUTER_URL,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "X-Title": "Mufeed Dental Assistant Demo",
        },
        method="POST",
    )

    try:
        with urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            response_body = response.read()
    except HTTPError as exc:
        if exc.code == 429:
            raise OpenRouterError(
                "النموذج مشغول أو بلغ حد الاستخدام المؤقت. حاول لاحقًا."
            ) from exc
        if exc.code in {400, 401, 403}:
            raise OpenRouterError(
                "رفض OpenRouter مفتاح API. تحقق من صحة OPENROUTER_API_KEY."
            ) from exc
        raise OpenRouterError(
            f"رفض OpenRouter الطلب (HTTP {exc.code}). حاول مرة أخرى لاحقًا."
        ) from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise OpenRouterError(
            f"تعذر الاتصال بـOpenRouter خلال {REQUEST_TIMEOUT_SECONDS} ثانية."
        ) from exc

    try:
        envelope = json.loads(response_body.decode("utf-8"))
        content = envelope["choices"][0]["message"]["content"]
        if isinstance(content, list):
            content = "".join(
                item.get("text", "")
                for item in content
                if isinstance(item, dict)
            )
        if not isinstance(content, str):
            raise TypeError("Assistant response content is not text")
        content = content.strip()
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
        raise OpenRouterError(
            "وصل رد غير مكتمل من النموذج. أعد إرسال رسالتك."
        ) from exc

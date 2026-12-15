from __future__ import annotations

import json
from typing import Any

from openai import OpenAI

from actions import execute_tool

SYSTEM_PROMPT = """
أنت «مفيد»، مساعد محادثة عربي لعيادة أسنان افتراضية في مشروع تعليمي.
أجب بلغة عربية واضحة ومختصرة. ساعد فقط في إنشاء الحجوزات أو تعديلها أو
إلغائها أو الاسترداد التجريبي أو شرح سياسة عدم الحضور. لا تدّع أن العيادة
أو الحجوزات أو المدفوعات حقيقية، ولا تقدم تشخيصًا طبيًا. عند وجود أعراض
طارئة، انصح المستخدم بالتواصل مع طبيب أو خدمات الطوارئ المناسبة.

استخدم الأدوات لتنفيذ الإجراءات ولا تخترع حالة الحجز أو السياسة. اسأل عن
المعلومات الناقصة قبل استدعاء الأداة. لا تنفذ تغييرًا أو إلغاءً أو استردادًا
قبل أن تعرض تفاصيله وتطلب تأكيدًا صريحًا. بعد تجهيز إجراء معلّق، لا تستدعِ
confirm_pending_action إلا إذا كانت آخر رسالة للمستخدم تأكيدًا واضحًا مثل
«نعم» أو «أؤكد». إذا رفض المستخدم أو تراجع، استدع الأداة مع confirmed=false.
كل الحجوزات والاستردادات محاكاة داخل جلسة العرض ولا تحرك أموالًا.
الخدمات المتاحة للحجز: فحص أسنان، تنظيف أسنان، استشارة.
استخدم التاريخ بصيغة YYYY-MM-DD والوقت بصيغة 24 ساعة HH:MM عند استدعاء الأدوات.
"""

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "create_booking",
            "description": "إنشاء حجز تجريبي بعد معرفة الخدمة والتاريخ والوقت.",
            "parameters": {
                "type": "object",
                "properties": {
                    "service": {
                        "type": "string",
                        "enum": ["فحص أسنان", "تنظيف أسنان", "استشارة"],
                    },
                    "appointment_date": {"type": "string", "description": "YYYY-MM-DD"},
                    "appointment_time": {"type": "string", "description": "HH:MM"},
                },
                "required": ["service", "appointment_date", "appointment_time"],
                "additionalProperties": False,
            },
            "strict": True,
        },
    },
    {
        "type": "function",
        "function": {
            "name": "prepare_reschedule",
            "description": "جهّز تغيير موعد، ولا تنفذه قبل تأكيد المستخدم.",
            "parameters": {
                "type": "object",
                "properties": {
                    "booking_id": {"type": "string"},
                    "new_date": {"type": "string", "description": "YYYY-MM-DD"},
                    "new_time": {"type": "string", "description": "HH:MM"},
                },
                "required": ["booking_id", "new_date", "new_time"],
                "additionalProperties": False,
            },
            "strict": True,
        },
    },
    {
        "type": "function",
        "function": {
            "name": "prepare_cancellation",
            "description": "جهّز إلغاء الحجز واعرض التفاصيل لطلب تأكيد المستخدم.",
            "parameters": {
                "type": "object",
                "properties": {"booking_id": {"type": "string"}},
                "required": ["booking_id"],
                "additionalProperties": False,
            },
            "strict": True,
        },
    },
    {
        "type": "function",
        "function": {
            "name": "prepare_refund",
            "description": "تحقق من أهلية الاسترداد التجريبي وجهّزه للتأكيد.",
            "parameters": {
                "type": "object",
                "properties": {"booking_id": {"type": "string"}},
                "required": ["booking_id"],
                "additionalProperties": False,
            },
            "strict": True,
        },
    },
    {
        "type": "function",
        "function": {
            "name": "confirm_pending_action",
            "description": "أكد أو ارفض الإجراء المعلّق فقط بناءً على آخر رسالة المستخدم.",
            "parameters": {
                "type": "object",
                "properties": {"confirmed": {"type": "boolean"}},
                "required": ["confirmed"],
                "additionalProperties": False,
            },
            "strict": True,
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_no_show_policy",
            "description": "إرجاع سياسة عدم الحضور التجريبية.",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
                "additionalProperties": False,
            },
            "strict": True,
        },
    },
]


def get_assistant_reply(
    client: OpenAI,
    model: str,
    conversation: list[dict[str, str]],
    state: Any,
    latest_user_message: str,
) -> str:
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
    ]
    pending = state.get("pending_action")
    if pending:
        messages.append(
            {
                "role": "system",
                "content": (
                    "إجراء بانتظار التأكيد الصريح من المستخدم: "
                    + json.dumps(pending, ensure_ascii=False)
                ),
            }
        )
    messages.extend(conversation[-12:])

    for _ in range(4):
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            tools=TOOLS,
            tool_choice="auto",
        )
        assistant_message = response.choices[0].message
        if not assistant_message.tool_calls:
            return assistant_message.content or "عذرًا، لم أتمكن من صياغة رد. حاول مرة أخرى."

        messages.append(assistant_message.model_dump(exclude_none=True))
        for tool_call in assistant_message.tool_calls:
            try:
                arguments = json.loads(tool_call.function.arguments)
            except json.JSONDecodeError:
                result = {"ok": False, "error": "تعذر فهم مدخلات الإجراء. اطلب التفاصيل مجددًا."}
            except TypeError:
                result = {"ok": False, "error": "تنسيق بيانات الإجراء غير صحيح."}
            else:
                if not isinstance(arguments, dict):
                    result = {"ok": False, "error": "تنسيق بيانات الإجراء غير صحيح."}
                else:
                    result = execute_tool(
                        tool_call.function.name,
                        arguments,
                        state,
                        latest_user_message,
                    )
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": json.dumps(result, ensure_ascii=False),
                }
            )
    return "لم أتمكن من إكمال الإجراء. أعد صياغة طلبك أو جرّب مرة أخرى."

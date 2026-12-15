from __future__ import annotations

import re
import unicodedata
from datetime import date, timedelta
from typing import Any

from actions import (
    confirm_pending_action,
    get_no_show_policy,
    prepare_cancellation,
    prepare_refund,
    prepare_reschedule,
)

AFFIRMATIVE = {"نعم", "نعم اؤكد", "اؤكد", "موافق", "موافقة", "تمام", "نعم تمام", "yes", "ok"}
NEGATIVE = {"لا", "لا اؤكد", "الغاء", "الغ", "no", "cancel"}
SERVICE_ALIASES = {
    "فحص أسنان": ("فحص", "كشف", "معاينة"),
    "تنظيف أسنان": ("تنظيف",),
    "استشارة": ("استشارة",),
}


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    text = text.translate(str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ى": "ي"}))
    text = "".join(
        char for char in text
        if char != "\u0640" and unicodedata.category(char) != "Mn"
    )
    return " ".join(text.split())


def _extract_booking_id(text: str) -> str | None:
    match = re.search(r"\bMF[\s-]*[A-Z0-9]{3,8}\b", text, re.IGNORECASE)
    if not match:
        return None
    return re.sub(r"[\s-]+", "-", match.group(0)).upper()


def _extract_service(text: str) -> str | None:
    for service, aliases in SERVICE_ALIASES.items():
        if any(alias in text for alias in aliases):
            return service
    return None


def _extract_date(text: str) -> str | None:
    match = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", text)
    if match:
        return match.group(1)
    if any(word in text for word in ("بعد غد", "بعد بكره", "بعد بكرة")):
        return (date.today() + timedelta(days=2)).isoformat()
    if any(word in text for word in ("غدا", "بكره", "بكرة")):
        return (date.today() + timedelta(days=1)).isoformat()
    return None


def _extract_time(text: str) -> str | None:
    digits = text.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    match = re.search(r"(?<!\d)([01]?\d|2[0-3]):([0-5]\d)(?!\d)", digits)
    if not match:
        return None
    return f"{int(match.group(1)):02d}:{match.group(2)}"


def _format_booking(booking: dict[str, Any]) -> str:
    return (
        f"\n\n**رقم الحجز:** `{booking['booking_id']}`"
        f"\n\n**الخدمة:** {booking['service']}"
        f"\n\n**التاريخ والوقت:** {booking['date']} — {booking['time']}"
    )


def _prepare_flow(state: Any, flow: dict[str, Any], text: str) -> str:
    flow_type = flow["type"]
    booking_id = flow.get("booking_id") or _extract_booking_id(text)
    if booking_id:
        flow["booking_id"] = booking_id

    if flow_type == "create":
        flow["service"] = flow.get("service") or _extract_service(text)
        flow["date"] = flow.get("date") or _extract_date(text)
        flow["time"] = flow.get("time") or _extract_time(text)
        missing = []
        if not flow["service"]:
            missing.append("الخدمة (فحص أسنان أو تنظيف أسنان أو استشارة)")
        if not flow["date"]:
            missing.append("التاريخ بصيغة YYYY-MM-DD أو اكتب «غدًا»")
        if not flow["time"]:
            missing.append("الوقت بصيغة 24 ساعة، مثل 10:30")
        if missing:
            state["flow"] = flow
            return "لإكمال الحجز التجريبي، أحتاج " + "، و".join(missing) + "."
        state["pending_action"] = {
            "type": "create",
            "service": flow["service"],
            "new_date": flow["date"],
            "new_time": flow["time"],
        }
        state["flow"] = None
        return (
            f"سأحجز **{flow['service']}** بتاريخ **{flow['date']}** "
            f"الساعة **{flow['time']}**. هل تؤكد؟ أجب بنعم أو لا."
        )

    if not flow.get("booking_id"):
        state["flow"] = flow
        return "أرسل رقم الحجز التجريبي. يمكنك تجربة الرقم `MF-2048`."

    if flow_type == "cancel":
        try:
            result = prepare_cancellation(state["bookings"], flow["booking_id"])
        except ValueError as exc:
            state["flow"] = None
            return str(exc)
        state["pending_action"] = result["pending_action"]
        state["flow"] = None
        return result["message"] + " هل تؤكد الإلغاء؟ أجب بنعم أو لا."

    if flow_type == "refund":
        try:
            result = prepare_refund(state["bookings"], flow["booking_id"])
        except ValueError as exc:
            state["flow"] = None
            return str(exc)
        state["pending_action"] = result["pending_action"]
        state["flow"] = None
        return result["message"] + " هل تؤكد المحاكاة؟ أجب بنعم أو لا."

    if flow_type == "reschedule":
        flow["date"] = flow.get("date") or _extract_date(text)
        flow["time"] = flow.get("time") or _extract_time(text)
        missing = []
        if not flow["date"]:
            missing.append("التاريخ الجديد بصيغة YYYY-MM-DD أو اكتب «غدًا»")
        if not flow["time"]:
            missing.append("الوقت الجديد بصيغة 24 ساعة، مثل 10:30")
        if missing:
            state["flow"] = flow
            return "لتعديل الموعد، أحتاج " + "، و".join(missing) + "."
        try:
            result = prepare_reschedule(
                state["bookings"],
                flow["booking_id"],
                flow["date"],
                flow["time"],
            )
        except ValueError as exc:
            state["flow"] = None
            return str(exc)
        state["pending_action"] = result["pending_action"]
        state["flow"] = None
        return result["message"] + " هل تؤكد التغيير؟ أجب بنعم أو لا."

    state["flow"] = None
    return "لم أتعرف على الإجراء المطلوب. جرّب بدء حجز أو تعديل أو إلغاء."


def _handle_pending_action(user_text: str, state: Any) -> str:
    normalized = _normalize(user_text)
    if normalized not in AFFIRMATIVE and normalized not in NEGATIVE:
        return "يوجد إجراء بانتظار التأكيد. أجب «نعم» للتنفيذ أو «لا» للإلغاء."
    try:
        result = confirm_pending_action(
            state["bookings"],
            state.get("pending_action"),
            normalized in AFFIRMATIVE,
            user_text,
        )
    except ValueError as exc:
        return str(exc)
    state["pending_action"] = None
    if result.get("booking"):
        return result["message"] + _format_booking(result["booking"])
    return result["message"]


def get_assistant_reply(user_text: str, state: Any) -> str:
    normalized = _normalize(user_text)
    if state.get("pending_action"):
        return _handle_pending_action(user_text, state)

    current_flow = state.get("flow")
    if current_flow:
        return _prepare_flow(state, current_flow, normalized)

    if any(word in normalized for word in ("استرداد", "استرجاع", "refund")):
        state["flow"] = {"type": "refund"}
        return _prepare_flow(state, state["flow"], normalized)

    if any(
        word in normalized
        for word in ("سياسه عدم الحضور", "سياسة عدم الحضور", "عدم الحضور", "لم احضر")
    ):
        return get_no_show_policy()["policy"]

    if any(word in normalized for word in ("اعاده جدوله", "تعديل موعد", "تغيير الموعد", "غير موعد")):
        state["flow"] = {"type": "reschedule"}
        return _prepare_flow(state, state["flow"], normalized)

    if any(word in normalized for word in ("الغاء", "الغي", "cancel")):
        state["flow"] = {"type": "cancel"}
        return _prepare_flow(state, state["flow"], normalized)

    if any(word in normalized for word in ("احجز", "حجز موعد", "موعد جديد", "book appointment")):
        state["flow"] = {"type": "create"}
        return _prepare_flow(state, state["flow"], normalized)

    return (
        "أستطيع مساعدتك في **حجز موعد** أو **تعديل موعد** أو **إلغاء حجز**، "
        "وشرح **سياسة عدم الحضور** أو **الاسترداد التجريبي**. "
        "اكتب ما تريد أو اختر أحد الأزرار أعلاه."
    )

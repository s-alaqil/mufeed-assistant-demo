from __future__ import annotations

import re
import unicodedata
from datetime import date, timedelta
from typing import Any

from pydantic import ValidationError

from actions import (
    confirm_pending_action,
    get_no_show_policy,
    prepare_cancellation,
    prepare_refund,
    prepare_reschedule,
)
from schemas import (
    AssistantIntent,
    AppointmentRequest,
    RescheduleRequest,
    ServiceSelection,
    validation_message,
)
from openai_client import OpenAIError, classify_message
from policies import COMPLAINT_RESPONSES_AR, POLICIES_AR

AFFIRMATIVE = {"نعم", "نعم اؤكد", "اؤكد", "موافق", "موافقة", "تمام", "نعم تمام", "yes", "ok", "aywa", "aiwa", "na3am"}
NEGATIVE = {"لا", "لا اؤكد", "الغاء", "الغ", "no", "cancel", "la2"}
SERVICE_ALIASES = {
    "فحص أسنان": ("فحص", "كشف", "معاينة"),
    "تنظيف أسنان": ("تنظيف",),
    "استشارة": ("استشارة",),
}
SERVICE_REQUEST_WORDS = {
    "اريد",
    "ابغى",
    "ابغي",
    "ابي",
    "احتاج",
    "احجز",
    "حجز",
    "موعد",
    "جديد",
    "خدمه",
}
COMPLAINT_MARKERS = ("مشك", "شكوى", "شكايه", "complaint", "problem")
NO_SHOW_MARKERS = (
    "لم احضر",
    "ما حضرت",
    "عدم الحضور",
    "فاتني الموعد",
    "no show",
    "did not attend",
    "didn't attend",
)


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


def _explicit_booking_request(text: str) -> bool:
    if any(word in text for word in COMPLAINT_MARKERS):
        return False
    if re.search(r"\b(?:كيف|شلون|ازاي|شروط|سياسه|how|policy)\b", text):
        return False
    if re.search(r"\b(?:لا|ما|مو|dont|don't|not)\s+(?:اريد|ابي|ابغى|احجز|حجز|want|book)\b", text):
        return False
    return bool(re.search(
        r"\b(?:(?:اريد|ابي|ابغى|ابغي|ارغب|احتاج)\s+(?:ان\s+)?(?:احجز|حجز)"
        r"|احجز\s+(?:لي\s+)?موعد"
        r"|book\s+(?:an?\s+)?appointment)\b",
        text,
    ))


def _standalone_service(text: str) -> str | None:
    text = text.strip(" .،,!?؟")
    for service, aliases in SERVICE_ALIASES.items():
        if text in {_normalize(service), *(_normalize(alias) for alias in aliases)}:
            return service
    return None


def _is_flow_detail(text: str, flow_type: str, service: str | None) -> bool:
    if flow_type == "create" and service:
        return True
    if flow_type in {"create", "reschedule"} and (
        re.fullmatch(r"(?:غدا|بكره|بكرة|بعد غد|بعد بكره|بعد بكرة|20\d{2}-\d{2}-\d{2})", text)
        or re.fullmatch(r"(?:(?:الوقت|الساعه|الساعة|time)\s*)?\d{1,2}:\d{2}", text)
    ):
        return True
    return bool(
        flow_type in {"cancel", "reschedule", "refund"}
        and re.fullmatch(r"mf[\s-]*[a-z0-9]{3,8}", text)
    )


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


def _complaint_type(text: str) -> str:
    complaint_terms = {
        "appointment": ("حجز", "موعد", "الغاء", "تعديل", "booking", "appointment"),
        "waiting_time": ("انتظار", "تأخير", "تاخير", "انتظرت", "wait", "late"),
        "staff": ("موظف", "موظفة", "تعامل", "استقبال", "staff"),
        "billing": ("رسوم", "مبلغ", "دفع", "استرداد", "refund", "payment"),
        "service": ("الخدمة", "خدمه", "تنظيف", "فحص", "service"),
    }
    for complaint_type, terms in complaint_terms.items():
        if any(term in text for term in terms):
            return complaint_type
    return "other"


def _reports_no_show(text: str) -> bool:
    return any(marker in text for marker in NO_SHOW_MARKERS)


def _prepare_flow(state: Any, flow: dict[str, Any], text: str) -> str:
    flow_type = flow["type"]
    if flow_type == "refund" and _reports_no_show(text):
        flow["reported_no_show"] = True
    booking_id = flow.get("booking_id") or _extract_booking_id(text)
    if booking_id:
        flow["booking_id"] = booking_id

    if flow_type == "create":
        flow.setdefault("service", None)
        if not flow.get("service"):
            service = _extract_service(text)
            if service:
                flow["service"] = service
            elif text.strip() and not _extract_date(text) and not _extract_time(text):
                candidate = " ".join(
                    word for word in text.split() if word not in SERVICE_REQUEST_WORDS
                )
                if candidate:
                    try:
                        flow["service"] = ServiceSelection.model_validate(
                            {"service": candidate}
                        ).service.value
                    except ValidationError as exc:
                        state["flow"] = flow
                        return validation_message(exc, candidate)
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
        try:
            request = AppointmentRequest.model_validate(
                {
                    "service": flow["service"],
                    "appointment_date": flow["date"],
                    "appointment_time": flow["time"],
                }
            )
        except ValidationError as exc:
            invalid_fields = {
                str(error["loc"][0])
                for error in exc.errors()
                if error.get("loc")
            }
            if "appointment_date" in invalid_fields:
                flow["date"] = None
            if "appointment_time" in invalid_fields:
                flow["time"] = None
            state["flow"] = flow
            return validation_message(exc, flow["service"])
        state["pending_action"] = {
            "type": "create",
            "service": request.service.value,
            "new_date": request.appointment_date.isoformat(),
            "new_time": request.appointment_time.strftime("%H:%M"),
        }
        state["flow"] = None
        return (
            f"سأحجز **{request.service.value}** بتاريخ "
            f"**{request.appointment_date.isoformat()}** دون تحديد طبيب، الساعة "
            f"**{request.appointment_time.strftime('%H:%M')}**. هل تؤكد؟ أجب بنعم أو لا."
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
            result = prepare_refund(
                state["bookings"],
                flow["booking_id"],
                reported_no_show=flow.get("reported_no_show", False),
            )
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
            request = RescheduleRequest.model_validate(
                {
                    "booking_id": flow["booking_id"],
                    "new_date": flow["date"],
                    "new_time": flow["time"],
                }
            )
            result = prepare_reschedule(
                state["bookings"],
                request.booking_id,
                request.new_date.isoformat(),
                request.new_time.strftime("%H:%M"),
            )
        except ValidationError as exc:
            invalid_fields = {
                str(error["loc"][0])
                for error in exc.errors()
                if error.get("loc")
            }
            if "new_date" in invalid_fields:
                flow["date"] = None
            if "new_time" in invalid_fields:
                flow["time"] = None
            state["flow"] = flow
            return validation_message(exc)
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


def _get_rule_based_assistant_reply(user_text: str, state: Any) -> str:
    normalized = _normalize(user_text)
    if state.get("pending_action"):
        return _handle_pending_action(user_text, state)

    if any(
        phrase in normalized
        for phrase in ("انواع الشكاوي", "قائمه الشكاوي", "ما الشكاوي")
    ):
        state["flow"] = None
        return POLICIES_AR["complaints"]

    if any(word in normalized for word in ("طبيب", "اطباء", "دكتور", "doctor")):
        state["flow"] = None
        return POLICIES_AR["doctors"]

    if any(
        phrase in normalized
        for phrase in ("شروط الاسترداد", "سياسة الاسترداد", "رسوم الاسترداد")
    ):
        state["flow"] = None
        return POLICIES_AR["refund"]

    if any(marker in normalized for marker in COMPLAINT_MARKERS):
        state["flow"] = None
        return COMPLAINT_RESPONSES_AR[_complaint_type(normalized)]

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
    )


def _handle_model_intent(user_text: str, state: Any, intent: AssistantIntent) -> str:
    normalized = _normalize(user_text)
    if intent.intent in {"policy_query", "greeting"}:
        detail = normalized.strip(" .،,!?؟")
        service = _standalone_service(detail)
        current_flow = state.get("flow") or {}
        if _explicit_booking_request(normalized):
            intent = intent.model_copy(update={"intent": "create_booking"})
        elif current_flow and _is_flow_detail(detail, current_flow["type"], service):
            flow_intents = {
                "create": "create_booking", "reschedule": "reschedule",
                "cancel": "cancel", "refund": "refund",
            }
            updates = {"intent": flow_intents[current_flow["type"]]}
            if service:
                updates["service"] = service
            intent = intent.model_copy(update=updates)

    if intent.intent == "policy_query":
        return POLICIES_AR[intent.policy_topic or "unknown"]
    if intent.intent == "complaint":
        return COMPLAINT_RESPONSES_AR[intent.complaint_type or "other"]
    if intent.intent == "greeting":
        return "أهلًا بك! كيف أستطيع مساعدتك في خدمات العيادة التجريبية؟"

    flow_type = {
        "create_booking": "create",
        "reschedule": "reschedule",
        "cancel": "cancel",
        "refund": "refund",
    }[intent.intent]
    current_flow = state.get("flow")
    flow = (
        dict(current_flow)
        if current_flow and current_flow.get("type") == flow_type
        else {"type": flow_type}
    )

    if intent.service and flow_type == "create":
        try:
            flow["service"] = ServiceSelection.model_validate(
                {"service": intent.service}
            ).service.value
        except ValidationError as exc:
            return validation_message(exc, intent.service)
    appointment_date = intent.appointment_date or _extract_date(normalized)
    appointment_time = intent.appointment_time or _extract_time(normalized)
    if appointment_date:
        flow["date"] = appointment_date
    if appointment_time:
        flow["time"] = appointment_time
    booking_id = _extract_booking_id(user_text)
    if booking_id:
        flow["booking_id"] = booking_id
    if flow_type == "refund" and intent.reported_no_show:
        flow["reported_no_show"] = True

    state["flow"] = flow
    reply = _prepare_flow(state, flow, "")
    if flow_type == "create" and re.search(r"\b(?:دكتور\w*|طبيب\w*|doctor|dr)\b", normalized):
        return "الحجز التجريبي لا يدعم اختيار طبيب أو التحقق من توفره.\n\n" + reply
    return reply


def get_assistant_reply(user_text: str, state: Any, api_key: str | None = None) -> str:
    if state.get("pending_action"):
        return _handle_pending_action(user_text, state)
    if not api_key:
        return _get_rule_based_assistant_reply(user_text, state)
    try:
        flow = state.get("flow") or {}
        intent = classify_message(api_key, user_text, flow.get("type"))
    except OpenAIError as exc:
        return f"تعذر فهم الرسالة عبر OpenAI: {exc} لم يُنفذ أي إجراء."
    return _handle_model_intent(user_text, state, intent)

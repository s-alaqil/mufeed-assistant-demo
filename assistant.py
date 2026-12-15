from __future__ import annotations

import re
import unicodedata
from datetime import date, timedelta
from typing import Any

from pydantic import ValidationError

from actions import (
    CONFIRMATION_WORDS,
    REJECTION_WORDS,
    confirm_pending_action,
    get_no_show_policy,
    normalize_confirmation,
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
from policies import COMPLAINT_RESPONSES_AR, COMPLAINT_TYPES_AR, DOCTORS_AR, POLICIES_AR

SERVICE_ALIASES = {
    "فحص أسنان": ("فحص", "كشف", "معاينة", "checkup", "check-up", "check up", "dental examination", "fa7s", "kashf"),
    "تنظيف أسنان": ("تنظيف", "cleaning", "teeth cleaning", "dental cleaning", "tanthif", "tanzeef"),
    "استشارة": ("استشارة", "استشاره", "consultation", "consult", "istishara", "esteshara"),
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
    text = text.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789"))
    text = "".join(
        char for char in text
        if char != "\u0640" and unicodedata.category(char) != "Mn"
    )
    return " ".join(text.split())


def _wants_complaint(text: str) -> bool:
    phrases = {
        "مساعده", "مساعدة", "اريد تقديم شكوى", "ابغى اقدم شكوى",
        "لدي شكوى", "عندي شكوى", "ابي اقدم شكوى", "أريد تقديم شكوى",
        "أبي أشتكي", "أبغى أشتكي", "أريد أن أشتكي",
        "help", "complaint", "file a complaint", "i want to complain",
        "i have a complaint", "i want to make a complaint",
        "shakwa", "shakwaa", "3andi shakwa", "abgha ashtaki", "abi ashtaki",
    }
    return _normalize(text).strip(" .،,!?؟") in {_normalize(phrase) for phrase in phrases}


def _complaint_reply(user_text: str, state: Any) -> str:
    flow = state["flow"]
    normalized = _normalize(user_text).strip(" .،,!?؟")
    if normalized in {_normalize(text) for text in (
        "إلغاء الشكوى", "إلغاء الشكاية", "cancel complaint", "cancel the complaint", "alghi el shakwa",
    )}:
        state["flow"] = flow.get("previous_flow")
        return "تم إلغاء الشكوى دون إرسالها." + (
            " يمكنك متابعة طلبك السابق." if state["flow"] else ""
        )
    if _wants_complaint(user_text):
        if flow.get("complaint_type"):
            return "اكتب تفاصيل شكواك دون معلومات شخصية أو صحية حساسة."
        return "اختر نوع الشكوى من الأزرار أو اكتب نوعها."
    if not flow.get("complaint_type"):
        aliases = {
            "appointment": ("موعد", "الموعد", "حجز", "الحجز", "مشكلة في الموعد", "appointment", "booking", "maw3ed", "7ajz"),
            "waiting_time": ("انتظار", "الانتظار", "تأخير", "التأخير", "waiting", "waiting time", "delay", "late", "entezar", "ta5eer"),
            "staff": ("الموظفين", "الموظف", "التعامل", "الاستقبال", "staff", "reception", "employees", "mowazaf", "esteqbal"),
            "billing": ("الرسوم", "الدفع", "الفاتورة", "billing", "payment", "fees", "refund", "daf3", "flos"),
            "service": ("خدمة", "service", "treatment", "5edma", "khedma"),
            "other": ("أخرى", "اخرى", "غير ذلك", "other", "other complaint", "a5ra"),
        }
        complaint_type = next((
            key for key, label in COMPLAINT_TYPES_AR.items()
            if normalized in {_normalize(item) for item in (label, *aliases[key])}
        ), None)
        if not complaint_type:
            return "لم أتعرف على نوع الشكوى. اختر نوعًا من الأزرار المتاحة."
        flow["complaint_type"] = complaint_type
        return "اكتب تفاصيل شكواك باختصار، دون معلومات شخصية أو صحية حساسة."
    if not user_text.strip():
        return "يرجى كتابة تفاصيل الشكوى قبل المتابعة."
    if len(user_text) > 2000:
        return "الشكوى طويلة جدًا؛ اختصرها إلى 2000 حرف أو أقل."
    label = COMPLAINT_TYPES_AR[flow["complaint_type"]]
    state["flow"] = flow.get("previous_flow")
    reply = (
        f"شكرًا لمشاركتنا شكواك بشأن **{label}**، ونعتذر عن تجربتك. "
        "في نظام فعلي سيتواصل معك ممثل خدمة العملاء. "
        "هذه محاكاة فقط؛ لم تُرسل الشكوى ولن يحدث تواصل فعلي."
    )
    return reply + (" يمكنك متابعة طلبك السابق." if state["flow"] else "")


def _extract_doctor(text: str) -> str | None:
    normalized = _normalize(text)
    matches = [
        doctor["name"]
        for doctor in DOCTORS_AR
        if any(
            re.search(rf"(?<!\w){re.escape(_normalize(alias))}(?!\w)", normalized)
            for alias in doctor["aliases"]
        )
    ]
    return matches[0] if len(matches) == 1 else None


def _mentions_doctor(text: str) -> bool:
    return bool(re.search(r"\b(?:ال)?(?:دكتور\w*|طبيب\w*|doctor|dr)\b", _normalize(text)))


def _doctor_selection_requested(text: str) -> bool:
    normalized = _normalize(text)
    if _extract_doctor(normalized) and not re.search(r"\b(?:من|معلومات|who|about)\b", normalized):
        return True
    return _mentions_doctor(normalized) and bool(re.search(
        r"\b(?:اختيار|اختار|اختر|تحديد|احدد|ابي|اريد|ابغى|عند|مع|choose|select|with)\b",
        normalized,
    ))


def _no_doctor_preference(text: str) -> bool:
    return bool(re.search(
        r"\b(?:بدون تفضيل|بدون طبيب|لا يهم|اي طبيب|اي دكتور|"
        r"no preference|any doctor|no specific doctor|ay doctor|ay dokto?r)\b",
        _normalize(text),
    ))


def _doctor_options() -> str:
    doctors = "، ".join(f"{doctor['name']} ({doctor['specialty']})" for doctor in DOCTORS_AR)
    return (
        f"اختيار الطبيب اختياري. الأطباء: {doctors}. "
        "اكتب اسم الطبيب أو «بدون تفضيل». لا نتحقق من توفر المواعيد الفعلية."
    )


def _choose_doctor(user_text: str, state: Any) -> str:
    flow = state["flow"]
    text = _normalize(user_text).strip(" .،,!?؟")
    if text in {"الغاء الحجز", "الغاء الطلب", "cancel booking"}:
        state["flow"] = None
        return "تم إلغاء طلب الحجز دون إجراء أي تغيير."
    no_preference = _no_doctor_preference(text)
    doctor = _extract_doctor(user_text)
    if not doctor and not no_preference:
        return "لم أتعرف على الطبيب المطلوب. " + _doctor_options()
    flow["doctor"] = doctor
    flow.pop("choosing_doctor", None)
    return _prepare_flow(state, flow, "")


def _extract_booking_id(text: str) -> str | None:
    match = re.search(r"\bMF[\s-]*[A-Z0-9]{3,8}\b", text, re.IGNORECASE)
    if not match:
        return None
    return re.sub(r"[\s-]+", "-", match.group(0)).upper()


def _extract_service(text: str) -> str | None:
    for service, aliases in SERVICE_ALIASES.items():
        if any(re.search(rf"(?<!\w){re.escape(_normalize(alias))}(?!\w)", text) for alias in aliases):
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
    doctor = booking.get("doctor") or "دون تحديد طبيب"
    doctor = _extract_doctor(doctor) or doctor
    return (
        f"\n\n**رقم الحجز:** `{booking['booking_id']}`"
        f"\n\n**الخدمة:** {booking['service']}"
        f"\n\n**الطبيب:** {doctor}"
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
            if flow.get("doctor_first"):
                if not flow["service"]:
                    return "اختر الخدمة: فحص أسنان، تنظيف أسنان، أو استشارة."
                return "اختر تاريخ ووقت الموعد، أو اكتب التاريخ بصيغة YYYY-MM-DD والوقت مثل 10:30."
            return "لإكمال الحجز الافتراضي، أحتاج " + "، و".join(missing) + "."
        try:
            request = AppointmentRequest.model_validate(
                {
                    "service": flow["service"],
                    "appointment_date": flow["date"],
                    "appointment_time": flow["time"],
                    "doctor": flow.get("doctor"),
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
            "doctor": request.doctor,
            "doctor_first": bool(flow.get("doctor_first")),
        }
        state["flow"] = None
        doctor_text = f"مع **{request.doctor}**" if request.doctor else "دون تحديد طبيب"
        return (
            f"سأحجز **{request.service.value}** بتاريخ "
            f"**{request.appointment_date.isoformat()}** {doctor_text}، الساعة "
            f"**{request.appointment_time.strftime('%H:%M')}**. هل تؤكد؟ أجب بنعم أو لا. "
            "يمكنك اختيار الطبيب قبل التأكيد بكتابة اسمه أو «أريد تحديد الطبيب»."
        )

    if not flow.get("booking_id"):
        state["flow"] = flow
        return "أرسل رقم الحجز الافتراضي. يمكنك تجربة الرقم `MF-2048`."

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
    pending = state.get("pending_action") or {}
    if pending.get("type") == "create" and (
        _mentions_doctor(normalized) or _extract_doctor(normalized)
        or _no_doctor_preference(normalized)
    ):
        state["flow"] = {
            "type": "create",
            "service": pending["service"],
            "date": pending["new_date"],
            "time": pending["new_time"],
            "doctor": pending.get("doctor"),
            "doctor_first": bool(pending.get("doctor_first")),
            "choosing_doctor": True,
        }
        state["pending_action"] = None
        if _extract_doctor(normalized) or _no_doctor_preference(normalized):
            return _choose_doctor(user_text, state)
        return _doctor_options()
    confirmation = normalize_confirmation(user_text)
    affirmative = {normalize_confirmation(word) for word in CONFIRMATION_WORDS}
    negative = {normalize_confirmation(word) for word in REJECTION_WORDS}
    if confirmation not in affirmative and confirmation not in negative:
        return "يوجد إجراء بانتظار التأكيد. أجب «نعم» للتنفيذ أو «لا» للإلغاء."
    try:
        result = confirm_pending_action(
            state["bookings"],
            state.get("pending_action"),
            confirmation in affirmative,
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

    current_flow = state.get("flow")
    if not current_flow and _explicit_booking_request(normalized) and (
        _mentions_doctor(normalized) or _extract_doctor(normalized)
    ):
        flow = {
            "type": "create",
            "service": _extract_service(normalized),
            "date": _extract_date(normalized),
            "time": _extract_time(normalized),
        }
        state["flow"] = flow
        if _no_doctor_preference(normalized):
            return _prepare_flow(state, flow, "")
        doctor = _extract_doctor(normalized)
        if doctor:
            flow["doctor"] = doctor
            return _prepare_flow(state, flow, "")
        flow["choosing_doctor"] = True
        return _doctor_options()
    if current_flow and current_flow.get("type") == "create" and _doctor_selection_requested(normalized):
        current_flow["choosing_doctor"] = True
        if _extract_doctor(normalized):
            return _choose_doctor(user_text, state)
        return _doctor_options()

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
        elif current_flow and (
            _is_flow_detail(detail, current_flow["type"], service)
            or (current_flow["type"] == "create" and _doctor_selection_requested(detail))
        ):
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
        state["flow"] = {"type": "complaint", "previous_flow": state.get("flow")}
        return "آسف لما حدث. اختر نوع الشكوى من الأزرار أو اكتب نوعها."
    if intent.intent == "greeting":
        return "أهلًا بك! كيف أستطيع مساعدتك في خدمات العيادة الافتراضية؟"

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
    if flow_type == "create":
        doctor = _extract_doctor(user_text)
        if _no_doctor_preference(user_text):
            flow["doctor"] = None
        elif doctor:
            flow["doctor"] = doctor
        elif intent.doctor or _mentions_doctor(user_text):
            flow["choosing_doctor"] = True
            return _doctor_options()
    return _prepare_flow(state, flow, "")


def get_assistant_reply(user_text: str, state: Any, api_key: str | None = None) -> str:
    if state.get("pending_action"):
        if _wants_complaint(user_text):
            return "يوجد إجراء بانتظار التأكيد. أكّده أو ألغِه أولًا، ثم ابدأ الشكوى."
        return _handle_pending_action(user_text, state)
    flow = state.get("flow") or {}
    if flow.get("type") == "complaint":
        return _complaint_reply(user_text, state)
    if _wants_complaint(user_text):
        state["flow"] = {"type": "complaint", "previous_flow": flow or None}
        return "اختر نوع الشكوى من الأزرار أو اكتب نوعها."
    if flow.get("choosing_doctor"):
        return _choose_doctor(user_text, state)
    if not flow and _doctor_selection_requested(user_text) and not _explicit_booking_request(_normalize(user_text)):
        state["flow"] = {"type": "create", "doctor_first": True, "choosing_doctor": True}
        if _extract_doctor(user_text) or _no_doctor_preference(user_text):
            return _choose_doctor(user_text, state)
        return _doctor_options()
    if flow.get("doctor_first"):
        normalized = _normalize(user_text).strip(" .،,!?؟")
        service = _standalone_service(normalized)
        if not flow.get("service") and service:
            return _prepare_flow(state, flow, normalized)
        if flow.get("service") and re.fullmatch(r"20\d{2}-\d{2}-\d{2}\s+\d{1,2}:\d{2}", normalized):
            flow["date"] = _extract_date(normalized)
            flow["time"] = _extract_time(normalized)
            return _prepare_flow(state, flow, "")
    if not api_key:
        return _get_rule_based_assistant_reply(user_text, state)
    try:
        intent = classify_message(api_key, user_text, flow.get("type"))
    except OpenAIError as exc:
        return f"تعذر فهم الرسالة عبر OpenAI: {exc} لم يُنفذ أي إجراء."
    return _handle_model_intent(user_text, state, intent)

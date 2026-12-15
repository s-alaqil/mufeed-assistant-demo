from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any
from uuid import uuid4

from policies import NO_SHOW_POLICY, REFUND_NOTICE

SERVICES = {"فحص أسنان", "تنظيف أسنان", "استشارة"}

CONFIRMATION_WORDS = {
    "نعم",
    "نعم أؤكد",
    "أؤكد",
    "موافق",
    "موافقة",
    "yes",
    "yes confirm",
    "confirm",
}


def _validate_date(value: Any) -> str:
    if not isinstance(value, str):
        raise ValueError("أرسل التاريخ بصيغة YYYY-MM-DD.")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("صيغة التاريخ غير صحيحة. استخدم YYYY-MM-DD.") from exc
    if parsed.isoformat() != value:
        raise ValueError("صيغة التاريخ غير صحيحة. استخدم YYYY-MM-DD.")
    if parsed < date.today():
        raise ValueError("لا يمكن اختيار تاريخ سابق.")
    return parsed.isoformat()


def _validate_time(value: Any) -> str:
    if not isinstance(value, str):
        raise ValueError("أرسل الوقت بصيغة 24 ساعة مثل 10:30.")
    try:
        return datetime.strptime(value, "%H:%M").strftime("%H:%M")
    except ValueError as exc:
        raise ValueError("صيغة الوقت غير صحيحة. استخدم HH:MM بنظام 24 ساعة.") from exc


def seed_bookings() -> dict[str, dict[str, Any]]:
    demo_date = date.today() + timedelta(days=7)
    booking_id = "MF-2048"
    return {
        booking_id: {
            "booking_id": booking_id,
            "service": "فحص أسنان",
            "date": demo_date.isoformat(),
            "time": "10:30",
            "status": "confirmed",
            "payment_status": "paid_demo",
            "refund_status": "not_requested",
        }
    }


def _find_booking(bookings: dict[str, dict[str, Any]], booking_id: Any) -> dict[str, Any]:
    if not isinstance(booking_id, str) or not booking_id.strip():
        raise ValueError("أرسل رقم الحجز.")
    booking = bookings.get(booking_id.strip().upper())
    if booking is None:
        raise ValueError("لم أجد هذا الحجز في سجلات العرض التجريبية.")
    return booking


def create_booking(
    bookings: dict[str, dict[str, Any]],
    appointment_date: Any,
    appointment_time: Any,
    service: Any,
) -> dict[str, Any]:
    if not isinstance(service, str) or service not in SERVICES:
        raise ValueError("اختر خدمة من: فحص أسنان، تنظيف أسنان، استشارة.")
    normalized_date = _validate_date(appointment_date)
    normalized_time = _validate_time(appointment_time)
    booking_id = f"MF-{uuid4().hex[:6].upper()}"
    booking = {
        "booking_id": booking_id,
        "service": service,
        "date": normalized_date,
        "time": normalized_time,
        "status": "confirmed",
        "payment_status": "paid_demo",
        "refund_status": "not_requested",
    }
    bookings[booking_id] = booking
    return {"ok": True, "message": "تم إنشاء حجز تجريبي.", "booking": booking}


def prepare_reschedule(
    bookings: dict[str, dict[str, Any]],
    booking_id: Any,
    new_date: Any,
    new_time: Any,
) -> dict[str, Any]:
    booking = _find_booking(bookings, booking_id)
    if booking["status"] != "confirmed":
        raise ValueError("يمكن تعديل الحجوزات المؤكدة فقط.")
    normalized_date = _validate_date(new_date)
    normalized_time = _validate_time(new_time)
    pending_action = {
        "type": "reschedule",
        "booking_id": booking["booking_id"],
        "new_date": normalized_date,
        "new_time": normalized_time,
    }
    return {
        "ok": True,
        "pending_action": pending_action,
        "message": (
            f"سيتم تغيير الحجز {booking['booking_id']} إلى "
            f"{normalized_date} الساعة {normalized_time}. اطلب تأكيد المستخدم "
            "قبل تنفيذ التغيير."
        ),
    }


def prepare_cancellation(
    bookings: dict[str, dict[str, Any]],
    booking_id: Any,
) -> dict[str, Any]:
    booking = _find_booking(bookings, booking_id)
    if booking["status"] != "confirmed":
        raise ValueError("يمكن إلغاء الحجوزات المؤكدة فقط.")
    pending_action = {
        "type": "cancel",
        "booking_id": booking["booking_id"],
    }
    return {
        "ok": True,
        "pending_action": pending_action,
        "message": (
            f"الحجز {booking['booking_id']} بتاريخ {booking['date']} "
            f"الساعة {booking['time']}. اطلب تأكيد المستخدم قبل الإلغاء."
        ),
    }


def prepare_refund(
    bookings: dict[str, dict[str, Any]],
    booking_id: Any,
) -> dict[str, Any]:
    booking = _find_booking(bookings, booking_id)
    if booking["status"] == "no_show":
        raise ValueError(f"الحجوزات التي لم يحضر صاحبها غير مؤهلة. {REFUND_NOTICE}")
    if booking["status"] != "cancelled":
        raise ValueError("ألغِ الحجز أولًا قبل طلب الاسترداد التجريبي.")
    if booking["payment_status"] != "paid_demo":
        raise ValueError("لا يوجد دفع تجريبي مسجل لهذا الحجز.")
    if booking["refund_status"] == "simulated_refunded":
        raise ValueError("تم تسجيل الاسترداد التجريبي لهذا الحجز مسبقًا.")

    appointment = datetime.fromisoformat(f"{booking['date']}T{booking['time']}")
    hours_until_appointment = (appointment - datetime.now()).total_seconds() / 3600
    if hours_until_appointment < 24:
        raise ValueError(
            f"هذا الحجز غير مؤهل حسب السياسة التجريبية. {REFUND_NOTICE}"
        )

    return {
        "ok": True,
        "pending_action": {
            "type": "refund",
            "booking_id": booking["booking_id"],
        },
        "message": (
            f"الحجز مؤهل لمحاكاة الاسترداد. {REFUND_NOTICE} "
            "اطلب تأكيد المستخدم قبل تسجيل المحاكاة."
        ),
    }


def confirm_pending_action(
    bookings: dict[str, dict[str, Any]],
    pending_action: dict[str, Any] | None,
    confirmed: Any,
    latest_user_message: str,
) -> dict[str, Any]:
    if not pending_action:
        raise ValueError("لا يوجد إجراء بانتظار التأكيد.")
    if not isinstance(confirmed, bool):
        raise ValueError("قيمة التأكيد غير صحيحة.")

    normalized_reply = latest_user_message.strip().lower().rstrip("؟?!.,، ")
    if not confirmed:
        return {
            "ok": True,
            "clear_pending": True,
            "message": "تم إلغاء الإجراء المعلّق دون إجراء أي تغيير.",
        }
    if normalized_reply not in CONFIRMATION_WORDS:
        raise ValueError("لا أنفذ التغيير إلا بعد رد تأكيد واضح مثل «نعم» أو «أؤكد».")

    booking = _find_booking(bookings, pending_action.get("booking_id"))
    action_type = pending_action.get("type")
    if action_type == "cancel":
        if booking["status"] != "confirmed":
            raise ValueError("لم يعد هذا الحجز مؤكدًا.")
        booking["status"] = "cancelled"
        result = "تم تسجيل إلغاء تجريبي للحجز."
    elif action_type == "reschedule":
        if booking["status"] != "confirmed":
            raise ValueError("لم يعد هذا الحجز مؤكدًا.")
        booking["date"] = _validate_date(pending_action.get("new_date"))
        booking["time"] = _validate_time(pending_action.get("new_time"))
        result = "تم تسجيل تغيير الموعد التجريبي."
    elif action_type == "refund":
        if booking["status"] != "cancelled":
            raise ValueError("يجب أن يكون الحجز ملغيًا قبل الاسترداد التجريبي.")
        if booking["refund_status"] == "simulated_refunded":
            raise ValueError("تم تسجيل الاسترداد التجريبي لهذا الحجز مسبقًا.")
        appointment = datetime.fromisoformat(f"{booking['date']}T{booking['time']}")
        hours_until_appointment = (appointment - datetime.now()).total_seconds() / 3600
        if hours_until_appointment < 24:
            raise ValueError("انتهت أهلية الاسترداد حسب السياسة التجريبية.")
        booking["refund_status"] = "simulated_refunded"
        result = "تم تسجيل استرداد تجريبي؛ لم تتم أي حركة مالية حقيقية."
    else:
        raise ValueError("نوع الإجراء المعلّق غير معروف.")

    return {
        "ok": True,
        "clear_pending": True,
        "message": result,
        "booking": booking,
    }


def get_no_show_policy() -> dict[str, Any]:
    return {"ok": True, "policy": NO_SHOW_POLICY}


def execute_tool(
    name: str,
    arguments: dict[str, Any],
    state: Any,
    latest_user_message: str,
) -> dict[str, Any]:
    bookings = state["bookings"]
    try:
        if name == "create_booking":
            return create_booking(
                bookings,
                arguments.get("appointment_date"),
                arguments.get("appointment_time"),
                arguments.get("service"),
            )
        if name == "prepare_reschedule":
            result = prepare_reschedule(
                bookings,
                arguments.get("booking_id"),
                arguments.get("new_date"),
                arguments.get("new_time"),
            )
            state["pending_action"] = result.pop("pending_action")
            return result
        if name == "prepare_cancellation":
            result = prepare_cancellation(bookings, arguments.get("booking_id"))
            state["pending_action"] = result.pop("pending_action")
            return result
        if name == "prepare_refund":
            result = prepare_refund(bookings, arguments.get("booking_id"))
            state["pending_action"] = result.pop("pending_action")
            return result
        if name == "confirm_pending_action":
            result = confirm_pending_action(
                bookings,
                state.get("pending_action"),
                arguments.get("confirmed"),
                latest_user_message,
            )
            if result.pop("clear_pending", False):
                state["pending_action"] = None
            return result
        if name == "get_no_show_policy":
            return get_no_show_policy()
        return {"ok": False, "error": "الأداة المطلوبة غير متاحة."}
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any
import unicodedata
from uuid import uuid4

from pydantic import ValidationError

from policies import NO_SHOW_POLICY, REFUND_NOTICE
from schemas import (
    AppointmentRequest,
    RescheduleRequest,
    validation_message,
)

CONFIRMATION_WORDS = {
    "نعم",
    "نعم أؤكد",
    "نعم اؤكد",
    "أؤكد",
    "اؤكد",
    "موافق",
    "موافقة",
    "تمام",
    "نعم تمام",
    "yes",
    "yes confirm",
    "ok",
    "confirm",
    "aywa",
    "aiwa",
    "na3am",
    "ايوا",
    "ايوه",
    "اجل",
    "اكيد",
    "اوافق",
    "yes please",
    "yes i confirm",
    "i confirm",
    "sure",
    "yup",
    "y",
    "na3m",
    "naam",
    "akeed",
    "akid",
    "tamam",
}

REJECTION_WORDS = {
    "لا", "لا اؤكد", "الغاء", "الغ", "no", "cancel", "la2",
    "لا شكرا", "لا اريد", "no thanks", "no thank you", "nope", "n", "la", "laa",
}


def normalize_confirmation(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    text = text.translate(str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ى": "ي"}))
    text = "".join(
        char for char in text if char != "\u0640" and unicodedata.category(char) != "Mn"
    )
    for punctuation in "؟?!.,،":
        text = text.replace(punctuation, " ")
    return " ".join(text.split())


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
    confirmed_at = datetime.now().isoformat(timespec="seconds")
    booking_id = "MF-2048"
    return {
        booking_id: {
            "booking_id": booking_id,
            "service": "فحص أسنان",
            "doctor": None,
            "date": demo_date.isoformat(),
            "time": "10:30",
            "status": "confirmed",
            "confirmed_at": confirmed_at,
            "payment_status": "paid_demo",
            "refund_status": "not_requested",
        }
    }


def _find_booking(bookings: dict[str, dict[str, Any]], booking_id: Any) -> dict[str, Any]:
    if not isinstance(booking_id, str) or not booking_id.strip():
        raise ValueError("أرسل رقم الحجز.")
    booking = bookings.get(booking_id.strip().upper())
    if booking is None:
        raise ValueError("لم أجد هذا الحجز في سجلات العرض الافتراضية.")
    return booking


def create_booking(
    bookings: dict[str, dict[str, Any]],
    appointment_date: Any,
    appointment_time: Any,
    service: Any,
    doctor: Any = None,
) -> dict[str, Any]:
    try:
        request = AppointmentRequest.model_validate(
            {
                "service": service,
                "appointment_date": appointment_date,
                "appointment_time": appointment_time,
                "doctor": doctor,
            }
        )
    except ValidationError as exc:
        raise ValueError(validation_message(exc, service)) from exc
    normalized_date = request.appointment_date.isoformat()
    normalized_time = request.appointment_time.strftime("%H:%M")
    booking_id = f"MF-{uuid4().hex[:6].upper()}"
    booking = {
        "booking_id": booking_id,
        "service": request.service.value,
        "doctor": request.doctor,
        "date": normalized_date,
        "time": normalized_time,
        "status": "confirmed",
        "confirmed_at": datetime.now().isoformat(timespec="seconds"),
        "payment_status": "paid_demo",
        "refund_status": "not_requested",
    }
    bookings[booking_id] = booking
    return {"ok": True, "message": "تم إنشاء حجز افتراضي.", "booking": booking}


def prepare_reschedule(
    bookings: dict[str, dict[str, Any]],
    booking_id: Any,
    new_date: Any,
    new_time: Any,
) -> dict[str, Any]:
    try:
        request = RescheduleRequest.model_validate(
            {
                "booking_id": booking_id,
                "new_date": new_date,
                "new_time": new_time,
            }
        )
    except ValidationError as exc:
        raise ValueError(validation_message(exc)) from exc
    booking = _find_booking(bookings, request.booking_id)
    if booking["status"] != "confirmed":
        raise ValueError("يمكن تعديل الحجوزات المؤكدة فقط.")
    normalized_date = request.new_date.isoformat()
    normalized_time = request.new_time.strftime("%H:%M")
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
    reported_no_show: bool = False,
) -> dict[str, Any]:
    booking = _find_booking(bookings, booking_id)
    if reported_no_show and booking["status"] != "confirmed":
        raise ValueError("يجب أن يكون الموعد مؤكدًا قبل تسجيل عدم الحضور.")
    if not reported_no_show and booking["status"] not in {"cancelled", "no_show"}:
        raise ValueError("ألغِ الحجز أولًا قبل طلب الاسترداد الافتراضي.")
    if booking["payment_status"] != "paid_demo":
        raise ValueError("لا يوجد دفع افتراضي مسجل لهذا الحجز.")
    if booking["refund_status"] == "simulated_refunded":
        raise ValueError("تم تسجيل الاسترداد الافتراضي لهذا الحجز مسبقًا.")

    refund_booking = (
        {**booking, "status": "no_show"} if reported_no_show else booking
    )
    fee_percent = _refund_fee_percent(refund_booking)
    fee_description = (
        "دون رسوم (0%)" if fee_percent == 0 else f"برسوم محاكاة {fee_percent}%"
    )

    return {
        "ok": True,
        "pending_action": {
            "type": "refund",
            "booking_id": booking["booking_id"],
            "fee_percent": fee_percent,
            "reported_no_show": reported_no_show,
        },
        "message": (
            f"الحجز مؤهل لمحاكاة الاسترداد {fee_description}. {REFUND_NOTICE} "
            "اطلب تأكيد المستخدم قبل تسجيل المحاكاة."
        ),
    }


def _refund_fee_percent(booking: dict[str, Any], now: datetime | None = None) -> int:
    if booking["status"] == "no_show" and not booking.get("confirmed_at"):
        raise ValueError("لا تتوفر بيانات تؤكد أن موعد عدم الحضور كان مؤكدًا.")

    try:
        appointment = datetime.fromisoformat(
            f"{booking['date']}T{booking['time']}"
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("تعذر التحقق من تاريخ ووقت الموعد للاسترداد.") from exc

    now = now or datetime.now()
    refund_deadline = appointment + timedelta(days=14)
    if now < appointment:
        raise ValueError("يمكن تقديم طلب الاسترداد بعد موعد الحجز وحتى 14 يومًا منه.")
    if now > refund_deadline:
        raise ValueError("انتهت مهلة طلب الاسترداد، وهي 14 يومًا بعد موعد الحجز.")

    if booking["status"] == "no_show":
        return 20

    try:
        cancelled_at = datetime.fromisoformat(booking["cancelled_at"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("لا تتوفر بيانات وقت الإلغاء للتحقق من رسوم الاسترداد.") from exc

    notice_before_appointment = appointment - cancelled_at
    if notice_before_appointment >= timedelta(hours=24):
        return 0
    return 20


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

    normalized_reply = normalize_confirmation(latest_user_message)
    if not confirmed:
        return {
            "ok": True,
            "clear_pending": True,
            "message": "تم إلغاء الإجراء المعلّق دون إجراء أي تغيير.",
        }
    if normalized_reply not in {normalize_confirmation(word) for word in CONFIRMATION_WORDS}:
        raise ValueError("لا أنفذ التغيير إلا بعد رد تأكيد واضح مثل «نعم» أو «أؤكد».")

    action_type = pending_action.get("type")
    if action_type == "create":
        result = create_booking(
            bookings,
            pending_action.get("new_date"),
            pending_action.get("new_time"),
            pending_action.get("service"),
            pending_action.get("doctor"),
        )
        return {
            "ok": True,
            "clear_pending": True,
            "message": result["message"],
            "booking": result["booking"],
        }

    booking = _find_booking(bookings, pending_action.get("booking_id"))
    if action_type == "cancel":
        if booking["status"] != "confirmed":
            raise ValueError("لم يعد هذا الحجز مؤكدًا.")
        booking["status"] = "cancelled"
        booking["cancelled_at"] = datetime.now().isoformat(timespec="seconds")
        result = "تم تسجيل إلغاء افتراضي للحجز."
    elif action_type == "reschedule":
        if booking["status"] != "confirmed":
            raise ValueError("لم يعد هذا الحجز مؤكدًا.")
        booking["date"] = _validate_date(pending_action.get("new_date"))
        booking["time"] = _validate_time(pending_action.get("new_time"))
        result = "تم تسجيل تغيير الموعد الافتراضي."
    elif action_type == "refund":
        if booking["refund_status"] == "simulated_refunded":
            raise ValueError("تم تسجيل الاسترداد الافتراضي لهذا الحجز مسبقًا.")
        reported_no_show = bool(pending_action.get("reported_no_show"))
        if reported_no_show and booking["status"] != "confirmed":
            raise ValueError("يجب أن يكون الموعد مؤكدًا قبل تسجيل عدم الحضور.")
        if not reported_no_show and booking["status"] not in {"cancelled", "no_show"}:
            raise ValueError("يجب إلغاء الحجز أو تسجيل عدم الحضور قبل الاسترداد.")
        if booking["payment_status"] != "paid_demo":
            raise ValueError("لا يوجد دفع افتراضي مسجل لهذا الحجز.")
        refund_booking = (
            {**booking, "status": "no_show"} if reported_no_show else booking
        )
        fee_percent = _refund_fee_percent(refund_booking)
        if reported_no_show:
            booking["status"] = "no_show"
        booking["refund_status"] = "simulated_refunded"
        booking["refund_fee_percent"] = fee_percent
        fee_description = (
            "دون رسوم محاكاة (0%)"
            if fee_percent == 0
            else f"مع رسوم محاكاة {fee_percent}%"
        )
        result = (
            f"تم تسجيل استرداد افتراضي {fee_description}؛ "
            "لم تتم أي حركة مالية حقيقية."
        )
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

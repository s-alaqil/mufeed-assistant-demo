from __future__ import annotations

from datetime import date, time
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator


class DentalService(str, Enum):
    CHECKUP = "فحص أسنان"
    CLEANING = "تنظيف أسنان"
    CONSULTATION = "استشارة"


class ServiceSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    service: DentalService = Field(description="إحدى خدمات العيادة الافتراضية")


class AssistantIntent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    intent: Literal[
        "create_booking",
        "reschedule",
        "cancel",
        "refund",
        "no_show_policy",
        "policy_query",
        "complaint",
        "general",
    ]
    policy_topic: Literal[
        "general",
        "services",
        "booking",
        "cancellation",
        "reschedule",
        "refund",
        "no_show",
        "doctors",
        "complaints",
        "unknown",
    ] | None = None
    complaint_type: Literal[
        "appointment",
        "waiting_time",
        "staff",
        "billing",
        "service",
        "other",
    ] | None = None
    reported_no_show: bool = False
    service: str | None = None
    appointment_date: date | None = None
    appointment_time: time | None = None
    booking_id: str | None = None
    reply: str = Field(default="", max_length=2000)


class AppointmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    service: DentalService = Field(description="الخدمة المطلوبة")
    appointment_date: date = Field(description="تاريخ الموعد، بصيغة YYYY-MM-DD")
    appointment_time: time = Field(description="وقت الموعد بصيغة HH:MM")

    @field_validator("appointment_date")
    @classmethod
    def date_must_not_be_in_the_past(cls, value: date) -> date:
        if value < date.today():
            raise ValueError("يجب أن يكون تاريخ الموعد اليوم أو في المستقبل.")
        return value

    @field_validator("appointment_time")
    @classmethod
    def time_must_use_hours_and_minutes(cls, value: time) -> time:
        if value.second or value.microsecond:
            raise ValueError("استخدم الوقت بصيغة HH:MM.")
        return value


class RescheduleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    booking_id: str = Field(pattern=r"^MF-[A-Z0-9]{3,8}$")
    new_date: date = Field(description="التاريخ الجديد، بصيغة YYYY-MM-DD")
    new_time: time = Field(description="الوقت الجديد بصيغة HH:MM")

    @field_validator("new_date")
    @classmethod
    def date_must_not_be_in_the_past(cls, value: date) -> date:
        if value < date.today():
            raise ValueError("يجب أن يكون الموعد الجديد اليوم أو في المستقبل.")
        return value

    @field_validator("new_time")
    @classmethod
    def time_must_use_hours_and_minutes(cls, value: time) -> time:
        if value.second or value.microsecond:
            raise ValueError("استخدم الوقت بصيغة HH:MM.")
        return value


def validation_message(error: ValidationError, original_value: Any = None) -> str:
    fields = {str(item["loc"][0]) for item in error.errors() if item.get("loc")}
    if "service" in fields:
        if original_value:
            return (
                f"الخدمة «{original_value}» غير متاحة. "
                "الخدمات المتاحة: فحص أسنان، تنظيف أسنان، استشارة."
            )
        return "الخدمة غير متاحة. اختر فحص أسنان أو تنظيف أسنان أو استشارة."
    if fields.intersection({"appointment_date", "new_date"}):
        return "التاريخ غير صالح أو تاريخ سابق. أرسل تاريخًا بصيغة YYYY-MM-DD ليس في الماضي."
    if fields.intersection({"appointment_time", "new_time"}):
        return "صيغة الوقت غير صالحة. استخدم نظام 24 ساعة، مثل 10:30."
    if "booking_id" in fields:
        return "رقم الحجز غير صحيح. استخدم رقمًا مثل MF-2048."
    return "بعض تفاصيل الطلب غير صالحة. تحقق من الخدمة والتاريخ والوقت."

import unittest
from datetime import date, datetime, timedelta

from actions import (
    confirm_pending_action,
    create_booking,
    prepare_cancellation,
    prepare_refund,
    prepare_reschedule,
    seed_bookings,
)
from assistant import get_assistant_reply
from policies import (
    COMPLAINT_RESPONSES_AR,
    DOCTORS_AR,
    NO_SHOW_POLICY,
    POLICIES_AR,
)


class BookingActionTests(unittest.TestCase):
    def setUp(self):
        self.bookings = seed_bookings()

    def test_create_booking_rejects_past_date(self):
        with self.assertRaisesRegex(ValueError, "تاريخ سابق"):
            create_booking(
                self.bookings,
                (date.today() - timedelta(days=1)).isoformat(),
                "10:00",
                "فحص أسنان",
            )

    def test_create_booking_rejects_unsupported_service(self):
        with self.assertRaisesRegex(ValueError, "غير متاحة"):
            create_booking(
                self.bookings,
                (date.today() + timedelta(days=1)).isoformat(),
                "10:00",
                "ليزر",
            )

    def test_cancel_requires_explicit_user_confirmation(self):
        booking_id = "MF-2048"
        prepared = prepare_cancellation(self.bookings, booking_id)
        pending = prepared["pending_action"]

        with self.assertRaisesRegex(ValueError, "تأكيد واضح"):
            confirm_pending_action(
                self.bookings,
                pending,
                True,
                "ألغِ الحجز الآن",
            )
        self.assertEqual(self.bookings[booking_id]["status"], "confirmed")

        result = confirm_pending_action(self.bookings, pending, True, "نعم")
        self.assertEqual(result["booking"]["status"], "cancelled")
        self.assertIn("cancelled_at", result["booking"])

    def test_reschedule_is_only_applied_after_confirmation(self):
        booking_id = "MF-2048"
        original_date = self.bookings[booking_id]["date"]
        new_date = (date.today() + timedelta(days=10)).isoformat()
        prepared = prepare_reschedule(
            self.bookings,
            booking_id,
            new_date,
            "11:30",
        )
        self.assertEqual(self.bookings[booking_id]["date"], original_date)

        result = confirm_pending_action(
            self.bookings,
            prepared["pending_action"],
            True,
            "أؤكد",
        )
        self.assertEqual(result["booking"]["date"], new_date)
        self.assertEqual(result["booking"]["time"], "11:30")

    def test_refund_requires_cancelled_booking(self):
        with self.assertRaisesRegex(ValueError, "ألغِ الحجز أولًا"):
            prepare_refund(self.bookings, "MF-2048")

    def test_refund_is_simulated_after_cancellation_and_confirmation(self):
        booking_id = "MF-2048"
        self.bookings[booking_id]["date"] = (
            date.today() - timedelta(days=3)
        ).isoformat()
        cancellation = prepare_cancellation(self.bookings, booking_id)
        confirm_pending_action(
            self.bookings,
            cancellation["pending_action"],
            True,
            "نعم",
        )
        refund = prepare_refund(self.bookings, booking_id)
        self.assertEqual(refund["pending_action"]["fee_percent"], 20)
        result = confirm_pending_action(
            self.bookings,
            refund["pending_action"],
            True,
            "نعم",
        )

        self.assertEqual(result["booking"]["refund_status"], "simulated_refunded")
        self.assertEqual(result["booking"]["refund_fee_percent"], 20)
        self.assertIn("20%", result["message"])
        self.assertIn("لم تتم أي حركة مالية حقيقية", result["message"])

    def test_early_cancellation_refund_has_no_fee_within_14_days(self):
        appointment = datetime.now().replace(
            microsecond=0,
            second=0,
        ) - timedelta(days=3)
        booking = {
            "booking_id": "MF-3500",
            "date": appointment.date().isoformat(),
            "time": appointment.strftime("%H:%M"),
            "status": "cancelled",
            "confirmed_at": (appointment - timedelta(days=10)).isoformat(),
            "cancelled_at": (appointment - timedelta(hours=24)).isoformat(),
            "payment_status": "paid_demo",
            "refund_status": "not_requested",
        }
        bookings = {booking["booking_id"]: booking}

        result = prepare_refund(bookings, booking["booking_id"])

        self.assertEqual(result["pending_action"]["fee_percent"], 0)
        self.assertIn("دون رسوم", result["message"])

    def test_cancellation_less_than_24_hours_before_appointment_has_20_percent_fee(self):
        appointment = datetime.now().replace(microsecond=0) - timedelta(days=3)
        booking = {
            "booking_id": "MF-3501",
            "date": appointment.date().isoformat(),
            "time": appointment.strftime("%H:%M"),
            "status": "cancelled",
            "confirmed_at": (appointment - timedelta(days=10)).isoformat(),
            "cancelled_at": (
                appointment - timedelta(hours=23)
            ).isoformat(),
            "payment_status": "paid_demo",
            "refund_status": "not_requested",
        }
        bookings = {booking["booking_id"]: booking}

        result = prepare_refund(bookings, booking["booking_id"])

        self.assertEqual(result["pending_action"]["fee_percent"], 20)

    def test_confirmed_no_show_refund_has_20_percent_fee(self):
        appointment = datetime.now().replace(microsecond=0) - timedelta(days=3)
        booking = {
            "booking_id": "MF-3502",
            "date": appointment.date().isoformat(),
            "time": appointment.strftime("%H:%M"),
            "status": "no_show",
            "confirmed_at": (appointment - timedelta(days=10)).isoformat(),
            "payment_status": "paid_demo",
            "refund_status": "not_requested",
        }
        bookings = {booking["booking_id"]: booking}

        result = prepare_refund(bookings, booking["booking_id"])

        self.assertEqual(result["pending_action"]["fee_percent"], 20)

    def test_user_reported_no_show_refund_requires_and_records_confirmation(self):
        booking_id = "MF-2048"
        self.bookings[booking_id]["date"] = (
            date.today() - timedelta(days=3)
        ).isoformat()
        state = {
            "bookings": self.bookings,
            "pending_action": None,
            "flow": None,
        }

        reply = get_assistant_reply(
            "أريد استرداد MF-2048 لأنني لم أحضر",
            state,
        )

        self.assertIn("20%", reply)
        self.assertEqual(state["pending_action"]["type"], "refund")
        self.assertTrue(state["pending_action"]["reported_no_show"])
        self.assertEqual(self.bookings[booking_id]["status"], "confirmed")

        confirmation = get_assistant_reply("نعم", state)

        self.assertIn("20%", confirmation)
        self.assertEqual(self.bookings[booking_id]["status"], "no_show")
        self.assertEqual(self.bookings[booking_id]["refund_fee_percent"], 20)

    def test_unconfirmed_no_show_cannot_request_refund(self):
        appointment = datetime.now().replace(microsecond=0) - timedelta(days=3)
        booking = {
            "booking_id": "MF-3504",
            "date": appointment.date().isoformat(),
            "time": appointment.strftime("%H:%M"),
            "status": "no_show",
            "payment_status": "paid_demo",
            "refund_status": "not_requested",
        }
        bookings = {booking["booking_id"]: booking}

        with self.assertRaisesRegex(ValueError, "تؤكد أن موعد عدم الحضور كان مؤكدًا"):
            prepare_refund(bookings, booking["booking_id"])

    def test_refund_request_after_14_days_is_rejected(self):
        appointment = datetime.now().replace(microsecond=0) - timedelta(days=15)
        booking = {
            "booking_id": "MF-3503",
            "date": appointment.date().isoformat(),
            "time": appointment.strftime("%H:%M"),
            "status": "no_show",
            "confirmed_at": (appointment - timedelta(days=10)).isoformat(),
            "payment_status": "paid_demo",
            "refund_status": "not_requested",
        }
        bookings = {booking["booking_id"]: booking}

        with self.assertRaisesRegex(ValueError, "انتهت مهلة"):
            prepare_refund(bookings, booking["booking_id"])

    def test_rule_based_assistant_cancellation_waits_for_confirmation(self):
        state = {"bookings": self.bookings, "pending_action": None}
        first_reply = get_assistant_reply(
            "أريد إلغاء الحجز MF-2048",
            state,
        )
        self.assertIn("تؤكد", first_reply)
        self.assertEqual(self.bookings["MF-2048"]["status"], "confirmed")
        self.assertEqual(state["pending_action"]["type"], "cancel")

        second_reply = get_assistant_reply(
            "نعم",
            state,
        )
        self.assertIn("إلغاء", second_reply)
        self.assertEqual(self.bookings["MF-2048"]["status"], "cancelled")
        self.assertIsNone(state["pending_action"])

    def test_rule_based_assistant_collects_and_confirms_new_booking(self):
        state = {"bookings": self.bookings, "pending_action": None, "flow": None}
        first_reply = get_assistant_reply("أريد حجز موعد", state)
        self.assertIn("الخدمة", first_reply)
        self.assertNotIn("غير متاحة", first_reply)

        second_reply = get_assistant_reply("تنظيف الأسنان", state)
        self.assertIn("التاريخ", second_reply)

        third_reply = get_assistant_reply("غدًا الساعة 10:30", state)
        self.assertIn("هل تؤكد", third_reply)
        self.assertEqual(state["pending_action"]["type"], "create")
        self.assertEqual(len(self.bookings), 1)

        final_reply = get_assistant_reply("نعم", state)
        self.assertIn("تم إنشاء حجز افتراضي", final_reply)
        self.assertEqual(len(self.bookings), 2)

    def test_rule_based_assistant_rejects_unsupported_service_and_keeps_flow(self):
        state = {"bookings": self.bookings, "pending_action": None, "flow": None}
        get_assistant_reply("أريد حجز موعد", state)

        reply = get_assistant_reply("ليزر", state)

        self.assertIn("غير متاحة", reply)
        self.assertEqual(state["flow"]["type"], "create")
        self.assertIsNone(state["pending_action"])

    def test_colloquial_booking_request_does_not_get_read_as_a_service(self):
        state = {"bookings": self.bookings, "pending_action": None, "flow": None}

        reply = get_assistant_reply("أبغى أحجز", state)

        self.assertIn("الخدمة", reply)
        self.assertNotIn("غير متاحة", reply)
        self.assertEqual(state["flow"]["type"], "create")

    def test_complaint_during_booking_flow_is_not_read_as_a_service(self):
        state = {"bookings": self.bookings, "pending_action": None, "flow": None}
        get_assistant_reply("أبغى أحجز", state)

        reply = get_assistant_reply("أمس جيت وصارت مشكلة", state)

        self.assertIn("لا يسجل الشكاوى", reply)
        self.assertIsNone(state["flow"])

    def test_rule_based_assistant_lists_fictional_doctors(self):
        state = {"bookings": self.bookings, "pending_action": None, "flow": None}

        reply = get_assistant_reply("من هم الأطباء؟", state)

        self.assertIn("د. لينا الافتراضية", reply)
        self.assertIn("خيالية", reply)

    def test_rule_based_assistant_lists_complaint_types_without_treating_it_as_a_complaint(self):
        state = {"bookings": self.bookings, "pending_action": None, "flow": None}

        reply = get_assistant_reply("ما أنواع الشكاوى؟", state)

        self.assertIn("الانتظار", reply)
        self.assertIn("لا يسجل الشكوى", reply)

    def test_rule_based_assistant_answers_no_show_policy(self):
        state = {"bookings": self.bookings, "pending_action": None, "flow": None}
        reply = get_assistant_reply("ما سياسة عدم الحضور؟", state)
        self.assertIn("سياسة افتراضية", reply)

    def test_arabic_policy_catalog_covers_demo_topics_and_unknown_answers(self):
        self.assertEqual(NO_SHOW_POLICY, POLICIES_AR["no_show"])
        self.assertEqual(len(DOCTORS_AR), 3)
        self.assertTrue(all("افتراضي" in doctor["name"] for doctor in DOCTORS_AR))
        self.assertIn("شخصيات خيالية", POLICIES_AR["doctors"])
        self.assertEqual(
            set(COMPLAINT_RESPONSES_AR),
            {"appointment", "waiting_time", "staff", "billing", "service", "other"},
        )
        self.assertIn("لن أخمن", POLICIES_AR["unknown"])
        self.assertIn("14 يومًا", POLICIES_AR["refund"])
        self.assertIn("20%", POLICIES_AR["refund"])


if __name__ == "__main__":
    unittest.main()

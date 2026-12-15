import unittest
from datetime import date, timedelta

from actions import (
    confirm_pending_action,
    create_booking,
    prepare_cancellation,
    prepare_refund,
    prepare_reschedule,
    seed_bookings,
)
from assistant import get_assistant_reply
from policies import NO_SHOW_POLICY, POLICIES_AR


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
        cancellation = prepare_cancellation(self.bookings, booking_id)
        confirm_pending_action(
            self.bookings,
            cancellation["pending_action"],
            True,
            "نعم",
        )
        refund = prepare_refund(self.bookings, booking_id)
        result = confirm_pending_action(
            self.bookings,
            refund["pending_action"],
            True,
            "نعم",
        )

        self.assertEqual(result["booking"]["refund_status"], "simulated_refunded")
        self.assertIn("لم تتم أي حركة مالية حقيقية", result["message"])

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
        self.assertIn("تم إنشاء حجز تجريبي", final_reply)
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

        self.assertIn("مساعد تجريبي", reply)
        self.assertIsNone(state["flow"])

    def test_rule_based_assistant_answers_no_show_policy(self):
        state = {"bookings": self.bookings, "pending_action": None, "flow": None}
        reply = get_assistant_reply("ما سياسة عدم الحضور؟", state)
        self.assertIn("سياسة تجريبية", reply)

    def test_arabic_policy_catalog_covers_demo_topics_and_unknown_answers(self):
        self.assertEqual(NO_SHOW_POLICY, POLICIES_AR["no_show"])
        self.assertIn("لا تخمّن", POLICIES_AR["doctors"])
        self.assertIn("لن أخمن", POLICIES_AR["unknown"])
        self.assertIn("قبل الموعد بـ 24 ساعة على الأقل", POLICIES_AR["refund"])
        self.assertIn("لا توجد حركة مالية حقيقية", POLICIES_AR["refund"])


if __name__ == "__main__":
    unittest.main()

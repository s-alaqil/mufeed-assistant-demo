import unittest
from datetime import date, timedelta
from types import SimpleNamespace

from actions import (
    confirm_pending_action,
    create_booking,
    prepare_cancellation,
    prepare_refund,
    prepare_reschedule,
    seed_bookings,
)
from assistant import get_assistant_reply


class FakeAssistantMessage:
    def __init__(self, content=None, tool_call=None):
        self.content = content
        self.tool_calls = [tool_call] if tool_call else None
        self._tool_call = tool_call

    def model_dump(self, exclude_none=True):
        if self._tool_call:
            return {
                "role": "assistant",
                "tool_calls": [
                    {
                        "id": self._tool_call.id,
                        "type": "function",
                        "function": {
                            "name": self._tool_call.function.name,
                            "arguments": self._tool_call.function.arguments,
                        },
                    }
                ],
            }
        return {"role": "assistant", "content": self.content}


class FakeClient:
    def __init__(self, messages):
        self.messages = iter(messages)
        self.chat = SimpleNamespace(
            completions=SimpleNamespace(create=self.create_completion)
        )

    def create_completion(self, **kwargs):
        return SimpleNamespace(
            choices=[SimpleNamespace(message=next(self.messages))]
        )


def tool_call(name, arguments, call_id):
    return SimpleNamespace(
        id=call_id,
        function=SimpleNamespace(name=name, arguments=arguments),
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

    def test_assistant_cancellation_flow_waits_for_confirmation(self):
        state = {"bookings": self.bookings, "pending_action": None}
        first_client = FakeClient(
            [
                FakeAssistantMessage(
                    tool_call=tool_call(
                        "prepare_cancellation",
                        '{"booking_id":"MF-2048"}',
                        "call-1",
                    )
                ),
                FakeAssistantMessage(content="هل تؤكد إلغاء الحجز MF-2048؟"),
            ]
        )
        first_reply = get_assistant_reply(
            first_client,
            "test-model",
            [{"role": "user", "content": "أريد إلغاء الحجز MF-2048"}],
            state,
            "أريد إلغاء الحجز MF-2048",
        )
        self.assertIn("تؤكد", first_reply)
        self.assertEqual(self.bookings["MF-2048"]["status"], "confirmed")
        self.assertEqual(state["pending_action"]["type"], "cancel")

        second_client = FakeClient(
            [
                FakeAssistantMessage(
                    tool_call=tool_call(
                        "confirm_pending_action",
                        '{"confirmed":true}',
                        "call-2",
                    )
                ),
                FakeAssistantMessage(content="تم تسجيل إلغاء تجريبي للحجز."),
            ]
        )
        second_reply = get_assistant_reply(
            second_client,
            "test-model",
            [
                {"role": "user", "content": "أريد إلغاء الحجز MF-2048"},
                {"role": "assistant", "content": first_reply},
                {"role": "user", "content": "نعم"},
            ],
            state,
            "نعم",
        )
        self.assertIn("إلغاء", second_reply)
        self.assertEqual(self.bookings["MF-2048"]["status"], "cancelled")
        self.assertIsNone(state["pending_action"])


if __name__ == "__main__":
    unittest.main()

import unittest
from datetime import date, timedelta
from unittest.mock import patch

from actions import seed_bookings
from assistant import get_assistant_reply
from policies import POLICIES_AR
from schemas import AssistantIntent


def model_intent(**changes):
    values = {
        "intent": "policy_query",
        "policy_topic": "unknown",
        "complaint_type": None,
        "reported_no_show": False,
        "service": None,
        "appointment_date": None,
        "appointment_time": None,
        "booking_id": None,
        "doctor": None,
    }
    values.update(changes)
    return AssistantIntent(**values)


class MultilingualTests(unittest.TestCase):
    def setUp(self):
        self.state = {"bookings": seed_bookings(), "pending_action": None, "flow": None}

    def test_service_synonyms_and_arabic_digits_in_doctor_flow(self):
        get_assistant_reply("أريد تحديد الطبيب", self.state)
        get_assistant_reply("Lina", self.state)
        self.assertIn("تاريخ ووقت", get_assistant_reply("cleaning", self.state))
        future = (date.today() + timedelta(days=2)).isoformat()
        arabic_date = future.translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩"))
        reply = get_assistant_reply(f"{arabic_date} ١٠:٣٠", self.state)
        self.assertIn("هل تؤكد", reply)
        self.assertIn("تنظيف أسنان", reply)
        self.assertIn(future, reply)

    def test_confirmation_synonyms_and_ambiguous_messages(self):
        for answer in ("أَكِيد!", "yes please", "akeed", "tamam"):
            with self.subTest(answer=answer):
                state = {"bookings": seed_bookings(), "flow": None, "pending_action": {
                    "type": "create", "service": "استشارة",
                    "new_date": (date.today() + timedelta(days=1)).isoformat(),
                    "new_time": "10:30", "doctor": None,
                }}
                reply = get_assistant_reply(answer, state)
                self.assertIn("تم إنشاء", reply)
                self.assertEqual(len(state["bookings"]), 2)

        pending = {"type": "cancel", "booking_id": "MF-2048"}
        self.state["pending_action"] = pending
        self.assertIn("بانتظار التأكيد", get_assistant_reply("لا، لا أؤكد", self.state))
        self.assertEqual(self.state["bookings"]["MF-2048"]["status"], "confirmed")
        self.assertEqual(self.state["pending_action"], pending)
        self.assertIn("دون إجراء", get_assistant_reply("no thanks", self.state))
        self.assertEqual(self.state["bookings"]["MF-2048"]["status"], "confirmed")

    def test_multilingual_complaint_types_do_not_leave_session(self):
        for start, category in (
            ("help", "waiting time"),
            ("3andi shakwa", "ta5eer"),
            ("أبي أشتكي", "التأخير"),
        ):
            with self.subTest(start=start):
                state = {"bookings": seed_bookings(), "pending_action": None, "flow": None}
                with patch("assistant.classify_message") as classify:
                    self.assertIn("اختر نوع", get_assistant_reply(start, state, "test-key"))
                    self.assertIn("تفاصيل", get_assistant_reply(category, state, "test-key"))
                    self.assertIn("لن يحدث تواصل فعلي", get_assistant_reply("انتظرت", state, "test-key"))
                    classify.assert_not_called()

    @patch("assistant.classify_message")
    def test_model_complaint_enters_guided_flow(self, classify):
        classify.return_value = model_intent(intent="complaint", complaint_type="staff")
        reply = get_assistant_reply("I would like to raise a concern about the staff", self.state, "test-key")
        self.assertIn("اختر نوع الشكوى", reply)
        self.assertEqual(self.state["flow"]["type"], "complaint")
        self.assertIn("تفاصيل", get_assistant_reply("staff", self.state, "test-key"))
        self.assertEqual(classify.call_count, 1)

    @patch("assistant.classify_message")
    def test_multilingual_policy_and_action_routing(self, classify):
        classify.return_value = model_intent(policy_topic="refund")
        self.assertEqual(get_assistant_reply("shoroot esterdad?", self.state, "test-key"), POLICIES_AR["refund"])
        classify.return_value = model_intent(intent="cancel")
        reply = get_assistant_reply("please cancel MF-2048", self.state, "test-key")
        self.assertIn("هل تؤكد", reply)
        self.assertEqual(self.state["bookings"]["MF-2048"]["status"], "confirmed")


if __name__ == "__main__":
    unittest.main()

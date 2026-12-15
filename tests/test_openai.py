import io
import json
import unittest
from datetime import date, timedelta
from unittest.mock import patch
from urllib.error import HTTPError

from actions import seed_bookings
from assistant import get_assistant_reply
from openai_client import OpenAIError, classify_message
from policies import POLICIES_AR
from schemas import AssistantIntent


def intent(**changes):
    values = {
        "intent": "policy_query",
        "policy_topic": "unknown",
        "complaint_type": None,
        "reported_no_show": False,
        "service": None,
        "appointment_date": None,
        "appointment_time": None,
        "booking_id": None,
    }
    values.update(changes)
    return AssistantIntent(**values)


class OpenAIClientTests(unittest.TestCase):
    @patch("openai_client.urlopen")
    def test_request_uses_structured_output_and_only_current_message(self, urlopen):
        response = {"choices": [{"message": {"content": intent().model_dump_json()}}]}
        urlopen.return_value.__enter__.return_value.read.return_value = json.dumps(response).encode()
        result = classify_message("test-key", "What is the price?", None)
        request = urlopen.call_args.args[0]
        payload = json.loads(request.data)
        self.assertEqual(payload["messages"][-1]["content"], "What is the price?")
        self.assertEqual(len(payload["messages"]), 2)
        self.assertEqual(payload["response_format"]["type"], "json_schema")
        self.assertEqual(result.policy_topic, "unknown")

    @patch("openai_client.urlopen")
    def test_invalid_key_error_does_not_expose_response(self, urlopen):
        urlopen.side_effect = HTTPError(
            "https://api.openai.com", 401, "unauthorized", {}, io.BytesIO(b"private")
        )
        with self.assertRaises(OpenAIError) as error:
            classify_message("test-key", "hello", None)
        self.assertIn("مفتاح", str(error.exception))
        self.assertNotIn("private", str(error.exception))

    @patch("openai_client.urlopen")
    def test_invalid_response_and_oversized_input_are_reported(self, urlopen):
        urlopen.return_value.__enter__.return_value.read.return_value = b"{}"
        with self.assertRaises(OpenAIError):
            classify_message("test-key", "hello", None)
        urlopen.reset_mock()
        with self.assertRaises(OpenAIError):
            classify_message("test-key", "x" * 2001, None)
        urlopen.assert_not_called()


class AssistantOpenAITests(unittest.TestCase):
    def setUp(self):
        self.state = {"bookings": seed_bookings(), "pending_action": None, "flow": None}

    @patch("assistant.classify_message")
    def test_booking_flow_requires_explicit_confirmation(self, classify):
        appointment_date = (date.today() + timedelta(days=2)).isoformat()
        classify.return_value = intent(
            intent="create_booking", service="تنظيف أسنان",
            appointment_date=appointment_date, appointment_time="10:30",
        )
        reply = get_assistant_reply("abgha cleaning", self.state, "test-key")
        self.assertIn("هل تؤكد", reply)
        self.assertEqual(len(self.state["bookings"]), 1)
        self.assertIn("تم إنشاء", get_assistant_reply("aywa", self.state, "test-key"))
        self.assertEqual(len(self.state["bookings"]), 2)
        self.assertEqual(classify.call_count, 1)

    @patch("assistant.classify_message")
    def test_follow_up_supplies_missing_details_without_losing_flow(self, classify):
        appointment_date = (date.today() + timedelta(days=2)).isoformat()
        classify.side_effect = [
            intent(intent="create_booking"),
            intent(
                intent="create_booking", service="فحص أسنان",
                appointment_date=appointment_date, appointment_time="09:30",
            ),
        ]
        self.assertIn("الخدمة", get_assistant_reply("book an appointment", self.state, "test-key"))
        self.assertIn("هل تؤكد", get_assistant_reply("checkup tomorrow 9:30", self.state, "test-key"))
        self.assertEqual(classify.call_args.args[2], "create")
        self.assertEqual(len(self.state["bookings"]), 1)

    @patch("assistant.classify_message")
    def test_invalid_date_is_rejected(self, classify):
        classify.return_value = intent(
            intent="create_booking", service="فحص أسنان",
            appointment_date="2000-01-01", appointment_time="10:30",
        )
        self.assertIn("تاريخ", get_assistant_reply("book a checkup", self.state, "test-key"))
        self.assertIsNone(self.state["pending_action"])

    @patch("assistant.classify_message")
    def test_unknown_policy_is_local_and_no_action_is_taken(self, classify):
        classify.return_value = intent()
        self.assertEqual(
            get_assistant_reply("How much does treatment cost?", self.state, "test-key"),
            POLICIES_AR["unknown"],
        )
        self.assertIsNone(self.state["pending_action"])

    @patch("assistant.classify_message")
    def test_unknown_service_is_rejected(self, classify):
        classify.return_value = intent(intent="create_booking", service="ليزر")
        self.assertIn("غير متاحة", get_assistant_reply("book laser", self.state, "test-key"))
        self.assertIsNone(self.state["pending_action"])

    @patch("assistant.classify_message")
    def test_api_failure_leaves_flow_unchanged(self, classify):
        self.state["flow"] = {"type": "create"}
        classify.side_effect = OpenAIError("فشل الاتصال")
        self.assertIn("لم يُنفذ أي إجراء", get_assistant_reply("hello", self.state, "test-key"))
        self.assertEqual(self.state["flow"], {"type": "create"})
        self.assertEqual(len(self.state["bookings"]), 1)

    @patch("assistant.classify_message")
    def test_booking_id_must_appear_in_message(self, classify):
        classify.return_value = intent(intent="cancel", booking_id="MF-2048")
        self.assertIn("أرسل رقم", get_assistant_reply("cancel my booking", self.state, "test-key"))
        self.assertIsNone(self.state["pending_action"])


if __name__ == "__main__":
    unittest.main()

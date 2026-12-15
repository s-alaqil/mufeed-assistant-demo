import os
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from actions import seed_bookings
from assistant import get_assistant_reply
from policies import COMPLAINT_RESPONSES_AR, COMPLAINT_TYPES_AR

APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


class ComplaintFlowTests(unittest.TestCase):
    def setUp(self):
        self.state = {"bookings": seed_bookings(), "pending_action": None, "flow": None}

    @patch("assistant.classify_message")
    def test_select_type_and_give_details_without_external_request(self, classify):
        self.assertIn("اختر نوع الشكوى", get_assistant_reply("أريد تقديم شكوى", self.state, "test-key"))
        self.assertIn("لم أتعرف", get_assistant_reply("نوع غير معروف", self.state, "test-key"))
        self.assertIn("تفاصيل شكواك", get_assistant_reply("الانتظار أو التأخير", self.state, "test-key"))
        self.assertIn("يرجى كتابة", get_assistant_reply("  ", self.state, "test-key"))
        reply = get_assistant_reply("انتظرت مدة طويلة", self.state, "test-key")
        self.assertIn("نعتذر", reply)
        self.assertIn("ممثل خدمة العملاء", reply)
        self.assertIn("لن يحدث تواصل فعلي", reply)
        self.assertIsNone(self.state["flow"])
        classify.assert_not_called()
        self.assertEqual(set(COMPLAINT_TYPES_AR), set(COMPLAINT_RESPONSES_AR))

    def test_previous_booking_is_restored_after_complaint(self):
        booking = {"type": "create", "service": "فحص أسنان", "doctor_first": True}
        self.state["flow"] = booking
        get_assistant_reply("مساعدة", self.state)
        get_assistant_reply("الخدمة", self.state)
        reply = get_assistant_reply("لم تكن الخدمة كما توقعت", self.state)
        self.assertIn("متابعة طلبك السابق", reply)
        self.assertIs(self.state["flow"], booking)

    def test_cancel_complaint_restores_previous_flow(self):
        booking = {"type": "create", "choosing_doctor": True}
        self.state["flow"] = booking
        get_assistant_reply("مساعدة", self.state)
        self.assertIn("إلغاء الشكوى", get_assistant_reply("إلغاء الشكوى", self.state))
        self.assertIs(self.state["flow"], booking)

    def test_pending_action_is_not_overwritten(self):
        pending = {"type": "create"}
        self.state["pending_action"] = pending
        self.assertIn("بانتظار التأكيد", get_assistant_reply("مساعدة", self.state))
        self.assertIs(self.state["pending_action"], pending)
        self.assertIsNone(self.state["flow"])


class ComplaintUITests(unittest.TestCase):
    def test_help_buttons_and_details(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}), patch(
            "assistant.classify_message", side_effect=AssertionError("unexpected model call")
        ):
            app = AppTest.from_file(str(APP_PATH), default_timeout=20).run()
            next(button for button in app.button if "مساعدة" in button.label).click().run()
            self.assertIn("اختر نوع الشكوى", app.chat_message[-1].markdown[0].value)
            self.assertTrue(next(button for button in app.button if "احجز موعدًا" in button.label).disabled)
            next(button for button in app.button if button.label == "الانتظار أو التأخير").click().run()
            self.assertIn("تفاصيل شكواك", app.chat_message[-1].markdown[0].value)
            app.chat_input[0].set_value("انتظرت مدة طويلة").run()
            self.assertFalse(app.exception)
            self.assertIn("ممثل خدمة العملاء", app.chat_message[-1].markdown[0].value)
            self.assertIn("لن يحدث تواصل فعلي", app.chat_message[-1].markdown[0].value)
            self.assertFalse(next(button for button in app.button if "احجز موعدًا" in button.label).disabled)

    def test_booking_controls_resume_after_complaint(self):
        app = AppTest.from_file(str(APP_PATH), default_timeout=20).run()
        next(button for button in app.button if "اختر الطبيب" in button.label).click().run()
        next(button for button in app.button if "د. لينا" in button.label).click().run()
        next(button for button in app.button if "مساعدة" in button.label).click().run()
        next(button for button in app.button if button.label == "الخدمة").click().run()
        app.chat_input[0].set_value("الخدمة لم تكن كما توقعت").run()
        self.assertIn("متابعة طلبك السابق", app.chat_message[-1].markdown[0].value)
        self.assertTrue(any(button.label == "فحص أسنان" for button in app.button))
        self.assertFalse(app.exception)


if __name__ == "__main__":
    unittest.main()

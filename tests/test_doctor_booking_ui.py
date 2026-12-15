import os
import unittest
from datetime import date, time, timedelta
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


class DoctorBookingUITests(unittest.TestCase):
    def test_doctor_service_date_and_confirmation(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}), patch(
            "assistant.classify_message", side_effect=AssertionError("unexpected model call")
        ):
            app = AppTest.from_file(str(APP_PATH), default_timeout=20).run()
            next(button for button in app.button if "اختر الطبيب" in button.label).click().run()
            doctor_button = next(button for button in app.button if "د. لينا" in button.label)
            self.assertNotIn("افتراضي", doctor_button.label)
            doctor_button.click().run()
            self.assertIn("اختر الخدمة", app.chat_message[-1].markdown[0].value)
            next(button for button in app.button if button.label == "فحص أسنان").click().run()
            next(button for button in app.button if button.label == "متابعة").click().run()
            self.assertIn("اختر تاريخ الموعد ووقته", app.error[0].value)
            app.date_input[0].set_value(date.today() + timedelta(days=2))
            app.time_input[0].set_value(time(10, 30))
            next(button for button in app.button if button.label == "متابعة").click().run()
            self.assertIn("هل تؤكد", app.chat_message[-1].markdown[0].value)
            next(button for button in app.button if button.label == "نعم، أؤكد الحجز").click().run()
            self.assertFalse(app.exception)
            self.assertIn("د. لينا", app.chat_message[-1].markdown[0].value)
            self.assertIn("تم إنشاء", app.chat_message[-1].markdown[0].value)

    def test_doctor_choice_is_optional(self):
        app = AppTest.from_file(str(APP_PATH), default_timeout=20).run()
        next(button for button in app.button if "اختر الطبيب" in button.label).click().run()
        next(button for button in app.button if button.label == "بدون تفضيل").click().run()
        self.assertIn("اختر الخدمة", app.chat_message[-1].markdown[0].value)
        self.assertFalse(app.exception)


if __name__ == "__main__":
    unittest.main()

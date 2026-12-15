import json
import unittest
from datetime import date, timedelta
from urllib.error import HTTPError
from unittest.mock import patch

from assistant import get_assistant_reply
from openrouter_client import (
    FREE_MODEL,
    REQUEST_TIMEOUT_SECONDS,
    OpenRouterError,
    classify_message,
)
from policies import COMPLAINT_RESPONSES_AR, POLICIES_AR
from schemas import AssistantIntent
from gemini_client import (
    GEMINI_API_BASE,
    GEMINI_MODELS,
    GeminiError,
    classify_message as classify_gemini,
)


class FakeJsonResponse:
    def __init__(self, content):
        self.content = content

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def read(self):
        return json.dumps(self.content).encode("utf-8")


class FakeGeminiResponse:
    def __init__(self, content):
        self.content = content

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def read(self):
        return json.dumps(
            {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"text": json.dumps(self.content, ensure_ascii=False)}
                            ]
                        }
                    }
                ]
            }
        ).encode("utf-8")


class FakeResponse:
    def __init__(self, content):
        self.content = content

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def read(self):
        return json.dumps(
            {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(self.content, ensure_ascii=False)
                        }
                    }
                ]
            }
        ).encode("utf-8")


class OpenRouterTests(unittest.TestCase):
    def test_client_requests_free_router_and_parses_intent(self):
        model_response = {
            "intent": "create_booking",
            "service": "تنظيف أسنان",
            "appointment_date": (date.today() + timedelta(days=1)).isoformat(),
            "appointment_time": "10:30",
            "reply": "",
        }
        state = {
            "messages": [{"role": "user", "content": "أريد تنظيف أسنان غدًا"}],
            "flow": {"type": "create"},
        }

        with patch(
            "openrouter_client.urlopen",
            return_value=FakeResponse(model_response),
        ) as mocked_urlopen:
            result = classify_message("test-key", "أريد تنظيف أسنان غدًا", state)

        request = mocked_urlopen.call_args.args[0]
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(payload["model"], FREE_MODEL)
        self.assertEqual(request.get_header("Authorization"), "Bearer test-key")
        self.assertEqual(result.intent, "create_booking")
        self.assertEqual(result.service, "تنظيف أسنان")

    def test_model_extracted_booking_still_requires_user_confirmation(self):
        state = {
            "bookings": {"MF-2048": {"booking_id": "MF-2048", "status": "confirmed"}},
            "pending_action": None,
            "flow": None,
        }
        intent = AssistantIntent.model_validate(
            {
                "intent": "create_booking",
                "service": "تنظيف أسنان",
                "appointment_date": (date.today() + timedelta(days=1)).isoformat(),
                "appointment_time": "10:30",
            }
        )

        with patch("assistant.classify_message", return_value=intent):
            reply = get_assistant_reply(
                "أبغى موعد تنظيف الأسنان غدًا الساعة 10:30",
                state,
                api_key="test-key",
            )

        self.assertIn("هل تؤكد", reply)
        self.assertEqual(state["pending_action"]["type"], "create")
        self.assertEqual(len(state["bookings"]), 1)

        confirmation = get_assistant_reply("نعم", state, api_key="test-key")
        self.assertIn("تم إنشاء حجز تجريبي", confirmation)
        self.assertEqual(len(state["bookings"]), 2)

    def test_policy_questions_return_the_approved_policy_text(self):
        state = {
            "bookings": {},
            "pending_action": None,
            "flow": None,
        }
        intent = AssistantIntent.model_validate(
            {
                "intent": "policy_query",
                "policy_topic": "refund",
            }
        )

        with patch("assistant.classify_message", return_value=intent):
            reply = get_assistant_reply(
                "ما شروط استرداد المبلغ؟",
                state,
                api_key="test-key",
            )

        self.assertEqual(reply, POLICIES_AR["refund"])

    def test_complaint_intent_returns_the_matching_approved_response(self):
        state = {
            "bookings": {},
            "pending_action": None,
            "flow": None,
        }
        intent = AssistantIntent.model_validate(
            {
                "intent": "complaint",
                "complaint_type": "waiting_time",
            }
        )

        with patch("assistant.classify_message", return_value=intent):
            reply = get_assistant_reply(
                "انتظرت كثيرًا وأريد تقديم شكوى",
                state,
                api_key="test-key",
            )

        self.assertEqual(reply, COMPLAINT_RESPONSES_AR["waiting_time"])
        self.assertIsNone(state["flow"])

    def test_api_timeout_is_bounded_and_reported(self):
        state = {"messages": [], "flow": None}

        with patch(
            "openrouter_client.urlopen",
            side_effect=TimeoutError,
        ) as mocked_urlopen:
            with self.assertRaisesRegex(OpenRouterError, "15 ثانية"):
                classify_message("test-key", "مرحبا", state)

        self.assertEqual(
            mocked_urlopen.call_args.kwargs["timeout"],
            REQUEST_TIMEOUT_SECONDS,
        )

    def test_rate_limit_has_actionable_error(self):
        state = {"messages": [], "flow": None}
        rate_limit = HTTPError(
            "https://openrouter.ai/api/v1/chat/completions",
            429,
            "Too Many Requests",
            hdrs=None,
            fp=None,
        )

        with patch("openrouter_client.urlopen", side_effect=rate_limit):
            with self.assertRaisesRegex(OpenRouterError, "بلغ حد الاستخدام"):
                classify_message("test-key", "مرحبا", state)

    def test_gemini_uses_supported_model_and_parses_intent(self):
        model_response = {
            "intent": "create_booking",
            "service": "تنظيف أسنان",
            "appointment_date": (date.today() + timedelta(days=1)).isoformat(),
            "appointment_time": "10:30",
            "reply": "",
        }
        state = {
            "messages": [],
            "flow": {"type": "create"},
        }
        model_list = {
            "models": [
                {
                    "name": f"models/{GEMINI_MODELS[0]}",
                    "supportedGenerationMethods": ["generateContent"],
                }
            ]
        }

        with patch(
            "gemini_client.urlopen",
            side_effect=[
                FakeJsonResponse(model_list),
                FakeGeminiResponse(model_response),
                FakeGeminiResponse(model_response),
            ],
        ) as mocked_urlopen:
            result = classify_gemini("test-gemini-key", "أريد تنظيف أسنان", state)
            classify_gemini("test-gemini-key", "أريد تنظيف أسنان", state)

        discovery_request = mocked_urlopen.call_args_list[0].args[0]
        request = mocked_urlopen.call_args_list[1].args[0]
        self.assertEqual(mocked_urlopen.call_count, 3)
        self.assertEqual(discovery_request.full_url, GEMINI_API_BASE)
        self.assertEqual(discovery_request.method, "GET")
        self.assertIn(
            f"/{GEMINI_MODELS[0]}:generateContent",
            request.full_url,
        )
        self.assertEqual(request.get_header("X-goog-api-key"), "test-gemini-key")
        self.assertEqual(result.intent, "create_booking")
        self.assertEqual(result.service, "تنظيف أسنان")

    def test_gemini_404_falls_back_to_next_supported_model(self):
        model_response = {
            "intent": "general",
            "reply": "أهلاً بك",
        }
        state = {"messages": [], "flow": None}
        not_found = HTTPError(
            "https://generativelanguage.googleapis.com/v1beta/models",
            404,
            "Not Found",
            hdrs=None,
            fp=None,
        )
        model_list = {
            "models": [
                {
                    "name": f"models/{GEMINI_MODELS[0]}",
                    "supportedGenerationMethods": ["generateContent"],
                },
                {
                    "name": f"models/{GEMINI_MODELS[1]}",
                    "supportedGenerationMethods": ["generateContent"],
                },
            ]
        }

        with patch(
            "gemini_client.urlopen",
            side_effect=[
                FakeJsonResponse(model_list),
                not_found,
                FakeGeminiResponse(model_response),
            ],
        ) as mocked_urlopen:
            result = classify_gemini("test-gemini-key", "مرحبا", state)

        self.assertEqual(mocked_urlopen.call_count, 3)
        self.assertEqual(result.intent, "general")

    def test_failed_model_request_falls_back_to_local_reply_with_error(self):
        state = {
            "bookings": {},
            "pending_action": None,
            "flow": None,
            "messages": [],
        }

        with patch(
            "assistant.classify_message",
            side_effect=OpenRouterError("انتهت مهلة الاتصال"),
        ):
            reply = get_assistant_reply(
                "أريد حجز موعد",
                state,
                api_key="test-key",
            )

        self.assertIn("تعذر الاتصال بالنموذج", reply)
        self.assertIn("لإكمال الحجز التجريبي", reply)
        self.assertEqual(state["flow"]["type"], "create")


if __name__ == "__main__":
    unittest.main()

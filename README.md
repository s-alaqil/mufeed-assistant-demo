# Mufeed — Arabic Dental Clinic Assistant Demo

Mufeed is an Arabic-first interactive demo for a fictional dental clinic.
When a Gemini API key is configured, it uses Gemini to understand
conversational Arabic and extract booking details. OpenRouter remains as an
optional fallback provider. Without a provider key, it falls back to simple
intent and conversation rules.
Users can create, reschedule, and cancel demo bookings, ask about refund
eligibility, and read the no-show policy.

All booking records and policies are fictional and live only in the current
Streamlit session. No real appointment or payment is changed.

## Features

- Right-to-left Arabic chat UI with quick action buttons.
- Follow-up questions to collect service, date, time, and booking ID.
- Explicit confirmation before creating, rescheduling, cancelling, or
  simulating a refund.
- Pydantic validation for model-extracted services, appointment dates, times,
  and reschedule requests. Changes still require explicit user confirmation.
- A seeded demo booking (`MF-2048`) for trying existing-booking flows.
- Gemini is the primary model provider; OpenRouter's free-model router is optional.
- No OpenAI integration, real payment processing, or patient data storage.

## Run locally

Requires Python 3.10 or later. Without an API key the rule-based demo still
works. OpenRouter free-model availability and rate limits may change.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

## Test

```bash
python -m unittest discover -s tests -v
```

## Deploy a live demo

1. Push this repository to GitHub.
2. Create an app in Streamlit Community Cloud and select this repository,
   branch `main`, and file `app.py`.
3. In Streamlit app settings, add `GEMINI_API_KEY` under **Secrets** to enable
   Gemini, or add `OPENROUTER_API_KEY` for the optional OpenRouter fallback.
   Do not commit API keys to GitHub.
4. Deploy and share the public Streamlit URL.

The configured model provider receives recent chat messages to produce a
response. Do not enter real patient or other sensitive personal information
in this demo.

## Demo policy

The human-readable Arabic policy with explicit conditions and examples is in
`POLICY_AR.md`; the response strings used by the app are in `policies.py`.
Update both when changing a demo rule. These are fictional sample rules, not
real clinic policies.

# Mufeed — Arabic Dental Clinic Assistant Demo

Mufeed is an Arabic-first interactive demo for a fictional dental clinic.
When an OpenRouter API key is configured, it uses OpenRouter's free-model
router to understand conversational Arabic and extract booking details.
Without a key, it falls back to simple intent and conversation rules.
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
- The app selects OpenRouter's free-model router and never requests a paid model.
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
3. In Streamlit app settings, add `OPENROUTER_API_KEY` under **Secrets** to
   enable model responses. Do not commit the key to GitHub.
4. Deploy and share the public Streamlit URL.

OpenRouter receives the recent chat messages to produce a response. Do not
enter real patient or other sensitive personal information in this demo.

## Demo policy

The Arabic demo policy catalog is in `policies.py`. It covers booking,
cancellation, rescheduling, simulated refunds, no-shows, supported services,
doctors, complaints, and medical-advice limits. Unknown policy questions must
not be guessed; the catalog also notes that no official clinic contact details
are configured. These are fictional sample rules, not real clinic or legal
advice.

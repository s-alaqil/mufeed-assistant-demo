# Mufeed — Arabic Dental Clinic Assistant Demo

Mufeed is a free, Arabic-first interactive demo for a fictional dental clinic.
It uses simple intent and conversation rules rather than a paid language model
or API. Users can create, reschedule, and cancel demo bookings, ask about
refund eligibility, and read the no-show policy.

All booking records and policies are fictional and live only in the current
Streamlit session. No real appointment or payment is changed.

## Features

- Right-to-left Arabic chat UI with quick action buttons.
- Follow-up questions to collect service, date, time, and booking ID.
- Explicit confirmation before creating, rescheduling, cancelling, or
  simulating a refund.
- Rule-based extraction followed by Pydantic validation for supported services,
  appointment dates, times, and reschedule requests. Pydantic models can produce
  JSON Schema; no AI API is called or prompted to emit JSON.
- A seeded demo booking (`MF-2048`) for trying existing-booking flows.
- No OpenAI key, paid API, real payment processing, or patient data storage.

## Run locally

Requires Python 3.10 or later. No API key or billing account is needed.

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
3. Deploy. No API key or Secrets configuration is required.
4. Share the public Streamlit URL.

## Demo policy

The sample refund policy permits a simulated refund only when a paid demo
booking is cancelled at least 24 hours before its appointment. No-shows are
not eligible. This is fictional sample logic, not real clinic or legal advice.

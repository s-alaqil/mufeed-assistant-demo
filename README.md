# Mufeed — Arabic Dental Clinic Assistant Demo

Mufeed is an Arabic-first chat assistant for a fictional dental clinic. It can
create appointments and help users reschedule, cancel, or request a simulated
refund. Booking records and policies are fictional and exist only in the
current Streamlit session. No real appointment or payment is changed.

## Features

- Right-to-left Arabic chat UI with quick action buttons.
- OpenAI-powered conversational responses and tool calls.
- Session-only demo bookings, including a seeded appointment for trying the
  reschedule and cancellation flows.
- Explicit confirmation before rescheduling, cancelling, or simulating a
  refund.
- Optional Qwen tokenizer count, adapted from the Colab notebook. It is an
  estimate and does not represent the exact token usage billed by OpenAI.
- No real payment processing, clinic integration, or patient data storage.

## Run locally

Requires Python 3.10 or later and an OpenAI API key.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export OPENAI_API_KEY="your-key"
streamlit run app.py
```

On Windows PowerShell, set the key for the current terminal with:

```powershell
$env:OPENAI_API_KEY="your-key"
streamlit run app.py
```

Never commit an API key. For Streamlit Community Cloud, add
`OPENAI_API_KEY` under **App settings → Secrets**. Optionally set
`OPENAI_MODEL` (defaults to `gpt-4o-mini`).

## Test

```bash
python -m unittest discover -s tests -v
```

## Deploy a live demo

1. Push this repository to GitHub.
2. Create an app in Streamlit Community Cloud and select this repository,
   branch `main`, and file `app.py`.
3. Add `OPENAI_API_KEY` in the app's Secrets settings and deploy.
4. Share the public Streamlit URL. Do not put the key in the repository.

## Demo policy

The sample refund policy permits a simulated refund only when a paid demo
booking is cancelled at least 24 hours before its appointment. No-shows are
not eligible. This is fictional sample logic, not real clinic or legal advice.

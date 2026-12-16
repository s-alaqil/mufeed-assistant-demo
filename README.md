# Mufeed — Arabic Dental Clinic Assistant Demo

**Live demo:** https://mufeed-assistant-demo-hjecyz2kgkbugegruyszrp.streamlit.app/

ممتنة لهذه التجربة الرائعه ، مع ا لطيفة العبدالمحسن و اكاديمية سدايا @sdaia Academy

Mufeed is an Arabic-first interactive demo for a fictional dental clinic.
It can use OpenAI to classify messages in Arabic, English, or Arabizi and
extract booking details. Policy and complaint replies come from local files,
and booking changes are handled locally after explicit confirmation.
With an API key the model interprets Arabic, English and Arabizi (including
common misspellings); understanding every wording is not guaranteed. Without
a key, the local parser supports only limited known expressions.
Users can create, reschedule, and cancel demo bookings, ask about refund
eligibility, and read the no-show policy.

All booking records and policies are fictional and live only in the current
Streamlit session. No real appointment or payment is changed.

## Features

- Right-to-left Arabic chat UI with quick action buttons.
- Follow-up questions to collect service, date, time, and booking ID.
- Optional selection of a fictional doctor from the clinic's list.
- The doctor shortcut starts a step-by-step booking with doctor, service,
  date and time controls, followed by confirmation.
- The help shortcut guides users through a simulated complaint. Details stay
  in the current chat session, are not sent to OpenAI in this flow, and are
  not delivered to customer service; no actual follow-up occurs.
- Explicit confirmation before creating, rescheduling, cancelling, or
  simulating a refund. Confirmation uses a limited list of clear expressions;
  ambiguous replies are not treated as consent.
- Pydantic validation for extracted services, appointment dates, times,
  and reschedule requests. Changes still require explicit user confirmation.
- A seeded demo booking (`MF-2048`) for trying existing-booking flows.
- Optional OpenAI integration; without a key, limited local rules are used.
- No real payment processing or patient data storage.

## Run locally

Requires Python 3.10 or later. An OpenAI API key with API billing enabled is
required for AI understanding. ChatGPT subscriptions do not include API usage.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

For local use, add the following to `.streamlit/secrets.toml` (which is
gitignored), or set `OPENAI_API_KEY` as an environment variable:

```toml
OPENAI_API_KEY = "your-api-key"
```

Never commit or share the real key. The app uses `gpt-4o-mini`; your OpenAI
project must have access to that model. When enabled, each message requiring
classification and the fictional policy are sent to OpenAI. Requests are
billable; API errors are shown without performing an action.

## Test

```bash
python -m unittest discover -s tests -v
```

## Deploy a live demo

1. Push this repository to GitHub.
2. Create an app in Streamlit Community Cloud and select this repository,
   branch `main`, and file `app.py`.
3. In the app settings, add `OPENAI_API_KEY` under **Secrets**, save, then
   deploy or restart the app.
4. Share the public Streamlit URL.

Do not enter real patient or other sensitive personal information in this demo.
Anyone with access to a public demo can generate billable API requests. Monitor
usage and configure appropriate OpenAI project limits; this demo has no
per-user authentication or rate limiting.

## Demo policy

The human-readable Arabic policy with explicit conditions and examples is in
`POLICY_AR.md`; the response strings used by the app are in `policies.py`.
Update both when changing a demo rule. These are fictional sample rules, not
real clinic policies.

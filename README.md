# EventMind 2.0

**A three-agent event planning studio.** Give it an event type, date, budget and guest count. Mastermind creates the work plan, Workhorse builds the schedule, budget split and checklist, and Devil's Advocate audits each deliverable and sends rejected work back for revision.

This rebuild keeps the hackathon's core requirement intact while fixing the original application's missing-file, planning, arithmetic, review-loop and interaction problems.

## What the application does

1. **Mastermind — strategy and delegation**
   - Creates one work package for each required deliverable.
   - Identifies assumptions, dependencies and risks.
2. **Workhorse — delivery**
   - Builds an event timeline with pre-event milestones, an event-day run of show and post-event closeout.
   - Creates a category-based budget allocation, including contingency.
   - Creates an actionable, prioritised checklist with dates.
3. **Devil's Advocate — quality control**
   - Runs deterministic checks for date windows, minimum coverage and exact budget arithmetic.
   - Uses a separate LLM review to identify missing or unrealistic planning details.
   - Sends concrete feedback back to Workhorse for up to `MAX_REVISIONS` revision passes.

A plan is still returned when a section does not pass after the configured revision limit. That section is clearly marked with its unresolved review issues; the app does not pretend that it passed.

## Improvements in this rebuild

- Rebuilt the interface with a responsive layout, clear form hierarchy, live agent activity, accessible tabs, review states and readable deliverable views.
- Added currency selection (NGN by default), optional location, event format and planning notes.
- Fixed the static-file mismatch: the original API served `static/index.html` and mounted a `static/` directory that were not included in the supplied project.
- Reworked prompts into versioned templates in `eventmind/prompts.py`; user-entered notes are treated as data, not instructions to the agents.
- Replaced LLM budget arithmetic with deterministic percentage normalisation and cent-level allocation, so the line items add up exactly to the entered budget.
- Calculates schedule dates and checklist due dates from event-relative offsets rather than trusting model-generated date strings.
- Added stricter input validation, timezone-aware date validation, bounded concurrency, error messages, cancellation and health checks.
- Fixed the review logic so deterministic or LLM issues cannot be silently discarded when the reviewer approves a draft.
- Added revision limits with visible unresolved concerns instead of an inaccurate blanket approval.
- Added checklist completion tracking for the active page, JSON export and browser print support.
- Added tests for input validation, date calculations, budget arithmetic, prompt guardrails, the homepage and health endpoint.

## Run locally

Python 3.11 or newer is recommended.

### Windows PowerShell

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Open `.env` and add a real API key. The default is Anthropic:

```dotenv
MODEL_PROVIDER=anthropic
MODEL=claude-sonnet-4-5
ANTHROPIC_API_KEY=your_real_key_here
APP_TIMEZONE=Africa/Lagos
```

To use OpenAI instead, set `MODEL_PROVIDER=openai`, set `MODEL` to a model available to your API account, and provide `OPENAI_API_KEY`.

Start the app:

```powershell
uvicorn app:app --reload
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). The health endpoint is [http://127.0.0.1:8000/api/health](http://127.0.0.1:8000/api/health).

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
# Add your provider API key to .env, then:
uvicorn app:app --reload
```

## Deploy on Render

1. Push the contents of this folder to a GitHub repository.
2. In Render, choose **New → Blueprint** and select the repository; Render will read `render.yaml`.
3. Set the secret `ANTHROPIC_API_KEY` in the Render service environment (or change the provider and use its key).
4. Deploy and open the HTTPS URL Render gives you.

The service uses `/api/health` as its health check. The API key must be configured as a secret environment variable; do not put it in source code or commit `.env`.

## Run tests

```bash
pip install -r requirements-dev.txt
pytest -q
```

The unit tests do not make live model calls. To test the full agent workflow, configure a provider key and run an event through the web interface.

## Project structure

```text
EventMind/
├── app.py                     # FastAPI routes and SSE response stream
├── eventmind/
│   ├── agents.py               # LangGraph nodes and review/revision routing
│   ├── config.py               # Provider, timezone and concurrency settings
│   ├── planning.py             # Date enrichment, exact budget math and hard checks
│   ├── prompts.py              # Versioned prompts for all three agents
│   └── schemas.py              # Pydantic input and structured-output schemas
├── static/
│   ├── app.js                  # Streaming UI, agent states and deliverable rendering
│   ├── index.html              # Application interface
│   └── styles.css              # Responsive design and print styles
├── tests/
│   ├── test_app.py
│   └── test_planning.py
├── .env.example
├── .gitignore
├── REBUILD_NOTES.md           # source review, implementation changes and scope notes
├── render.yaml
├── requirements.txt
└── requirements-dev.txt
```

## What is intentionally not included

- **Vendor booking, payment processing or real-time price lookup:** the prompt asks for planning deliverables, not external transactions. Prices and availability must be confirmed by the organiser.
- **Calendar, email, ticketing or messaging integrations:** not part of the supplied brief and would require accounts, permissions and additional secrets.
- **Persistent user accounts or cloud-stored projects:** plans are generated for the current session and can be exported as JSON. Checklist completion is kept in the current browser session only.
- **Production authentication and rate limiting:** the hackathon app is a public demo API. Add identity, request limits and provider-spend controls before exposing it to high traffic; otherwise anonymous users may trigger model usage.
- **Automatic legal or permit decisions:** the agents can flag items to verify, but they do not make authoritative legal or safety determinations.
- **Guaranteed approval:** the reviewer can still find unresolved concerns after the revision limit. Those concerns remain visible rather than being hidden.

## Notes and limitations

- The app needs an API key for the selected model provider to generate plans. The landing page and health endpoint can load without one.
- The default model name is configurable. Change `MODEL` if that model is not available to your provider account.
- The quality of the output depends on the model. Devil's Advocate is a useful second opinion, not a replacement for a professional event producer or organiser review.
- A date is interpreted in `APP_TIMEZONE` (default `Africa/Lagos`). Change that setting for a different primary audience.

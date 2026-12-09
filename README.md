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

## Deploy and test from a phone (Render)

You do not need your laptop switched on. Render builds and runs the app from GitHub in its cloud.

1. Open [Render](https://render.com/) in your phone browser and sign in.
2. Connect your GitHub account and authorise access to `Ilaye-genai/Event-scheduler`.
3. In the Render dashboard, choose **New → Blueprint** and select this repository. Render reads `render.yaml`. If you prefer manual setup, choose **New → Web Service` and use the settings below.
4. Open the created service's **Environment** page. Add `ANTHROPIC_API_KEY` with your real provider key. Keep it private; never put it in GitHub or the app's browser form. The blueprint defaults to Anthropic. For OpenAI, set `MODEL_PROVIDER=openai`, choose a model available to your account, and add `OPENAI_API_KEY`.
5. Save the environment changes and deploy/redeploy the service.
6. Wait for the deploy to report **Live**, then open the HTTPS `.onrender.com` URL on your phone. Submit a small test event to exercise the actual agents.

Manual Web Service settings if needed:
- Repository: `Ilaye-genai/Event-scheduler`
- Runtime: Python
- Build command: `pip install -r requirements.txt`
- Start command: `uvicorn app:app --host 0.0.0.0 --port $PORT`
- Health check path: `/api/health`
- Environment: `MODEL_PROVIDER=anthropic`, `MODEL=claude-sonnet-4-5`, `APP_TIMEZONE=Africa/Lagos`, `MAX_REVISIONS=2`, plus the provider API key as a secret.

The service uses `/api/health` as its health check. A successful health check confirms that the web server is running; it does **not** prove the model key works. Run a real plan to test the provider connection.

### Free-tier behaviour

Render offers free web services for testing, but free services spin down after 15 minutes without traffic and can take about a minute to wake. The free filesystem is ephemeral, so this app must not rely on local files for permanent plan storage. Provider API usage is separate and may cost money. Check your provider's billing and set usage limits before testing.

### Other option: Railway

Railway can also deploy from GitHub. Create a project from this repository, add the same environment variables in the service's **Variables** tab (its Raw Editor can accept dotenv-style variables), then generate a public domain in service networking settings. Railway's pricing/credits depend on the current account offer; do not assume it is permanently free.

## Agent reference documents

- `AGENT.md` — roles, responsibilities and orchestration contract.
- `SKILLS.md` — planning, quality and maintenance capabilities.
- `SAFETY.md` — prompt-injection, secrets, privacy, tool permissions and release safeguards.

These documents complement the executable prompts in `eventmind/prompts.py`; update both when changing agent behaviour.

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

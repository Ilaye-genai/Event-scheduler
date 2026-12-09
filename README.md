# EventMind 2.0

**A three-agent event planning studio.** Give it an event type, date, budget and guest count. Mastermind creates the strategy, Workhorse builds the schedule, budget and checklist, and Devil's Advocate audits the deliverables and requests revisions where needed.

## AI provider and model

EventMind is configured to use **DeepSeek** through its OpenAI-compatible API. The default model is:

- Model API name: `deepseek-flash`
- Model served: **DeepSeek-V4.1-Flash-1017**
- Base URL: `https://api.deepseek.com`

DeepSeek's API documentation currently recommends the `deepseek-flash` API name for its latest Flash model. It supports tool calling and structured output, which this application uses for typed agent responses. The model is a good default for multi-agent planning because it balances capability, speed and cost. For especially difficult reasoning tasks, DeepSeek also lists `deepseek-v4-pro`, but it is more expensive.

Official references:
- [DeepSeek API quick start](https://api-docs.deepseek.com/)
- [DeepSeek models and pricing](https://api-docs.deepseek.com/quick_start/pricing/)
- [DeepSeek API change log](https://api-docs.deepseek.com/updates/)
- [LangChain create_agent documentation](https://docs.langchain.com/oss/python/langchain/agents)

## Agent architecture

The three LLM agents are built with **`from langchain.agents import create_agent`**. The application uses LangGraph to coordinate their workflow and revision loop. It does **not** use the deprecated `langgraph.prebuilt.create_react_agent`.

1. **Mastermind — strategy and delegation**
   - Creates exactly three work packages: schedule, budget and checklist.
   - Identifies assumptions, dependencies and risks.
2. **Workhorse — delivery**
   - Produces the schedule, budget allocation and actionable checklist using Pydantic structured-output schemas.
   - Revises deliverables when the reviewer returns actionable feedback.
3. **Devil's Advocate — quality control**
   - Combines model review with deterministic Python checks.
   - Requests revisions for material issues and preserves unresolved concerns.

The workflow starts with a draft and allows up to `MAX_REVISIONS` revision passes.

## What the application does

- Responsive web interface with streamed agent progress and live agent status updates.
- Schedule milestones and event-day run of show.
- Budget allocation normalised in Python so line items add up exactly to the entered budget.
- Contingency allocation between 5% and 15%.
- Checklist with priorities and event-relative due dates.
- Review status and unresolved concerns.
- JSON export, print support and health endpoint.
- Input validation, bounded model concurrency, per-IP request limiting, cancellation and user-friendly errors.

The app is a planning assistant. It does not book venues, contact suppliers, process payments, retrieve live vendor prices or persist plans to user accounts.

## Configure the API keys

1. Create a DeepSeek API key from the [DeepSeek Platform](https://platform.deepseek.com/api_keys).
2. Create a Groq API key from the [Groq Console](https://console.groq.com/keys) for voice dictation.
3. Add both keys to your deployment's server-side environment variables. Never put them in frontend code, commit them to GitHub or paste them into an event description.

Use these values:

```dotenv
MODEL_PROVIDER=deepseek
MODEL=deepseek-flash
DEEPSEEK_API_KEY=your_real_deepseek_api_key
GROQ_API_KEY=your_real_groq_api_key
APP_TIMEZONE=Africa/Lagos
MAX_REVISIONS=2
MAX_PARALLEL_CALLS=3
```

You do not need an Anthropic key or an OpenAI key for this configuration. DeepSeek powers the event-planning agents; Groq is used only for Whisper speech transcription.


## Voice dictation (Groq Whisper)

The optional voice control sits underneath **“What else should the agents know?”**. On supported HTTPS browsers, users can tap **Dictate**, speak, and see the transcript appended to the notes field while they are speaking. They can stop manually, edit the text, or let the one-minute limit stop recording automatically.

- Speech model: `whisper-large-v3-turbo` on Groq.
- The browser captures audio locally and packages it into valid, mono PCM WAV segments of approximately 10 seconds.
- Each segment is sent to the EventMind backend and transcribed by Groq; recognised text is appended progressively as each segment returns.
- The microphone is stopped automatically after 60 seconds. Users can also stop it at any time.
- The `GROQ_API_KEY` stays on the server and is never sent to browser JavaScript.
- The application does not write microphone audio to its filesystem or a database. Audio segments are transmitted to Groq for transcription; consult Groq's current privacy and data controls for provider-side handling.

**Streaming limitation:** Groq's documented Whisper transcription endpoint accepts an audio file and returns a transcription; it does not expose token-by-token live streaming. EventMind therefore gives near-live, incremental updates by transcribing short audio segments during recording. Each segment appears after that request completes, rather than word-by-word as audio enters the model. [Groq speech-to-text documentation](https://console.groq.com/docs/speech-to-text).

Groq lists `whisper-large-v3-turbo` at $0.04 per audio hour with a minimum billed length of 10 seconds per request. Since dictation is split into approximately 10-second segments with a small overlap, a full one-minute dictation can generate up to seven transcription requests, including the final partial segment. Check current pricing and account limits before public use.

## Update your existing Vercel deployment

Since the app is already deployed and working:

1. Open your project in the [Vercel Dashboard](https://vercel.com/dashboard).
2. Go to **Settings → Environment Variables**.
3. Add `DEEPSEEK_API_KEY` and paste your actual DeepSeek key as its value.
4. Add `GROQ_API_KEY` and paste your actual Groq key as its value. Keep it server-side as a secret.
5. Add or confirm the other settings:
   - `MODEL_PROVIDER` = `deepseek`
   - `MODEL` = `deepseek-flash`
   - `APP_TIMEZONE` = `Africa/Lagos`
   - `MAX_REVISIONS` = `2`
   - `MAX_PARALLEL_CALLS` = `3`
6. Apply the variables to the environments you use (Production, Preview, and/or Development).
7. Go to **Deployments** and redeploy the latest deployment so the new environment variables are loaded.
8. Open the live URL, generate a small test plan, then test microphone dictation. A successful homepage load alone does not test either provider key.

If Vercel still reports an authentication or provider error, check the deployment's runtime logs and confirm the key is active and has API balance/credits. API usage is billed separately by DeepSeek.

## Run locally

Python 3.11 or newer is recommended.

### Windows PowerShell

```powershell
py -3.11 -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Add your DeepSeek key to `.env`, then run:

```powershell
uvicorn app:app --reload
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). Health check: [http://127.0.0.1:8000/api/health](http://127.0.0.1:8000/api/health).

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
# Add DEEPSEEK_API_KEY to .env, then:
uvicorn app:app --reload
```

## Deploy with Render (alternative)

The repository includes `render.yaml` configured for DeepSeek.

1. Open [Render](https://render.com/) and create a Blueprint from this GitHub repository.
2. In the service's **Environment** page, add `DEEPSEEK_API_KEY` as a secret.
3. Deploy/redeploy and open the generated HTTPS URL.
4. Generate a test plan to verify the provider integration.

Manual settings: Python runtime; build command `pip install -r requirements.txt`; start command `uvicorn app:app --host 0.0.0.0 --port $PORT`; health path `/api/health`.

Render's free web services may spin down after inactivity, and provider API usage is not included in hosting. Check current platform pricing and limits before relying on a free tier.

## Tests

```bash
pip install -r requirements-dev.txt
pytest -q
```

The automated tests do not make live DeepSeek API calls. A real end-to-end test requires a valid `DEEPSEEK_API_KEY`.

## Project structure

```text
EventMind/
├── app.py
├── eventmind/
│   ├── agents.py       # create_agent workers + LangGraph orchestration
│   ├── config.py       # DeepSeek configuration
│   ├── planning.py     # date enrichment, budget math and hard checks
│   ├── prompts.py      # versioned agent prompts
│   └── schemas.py      # Pydantic input/output schemas
├── static/
│   ├── app.js
│   ├── index.html
│   └── styles.css
├── tests/
├── .env.example
├── AGENT.md
├── SKILLS.md
├── SAFETY.md
├── render.yaml
├── requirements.txt
└── requirements-dev.txt
```

## Safety and deployment notes

- Keep `DEEPSEEK_API_KEY` and `GROQ_API_KEY` on the server only. Do not expose them in browser JavaScript or commit them.
- Public unauthenticated deployments can allow others to trigger API usage. Before sharing widely, add authentication, request rate limits and provider-spend controls.
- The health endpoint confirms that the web server is running; it does not verify the API key or model. Test by generating a plan.
- Model output is validated against schemas, while budget calculations and date enrichment remain deterministic Python operations.
- The agents do not provide professional legal, safety or event-production certification. Confirm important local requirements with qualified people.


## Venue scouting and calendar tools

EventMind can preview nearby places for an in-person or hybrid event using OpenStreetMap data. It geocodes the entered location with Nominatim (Photon fallback), then queries Overpass for named venues, dining options and outdoor spaces. No map API key is required. Results are cached for one hour, requests identify the app with a User-Agent, and venue lookups are rate-limited separately from plan generation.

- Venue API: `GET /api/venues?q=Port%20Harcourt&event_type=conference`
- Map tiles and venue data are provided by OpenStreetMap contributors.
- Venue names, locations and websites are community-maintained map data; organisers must confirm availability, pricing and suitability directly.
- If map services are unavailable, EventMind continues planning without venue results.

After a plan is generated, the interface can export the schedule and checklist as an `.ics` calendar file, open individual schedule items in Google Calendar, and compare plan dates with a user-selected `.ics` calendar export. Calendar clash checking happens in the browser; EventMind does not connect to or upload a user's calendar.

The header's three-orbit atom mark is animated with CSS. The animation respects the device's reduced-motion accessibility setting.

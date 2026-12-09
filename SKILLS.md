# EventMind Agent Skills

This document describes the capabilities agents may use while planning and maintaining EventMind. It is a capability guide, not permission to access external systems or perform transactions.

## Planning skills

### Event brief interpretation
- Extract event type, date, guest count, budget, currency, location, format and organiser notes.
- Distinguish supplied facts from assumptions and unanswered questions.
- Adapt recommendations to in-person, virtual and hybrid formats.

### Schedule design
- Build a useful timeline from preparation to post-event closeout.
- Sequence setup, technical checks, guest arrival, programme, services, closing and breakdown as relevant.
- Use relative day offsets; let application code calculate calendar dates.
- Provide an owner/role and a clear purpose for each milestone.

### Budget planning
- Suggest event-specific categories and percentage allocations.
- Include a contingency reserve between 5% and 15%.
- Consider guest count, format, location and budget-per-guest constraints.
- Leave currency arithmetic to `eventmind/planning.py`; do not invent supplier quotes.
- Explain estimates and identify costs requiring confirmation.

### Checklist generation
- Convert the plan into distinct actions with a priority, category, due offset and completion description.
- Cover dependencies and operational details relevant to the event.
- Avoid vague tasks such as “prepare everything”.

### Quality assurance
- Apply deterministic checks before model review.
- Check schedule coverage, event-relative dates, budget totals and task quality.
- Give Workhorse actionable corrections.
- Keep unresolved issues visible after the configured revision limit.

### Voice dictation
- Capture microphone audio only after an explicit user action and use the browser's secure media APIs.
- Stream incremental text into the optional event-notes field by sending short, valid audio segments to the backend for Groq Whisper transcription.
- Enforce the one-minute session limit and allow manual stop and text editing.
- Keep the Groq credential on the backend; never expose it in frontend code.

## Coding and maintenance skills

- Read the existing implementation before editing; preserve the FastAPI + LangGraph architecture unless a deliberate migration is approved.
- Build the three LLM roles with `langchain.agents.create_agent`; do not use deprecated `langgraph.prebuilt.create_react_agent`.\n- Keep LangGraph for workflow orchestration and revision routing.\n- Use the DeepSeek OpenAI-compatible API through `langchain-openai`, with `deepseek-flash` as the default model. Use Groq's `whisper-large-v3-turbo` only for speech transcription.\n- Keep agent prompts in `eventmind/prompts.py`, schemas in `eventmind/schemas.py`, deterministic planning logic in `eventmind/planning.py`, and agent construction/routing in `eventmind/agents.py`.
- Keep browser behavior in `static/app.js`, markup in `static/index.html`, and styles in `static/styles.css`.
- Run `pytest -q` and relevant syntax checks after changes.
- Update README and tests when changing setup, environment variables, endpoints or workflow behavior.

## Tool and integration boundaries

- Use only integrations explicitly configured by the application owner.
- Do not assume internet search, maps, calendars, email, messaging, payments or vendor systems are available.
- If a future integration is added, document its purpose, permissions, data handling, failure modes and tests.
- Treat external results as unverified until checked; identify the source and time sensitivity in user-facing output.

## Output quality

- Be concise, concrete and event-specific.
- Use the user's selected currency and timezone configuration.
- Clearly label estimates, assumptions and organiser confirmation tasks.
- Never imply that an AI-generated plan is a confirmed booking or professional safety/legal approval.

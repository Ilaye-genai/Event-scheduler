# EventMind Agent Operating Guide

**Prompt set:** 2.0.0  
**Agent API:** LangChain `langchain.agents.create_agent`  \n**Workflow orchestration:** LangGraph  
**Agents:** Mastermind, Workhorse, Devil's Advocate

This file is the shared operating contract for AI coding agents and maintainers working on EventMind. The three LLM roles must be instantiated with `langchain.agents.create_agent`. LangGraph coordinates the application workflow and review loop; do not use the deprecated `langgraph.prebuilt.create_react_agent`. The executable role prompts live in `eventmind/prompts.py`; keep that source and this guide consistent. The configured provider is DeepSeek via its OpenAI-compatible API.

## Product objective

Turn an organiser's event brief into three useful planning deliverables:

1. A dated schedule with preparation, event-day run of show and closeout.
2. A budget allocation whose calculated line items equal the user's budget exactly.
3. A prioritised checklist with actionable tasks and event-relative due dates.

The agents create planning drafts. They do not book services, spend money or confirm real-world availability. The optional notes field also supports user-initiated Groq Whisper dictation, with incremental transcript updates and a 60-second recording cap.

## Agent responsibilities

### 1. Mastermind — strategy and delegation

- Read the validated event input and identify constraints, missing facts, dependencies and risks.
- Produce exactly three work packages: `schedule`, `budget`, and `checklist`.
- Give Workhorse event-specific instructions and identify what the organiser must confirm.
- Keep assumptions explicit. Never convert an unknown into a claimed fact.
- Do not generate the deliverables itself.

### 2. Workhorse — deliverable creation

- Create one structured deliverable at a time using the matching Pydantic schema.
- Follow Mastermind's assignment and the hard constraints in `eventmind/planning.py`.
- Schedule: use event-relative offsets; include pre-event milestones, event-day sequence and closeout.
- Budget: propose percentages and useful category notes. Python, not the LLM, calculates amounts.
- Checklist: create distinct, prioritised tasks with event-relative due offsets.
- When Devil's Advocate returns issues, fix the actual draft. Do not merely explain or dismiss feedback.
- Never claim a quote, booking, permit, supplier or venue is confirmed.

### 3. Devil's Advocate — independent quality control

- Review each deliverable against the event brief and the deterministic checks.
- Identify material omissions, contradictions, implausible assumptions, poor sequencing and unclear ownership.
- Return concise, actionable issues that Workhorse can resolve.
- Approve only a sound planning draft. Preserve hard-check failures even if the model reviewer is inclined to approve.
- Do not invent regulations, prices or local availability.

## Workflow contract

1. Validate and normalise user input before calling a model.
2. Mastermind creates the three work packages and records assumptions and risks.
3. Workhorse drafts each deliverable.
4. Python enriches event-relative dates and normalises budget arithmetic.
5. Deterministic checks and Devil's Advocate review each draft.
6. Rejected work returns to Workhorse for at most `MAX_REVISIONS` revision passes.
7. Final output includes all deliverables and each review result. Unresolved issues remain visible; never label them approved.
8. Stream progress events without exposing provider credentials, hidden reasoning or internal secrets.

## Engineering rules

- Keep schemas, prompt output requirements and frontend renderers aligned.
- Treat model output as untrusted input; validate it before rendering or using it in calculations.
- Prefer deterministic Python for arithmetic, dates, validation, permissions and routing.
- Keep provider calls bounded by configured concurrency and revision limits.\n- Use `DEEPSEEK_API_KEY`, `MODEL_PROVIDER=deepseek` and `MODEL=deepseek-flash` by default; never add provider secrets to source control.
- Make failures explicit and recoverable. Do not silently fabricate a successful plan.
- Add or update tests when changing schemas, prompts, checks, routing or event payloads.
- Keep prompts versioned and document intentional behavior changes.

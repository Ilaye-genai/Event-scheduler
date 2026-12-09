# EventMind rebuild review

## Requirement from the hackathon brief

The app must let a user enter an **event type**, **date**, **budget** and **number of guests**. Three AI agents then produce a **schedule**, **budget split** and **checklist**:

- **Mastermind** breaks the work down and assigns it.
- **Workhorse** completes each deliverable.
- **Devil's Advocate** checks for mistakes and sends work back for correction.

The rebuild preserves those three roles and deliverables. Currency, location, event format and planning notes provide additional context.

## Findings in the original implementation

1. **Frontend and backend paths did not match.** The API served `static/index.html` and mounted `static/`, but the supplied homepage was at the project root and no static directory was included.
2. **Budget arithmetic was delegated to the model.** The original prompt expected exact totals, while the checks tolerated discrepancies. The UI also assumed dollars despite no currency requirement.
3. **Dates were model-authored strings.** There was no shared event-relative date calculation for schedule and checklist entries.
4. **Audits were shallow.** The original checks did not adequately enforce schedule coverage, event-day sequencing, task ownership or contingency.
5. **A review edge case could hide concerns.** An approved review could discard issues returned by the reviewer.
6. **Revision outcomes were ambiguous.** Unresolved issues after the revision limit were not clearly distinguished from a fully approved plan.
7. **Browser interaction was fragile.** Checklist state was recreated during rendering, stream parsing was minimal, and cancellation and structured export were missing.
8. **Setup files were incomplete.** The README referenced an environment template that was absent, and no test suite was supplied.

## Changes in the rebuild

- Reorganised the app so FastAPI serves the actual static directory.
- Kept the three-agent LangGraph pipeline and moved agent instructions into versioned prompt templates.
- Added Pydantic schemas for input and structured agent outputs.
- Mastermind creates one assignment per deliverable and records assumptions and risks.
- Workhorse emits event-relative schedule and checklist offsets; Python calculates the calendar dates.
- Budget generation uses percentage proposals. Python normalises the split, applies a 5–15% contingency reserve and distributes integer cents using a largest-remainder calculation. The final line items sum exactly to the submitted budget.
- Devil's Advocate combines deterministic checks with an independent LLM critique. Any issue from either source prevents approval and is passed back for revision.
- The graph allows an initial draft plus the configured revision passes. Unresolved issues remain visible.
- Rebuilt the interface with responsive form controls, optional event context, live agent activity, draft rendering, review indicators, checklist progress, JSON export and print support.
- Added SSE keep-alives, API error handling, cancellation and a health endpoint.
- Added setup and deployment instructions, environment template, dependencies and automated tests.

## Deliberately out of scope

The brief asks for an event-planning web app, not a transactional event marketplace. Supplier booking, payment collection, live vendor-price retrieval, ticketing, calendar/email integrations, SMS/WhatsApp messaging, user accounts, cloud project persistence and authoritative legal/permit determinations are not included. These require additional product decisions, integrations, credentials, consent and external verification.

The agents provide planning suggestions. They cannot confirm supplier availability or guarantee live prices. Organisers must verify bookings, costs, local requirements, accessibility and safety details.

## Verification notes

The rebuild was locally reported to pass Python compilation, 11 automated tests, JavaScript syntax validation and a randomized budget-allocation check. A live LLM end-to-end run was not performed because no provider API key was configured and package installation was unavailable in that environment. A complete live agent run still requires installing `requirements.txt` and configuring a valid provider key.

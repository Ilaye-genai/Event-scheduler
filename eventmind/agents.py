"""LangChain create_agent workers coordinated by a LangGraph workflow."""
from __future__ import annotations

import asyncio
import operator
import os
from typing import Annotated, Any, TypedDict

from .config import DEEPSEEK_BASE_URL, settings, validate_model_configuration
from .planning import (
    as_budget,
    enrich_checklist,
    enrich_schedule,
    hard_checks,
    normalize_budget,
)
from .prompts import (
    PROMPT_VERSION,
    devil_prompt,
    mastermind_prompt,
    workhorse_prompt,
)
from .schemas import DELIVERABLES, OUTPUT_SCHEMAS, MastermindPlan, Review


class WorkflowState(TypedDict):
    inp: dict[str, Any]
    strategy: dict[str, Any]
    tasks: list[dict[str, Any]]
    results: dict[str, Any]
    reviews: dict[str, Any]
    revision: int
    events: Annotated[list[dict[str, Any]], operator.add]


def emit(**event) -> None:
    """Send progress events to the custom LangGraph stream when available."""
    try:
        from langgraph.config import get_stream_writer
        get_stream_writer()({"type": "progress", **event})
    except Exception:
        # Progress is optional; agent execution must continue without a stream writer.
        pass


class ModelConfigurationError(RuntimeError):
    """Raised when the app cannot initialise its configured model provider."""


def build_workflow():
    """Build the three LangChain agents and coordinate them with LangGraph.

    All LLM roles use langchain.agents.create_agent. LangGraph handles only the
    deterministic application workflow, review loop and progress events.
    """
    try:
        validate_model_configuration()
        from langchain.agents import create_agent
        from langchain.chat_models import init_chat_model
        from langgraph.graph import END, START, StateGraph
    except (ImportError, ValueError) as exc:
        raise ModelConfigurationError(str(exc)) from exc

    try:
        model = init_chat_model(
            settings.model,
            model_provider="openai",
            api_key=os.environ["DEEPSEEK_API_KEY"],
            base_url=DEEPSEEK_BASE_URL,
            temperature=0.2,
            extra_body={"thinking": {"type": "disabled"}},
        )
        mastermind_agent = create_agent(
            model=model,
            tools=[],
            system_prompt=(
                "You are Mastermind, EventMind's lead event strategy and delegation agent. "
                "Produce exactly three actionable work packages for schedule, budget and checklist. "
                "Make assumptions and risks explicit. Do not invent confirmations."
            ),
            response_format=MastermindPlan,
        )
        workhorse_agents = {
            deliverable: create_agent(
                model=model,
                tools=[],
                system_prompt=(
                    "You are Workhorse, EventMind's event-planning delivery agent. "
                    "Create the requested deliverable precisely, follow the supplied event brief "
                    "and assignment, resolve reviewer feedback, and never claim unverified bookings "
                    "or supplier quotes."
                ),
                response_format=schema,
            )
            for deliverable, schema in OUTPUT_SCHEMAS.items()
        }
        devil_agent = create_agent(
            model=model,
            tools=[],
            system_prompt=(
                "You are Devil's Advocate, EventMind's independent quality auditor. "
                "Review the proposed planning deliverable against the event facts and deterministic "
                "checks. Approve only if there are no material defects; otherwise give concise, "
                "actionable corrections. Never invent regulations, prices or availability."
            ),
            response_format=Review,
        )
    except Exception as exc:
        raise ModelConfigurationError(
            "Could not initialise the DeepSeek model or LangChain agents. "
            "Check DEEPSEEK_API_KEY, MODEL and the deployed dependencies."
        ) from exc

    semaphore = asyncio.Semaphore(settings.max_parallel_calls)

    async def invoke_agent(agent, prompt: str):
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                async with semaphore:
                    result = await agent.ainvoke(
                        {"messages": [{"role": "user", "content": prompt}]}
                    )
                structured = result.get("structured_response")
                if structured is None:
                    raise RuntimeError("Agent did not return the required structured_response.")
                return structured
            except Exception as exc:
                last_error = exc
                await asyncio.sleep(1.0 + attempt)
        raise last_error  # type: ignore[misc]

    async def mastermind(state: WorkflowState):
        emit(agent="mastermind", state="start")
        plan = await invoke_agent(mastermind_agent, mastermind_prompt(state["inp"]))
        emit(agent="mastermind", state="done")
        task_map = {task.deliverable: task.instructions for task in plan.tasks}
        tasks = [
            {
                "deliverable": deliverable,
                "instructions": task_map.get(
                    deliverable,
                    f"Create a complete, practical {deliverable} tailored to this event.",
                ),
            }
            for deliverable in DELIVERABLES
        ]
        strategy = {
            "summary": plan.summary,
            "assumptions": plan.assumptions,
            "risks_to_watch": plan.risks_to_watch,
        }
        return {
            "strategy": strategy,
            "tasks": tasks,
            "events": [{
                "agent": "mastermind",
                "type": "plan",
                "summary": plan.summary,
                "assumptions": plan.assumptions,
                "risks_to_watch": plan.risks_to_watch,
                "tasks": tasks,
                "prompt_version": PROMPT_VERSION,
            }],
        }

    async def workhorse(state: WorkflowState):
        inp = state["inp"]
        todo = [
            task for task in state["tasks"]
            if not state["reviews"].get(task["deliverable"], {}).get("approved", False)
        ]

        async def create_one(task: dict[str, Any]):
            deliverable = task["deliverable"]
            previous_review = state["reviews"].get(deliverable, {})
            issues = previous_review.get("issues", [])
            previous = state["results"].get(deliverable)
            emit(agent="workhorse", deliverable=deliverable, state="start", round=state["revision"])
            prompt = workhorse_prompt(
                deliverable=deliverable,
                inp=inp,
                instructions=task["instructions"],
                previous=previous,
                issues=issues,
            )
            draft = await invoke_agent(workhorse_agents[deliverable], prompt)
            data = draft.model_dump()
            emit(agent="workhorse", deliverable=deliverable, state="done", round=state["revision"])

            if deliverable == "budget":
                data = {"lines": normalize_budget(data["lines"], as_budget(inp))}
            elif deliverable == "schedule":
                data = enrich_schedule(data, inp)
            elif deliverable == "checklist":
                data = enrich_checklist(data, inp)
            return deliverable, data

        pairs = await asyncio.gather(*(create_one(task) for task in todo))
        new_results = dict(pairs)
        return {
            "results": {**state["results"], **new_results},
            "events": [{
                "agent": "workhorse",
                "type": "draft",
                "deliverable": deliverable,
                "round": state["revision"],
                "data": data,
            } for deliverable, data in pairs],
        }

    async def devil(state: WorkflowState):
        inp = state["inp"]
        pending = [
            deliverable for deliverable in DELIVERABLES
            if deliverable in state["results"]
            and not state["reviews"].get(deliverable, {}).get("approved", False)
        ]

        async def review_one(deliverable: str):
            data = state["results"][deliverable]
            hard_issues = hard_checks(deliverable, data, inp)
            emit(agent="devil", deliverable=deliverable, state="start", round=state["revision"])
            review = await invoke_agent(
                devil_agent,
                devil_prompt(deliverable, inp, data, hard_issues),
            )
            model_issues = review.issues
            issues: list[str] = []
            for issue in [*hard_issues, *model_issues]:
                if issue and issue not in issues:
                    issues.append(issue)
            if not review.approved and not issues:
                issues.append(
                    "The reviewer found a material issue but did not provide a correction. "
                    "Review this section manually."
                )
            approved = review.approved and not hard_issues and not model_issues
            emit(agent="devil", deliverable=deliverable, state="done", approved=approved, round=state["revision"])
            return deliverable, {"approved": approved, "issues": issues}

        pairs = await asyncio.gather(*(review_one(deliverable) for deliverable in pending))
        new_reviews = dict(pairs)
        next_revision = state["revision"] + 1
        return {
            "reviews": {**state["reviews"], **new_reviews},
            "revision": next_revision,
            "events": [{
                "agent": "devil",
                "type": "review",
                "deliverable": deliverable,
                "round": state["revision"],
                **review,
            } for deliverable, review in pairs],
        }

    def route_after_review(state: WorkflowState) -> str:
        all_approved = all(
            state["reviews"].get(deliverable, {}).get("approved", False)
            for deliverable in DELIVERABLES
        )
        if all_approved or state["revision"] > settings.max_revisions:
            return "finalize"
        return "workhorse"

    def finalize(state: WorkflowState):
        all_approved = all(
            state["reviews"].get(deliverable, {}).get("approved", False)
            for deliverable in DELIVERABLES
        )
        return {
            "events": [{
                "agent": "system",
                "type": "final",
                "strategy": state["strategy"],
                "results": state["results"],
                "reviews": state["reviews"],
                "rounds": state["revision"],
                "all_approved": all_approved,
                "prompt_version": PROMPT_VERSION,
                "input": state["inp"],
            }],
        }

    graph = StateGraph(WorkflowState)
    graph.add_node("mastermind", mastermind)
    graph.add_node("workhorse", workhorse)
    graph.add_node("devils_advocate", devil)
    graph.add_node("finalize", finalize)
    graph.add_edge(START, "mastermind")
    graph.add_edge("mastermind", "workhorse")
    graph.add_edge("workhorse", "devils_advocate")
    graph.add_conditional_edges(
        "devils_advocate",
        route_after_review,
        {"workhorse": "workhorse", "finalize": "finalize"},
    )
    graph.add_edge("finalize", END)
    return graph.compile()


def initial_state(event_input: dict[str, Any]) -> WorkflowState:
    return {
        "inp": event_input,
        "strategy": {},
        "tasks": [],
        "results": {},
        "reviews": {},
        "revision": 0,
        "events": [],
    }

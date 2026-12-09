"""FastAPI application serving EventMind and its streamed multi-agent workflow."""
from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from eventmind.agents import ModelConfigurationError, build_workflow, initial_state
from eventmind.schemas import EventRequest

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
logger = logging.getLogger("eventmind")

app = FastAPI(
    title="EventMind",
    description="A three-agent event planner: Mastermind, Workhorse and Devil's Advocate.",
    version="2.0.0",
)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def sse(event: dict[str, Any]) -> str:
    payload = json.dumps(event, ensure_ascii=False, default=str)
    return f"event: message\ndata: {payload}\n\n"


def friendly_error(exc: Exception) -> str:
    name = type(exc).__name__.lower()
    message = str(exc).lower()
    if "ratelimit" in name or "rate limit" in message or "429" in message:
        return "The AI provider rate limit was reached. Wait a little, then run the plan again."
    if "timeout" in name or "timed out" in message:
        return "The AI provider timed out. Try again, or choose a faster model in your environment settings."
    if "authentication" in name or "api key" in message or "401" in message:
        return "The AI provider rejected the credentials. Check the API key configured on the server."
    if "structured" in message or "validation" in message or "output parser" in message:
        return "The model returned an incomplete or invalid structured response. Run the plan again."
    return "Planning stopped because the AI workflow encountered an error. Check the server logs and model configuration, then try again."


@app.get("/", include_in_schema=False)
async def home():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
async def health():
    return {"status": "ok", "service": "EventMind", "version": app.version}


@app.post("/api/plan")
async def plan_event(payload: EventRequest, request: Request):
    try:
        workflow = build_workflow()
    except ModelConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    # JSON-mode output normalises date and Decimal values for LangGraph and the prompts.
    event_input = payload.model_dump(mode="json", by_alias=False)

    async def stream_events():
        pending = None
        try:
            graph_input = initial_state(event_input)
            graph_stream = workflow.astream(graph_input, stream_mode="updates")
            iterator = graph_stream.__aiter__()
            pending = asyncio.create_task(iterator.__anext__())
            while True:
                # Heartbeats keep Render/proxy connections alive during a slow model call.
                finished, _ = await asyncio.wait({pending}, timeout=15)
                if not finished:
                    if await request.is_disconnected():
                        logger.info("Client disconnected while EventMind was planning.")
                        pending.cancel()
                        return
                    yield ": keep-alive\n\n"
                    continue
                try:
                    update = pending.result()
                except StopAsyncIteration:
                    break
                if await request.is_disconnected():
                    logger.info("Client disconnected while EventMind was planning.")
                    return
                for node_update in update.values():
                    for event in node_update.get("events", []):
                        yield sse(event)
                pending = asyncio.create_task(iterator.__anext__())
            yield sse({"type": "complete"})
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # provider errors occur after the stream has started
            logger.exception("EventMind planning run failed")
            yield sse({"type": "error", "message": friendly_error(exc)})
        finally:
            if pending is not None:
                if not pending.done():
                    pending.cancel()
                try:
                    await pending
                except (asyncio.CancelledError, StopAsyncIteration):
                    pass
                except Exception:
                    # The original task error has already been surfaced above.
                    pass

    return StreamingResponse(
        stream_events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)

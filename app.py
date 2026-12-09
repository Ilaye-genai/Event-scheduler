"""FastAPI application serving EventMind and its streamed multi-agent workflow."""
from __future__ import annotations

import asyncio
import json
import io
import logging
import os
import wave

import httpx
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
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


_HITS: dict[str, list[float]] = {}


def _rate_limit(request: Request, limit: int = 8, window: int = 600) -> None:
    """Simple in-memory per-IP limiter for the public demo."""
    import time
    ip = (request.headers.get("x-forwarded-for") or (request.client.host if request.client else "?")).split(",")[0].strip()
    now = time.time()
    hits = [t for t in _HITS.get(ip, []) if now - t < window]
    if len(hits) >= limit:
        raise HTTPException(status_code=429, detail="Too many plans from this connection. Please wait a few minutes.")
    hits.append(now)
    _HITS[ip] = hits


@app.post("/api/plan")
async def plan_event(payload: EventRequest, request: Request):
    _rate_limit(request)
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
            graph_stream = workflow.astream(graph_input, stream_mode=["updates", "custom"])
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
                    mode, update = pending.result()
                except StopAsyncIteration:
                    break
                if await request.is_disconnected():
                    logger.info("Client disconnected while EventMind was planning.")
                    return
                if mode == "custom":
                    yield sse(update)
                else:
                    for node_update in update.values():
                        for event in (node_update or {}).get("events", []):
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


@app.post("/api/transcribe")
async def transcribe_audio(audio: UploadFile = File(...)):
    """Transcribe one short, independently encoded WAV segment using Groq Whisper.

    The browser sends approximately ten-second PCM/WAV segments while recording.
    Groq's transcription endpoint is file-based, so the UI streams progress by
    progressively submitting segments rather than keeping one long upload open.
    """
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise HTTPException(
            status_code=503,
            detail="Voice input is not configured yet. Add GROQ_API_KEY to the server environment.",
        )

    content = await audio.read(5 * 1024 * 1024 + 1)
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Audio segment is too large.")
    if len(content) < 44 or content[:4] != b"RIFF" or content[8:12] != b"WAVE":
        raise HTTPException(status_code=400, detail="The audio segment is not a valid WAV recording.")
    try:
        with wave.open(io.BytesIO(content), "rb") as wav_file:
            duration = wav_file.getnframes() / max(1, wav_file.getframerate())
            if wav_file.getnchannels() != 1 or wav_file.getsampwidth() != 2:
                raise HTTPException(status_code=400, detail="Audio must be mono, 16-bit PCM WAV.")
            if duration < 0.5 or duration > 10.5:
                raise HTTPException(status_code=400, detail="Each dictation segment must be between 0.5 and 10.5 seconds.")
    except wave.Error as exc:
        raise HTTPException(status_code=400, detail="The audio segment is not a valid PCM WAV recording.") from exc

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(35.0, connect=5.0)) as client:
            response = await client.post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {api_key}"},
                data={
                    "model": "whisper-large-v3-turbo",
                    "response_format": "json",
                    "temperature": "0",
                },
                files={"file": ("dictation.wav", content, "audio/wav")},
            )
        if response.status_code == 401 or response.status_code == 403:
            raise HTTPException(status_code=503, detail="Groq rejected the configured API key. Check GROQ_API_KEY.")
        if response.status_code == 429:
            raise HTTPException(status_code=429, detail="Groq's transcription rate limit was reached. Please try again shortly.")
        if response.status_code >= 400:
            logger.warning("Groq transcription request failed with status %s", response.status_code)
            raise HTTPException(status_code=502, detail="Groq could not transcribe this audio segment. Please try again.")
        result = response.json()
        transcript = result.get("text", "").strip() if isinstance(result, dict) else ""
        return {"text": transcript}
    except httpx.TimeoutException as exc:
        raise HTTPException(status_code=504, detail="Groq transcription timed out. Please try again.") from exc
    except httpx.HTTPError as exc:
        logger.warning("Groq transcription transport error: %s", type(exc).__name__)
        raise HTTPException(status_code=502, detail="Could not connect to Groq transcription. Please try again.") from exc


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)

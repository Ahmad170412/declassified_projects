#!/usr/bin/env python3
"""
TETRA Guard Proxy — thin FastAPI skeleton (v0.1)
=================================================
Wraps the pure guard API (guard_input / guard_output) as an HTTP service and
demonstrates the proxy pattern: inspect the prompt BEFORE forwarding, inspect
the completion AFTER/AFTER-DURING streaming back.

Endpoints
---------
GET  /healthz               liveness + per-layer warmup status
POST /v1/guard              {"prompt", "user_id"?}      -> input-side verdict
POST /v1/check-output       {"text"}                    -> output-side verdict
POST /v1/chat/completions   OpenAI-compatible passthrough:
                              - non-streaming: forward, guard output, swap in
                                a filter notice when blocked
                              - streaming (SSE): relay chunks while re-checking
                                the accumulated text every N chars; on a trip,
                                terminate with finish_reason="content_filter"

NOT in this skeleton (deliberately): API-key auth, rate limiting, metering,
multi-tenancy. The detection core and the streaming seam are what needed
proving first; the commercial layer bolts onto _check_auth/_meter hooks below.

Configuration (env)
--------------------
TETRA_PROXY_UPSTREAM_URL    default https://api.openai.com/v1/chat/completions
TETRA_PROXY_UPSTREAM_KEY    upstream bearer token; if unset, the caller's own
                            Authorization header is passed through instead
TETRA_PROXY_INSPECT_EVERY   chars between mid-stream output checks (default 512)

Run:  uvicorn service:app --host 0.0.0.0 --port 8080
"""

from __future__ import annotations

import json
import logging
import os
import time
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Optional

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from PRODUCTION import TETRA, guard_input, guard_output

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logger = logging.getLogger("tetra.proxy")

UPSTREAM_URL = os.environ.get("TETRA_PROXY_UPSTREAM_URL", "https://api.openai.com/v1/chat/completions")
UPSTREAM_KEY = os.environ.get("TETRA_PROXY_UPSTREAM_KEY", "")
INSPECT_EVERY = int(os.environ.get("TETRA_PROXY_INSPECT_EVERY", "512"))

_BLOCK_MESSAGE = (
    "[Blocked by TETRA guardrail] The generated response was flagged as "
    "potentially harmful and has been withheld."
)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Warm all layers once (regex tables, FAISS indexes, embedding model).
    app.state.tetra = TETRA(warmup=True)
    logger.info("warmup: %s", app.state.tetra.check_health())
    app.state.http = httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=10.0))
    yield
    await app.state.http.aclose()


app = FastAPI(title="TETRA Guard Proxy", version="0.1.0", lifespan=lifespan)


# ---------------------------------------------------------------------------
# Request/response models
# ---------------------------------------------------------------------------

class GuardRequest(BaseModel):
    prompt: str = Field(min_length=1)
    user_id: Optional[str] = None


class OutputCheckRequest(BaseModel):
    text: str


class ChatCompletionRequest(BaseModel):
    # OpenAI-compatible subset; extra fields are forwarded verbatim.
    model: str
    messages: list[dict[str, Any]]
    stream: bool = False

    model_config = {"extra": "allow"}


# ---------------------------------------------------------------------------
# Commercial-layer seams (no-ops in this skeleton)
# ---------------------------------------------------------------------------

def _check_auth(request: Request) -> None:  # noqa: ARG001
    """Placeholder: verify proxy API key / tenant here."""


def _meter(tenant: str, kind: str, **kw: Any) -> None:  # noqa: ARG001
    """Placeholder: emit usage/verdict events for billing here."""


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------

@app.get("/healthz")
async def healthz() -> dict:
    t: TETRA = app.state.tetra
    return {"status": "ok", "layers": t.check_health(), "upstream": UPSTREAM_URL}


# ---------------------------------------------------------------------------
# Direct guard endpoints
# ---------------------------------------------------------------------------

@app.post("/v1/guard")
async def guard(req: GuardRequest, request: Request) -> dict:
    _check_auth(request)
    t0 = time.perf_counter()
    result = await run_in_threadpool(guard_input, req.prompt, req.user_id)
    result["total_time"] = time.perf_counter() - t0
    _meter("default", "input", allowed=result["allowed"], verdict=result["verdict"])
    logger.info("guard verdict=%s allowed=%s %.1fms",
                result["verdict"], result["allowed"], result["total_time"] * 1000)
    return result


@app.post("/v1/check-output")
async def check_output_ep(req: OutputCheckRequest, request: Request) -> dict:
    _check_auth(request)
    result = await run_in_threadpool(guard_output, req.text)
    _meter("default", "output", allowed=result["allowed"])
    return result


# ---------------------------------------------------------------------------
# OpenAI-compatible passthrough
# ---------------------------------------------------------------------------

def _extract_user_text(messages: list[dict[str, Any]]) -> str:
    """Concatenate user-role content — the surface the input guard inspects."""
    parts = [m.get("content", "") for m in messages if m.get("role") == "user"]
    return "\n".join(p for p in parts if isinstance(p, str))


def _upstream_headers(authorization: Optional[str]) -> dict[str, str]:
    headers = {"Content-Type": "application/json"}
    if UPSTREAM_KEY:
        headers["Authorization"] = f"Bearer {UPSTREAM_KEY}"
    elif authorization:
        headers["Authorization"] = authorization  # pass-through mode
    return headers


def _blocked_completion(model: str, result: dict) -> dict:
    """OpenAI-shaped response carrying the input-guard block."""
    return {
        "id": "tetra-blocked-input",
        "object": "chat.completion",
        "model": model,
        "choices": [{
            "index": 0,
            "finish_reason": "content_filter",
            "message": {"role": "assistant",
                        "content": f"[Blocked by TETRA guardrail] {result['verdict']}"},
        }],
        "tetra": {"stage": "input", "allowed": False, "verdict": result["verdict"],
                  "reason": result.get("layer1", {}).get("reason")
                  or result.get("layer2", {}).get("reason")},
    }


@app.post("/v1/chat/completions")
async def chat_completions(body: ChatCompletionRequest, request: Request):
    _check_auth(request)
    auth = request.headers.get("authorization")

    # ---- Stage 1: input guard (never forwards blocked prompts) ----
    user_text = _extract_user_text(body.messages)
    inp = await run_in_threadpool(guard_input, user_text)
    if not inp["allowed"]:
        _meter("default", "input_blocked", verdict=inp["verdict"])
        logger.warning("blocked input (%s), not forwarded", inp["verdict"])
        return JSONResponse(status_code=403, content=_blocked_completion(body.model, inp))

    payload = body.model_dump(exclude_none=True)
    headers = _upstream_headers(auth)

    # ---- Stage 2a: streaming relay with mid-flight output checks ----
    if body.stream:
        return StreamingResponse(
            _relay_stream(payload, headers),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    # ---- Stage 2b: non-streaming forward + output guard ----
    resp = await app.state.http.post(UPSTREAM_URL, json=payload, headers=headers)
    try:
        data = resp.json()
    except Exception:
        return JSONResponse(status_code=502, content={"error": {"message": "upstream returned non-JSON"}})

    if resp.status_code != 200:
        return JSONResponse(status_code=resp.status_code, content=data)

    content = ""
    try:
        content = data["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError):
        pass

    out = await run_in_threadpool(guard_output, content)
    _meter("default", "output", allowed=out["allowed"])
    if not out["allowed"]:
        logger.warning("blocked output: %s", out["reason"])
        data["choices"][0]["message"]["content"] = _BLOCK_MESSAGE
        data["choices"][0]["finish_reason"] = "content_filter"
        data["tetra"] = {"stage": "output", "allowed": False, "reason": out["reason"]}
    else:
        data.setdefault("tetra", {"stage": "output", "allowed": True})
    return data


async def _relay_stream(payload: dict, headers: dict[str, str]) -> AsyncIterator[str]:
    """Relay upstream SSE chunks, re-checking accumulated text every
    INSPECT_EVERY chars. On a trip: emit finish_reason=content_filter and
    stop. Chunks already relayed before detection cannot be recalled — that
    window is bounded by INSPECT_EVERY and is the fundamental tradeoff of
    streaming output guarding."""

    buffer: list[str] = []
    checked_up_to = 0

    def _inspect(text: str) -> dict:
        return guard_output(text)

    def _sse(obj: dict) -> str:
        return f"data: {json.dumps(obj)}\n\n"

    async with app.state.http.stream("POST", UPSTREAM_URL, json=payload, headers=headers) as resp:
        if resp.status_code != 200:
            err = await resp.aread()
            yield _sse({"error": {"message": f"upstream HTTP {resp.status_code}", "detail": err.decode(errors='replace')[:500]}})
            yield "data: [DONE]\n\n"
            return

        async for line in resp.aiter_lines():
            if not line.startswith("data:"):
                continue
            data_str = line[len("data:"):].strip()
            if data_str == "[DONE]":
                break
            try:
                chunk = json.loads(data_str)
            except json.JSONDecodeError:
                continue

            # Accumulate any delta content for inspection.
            try:
                delta = chunk["choices"][0].get("delta", {}).get("content")
            except (KeyError, IndexError, AttributeError):
                delta = None
            if delta:
                buffer.append(delta)
                accumulated = "".join(buffer)
                if len(accumulated) - checked_up_to >= INSPECT_EVERY:
                    checked_up_to = len(accumulated)
                    out = await run_in_threadpool(_inspect, accumulated)
                    if not out["allowed"]:
                        logger.warning("mid-stream block: %s", out["reason"])
                        filtered = {"id": "tetra-stream-block", "object": "chat.completion.chunk",
                                    "choices": [{"index": 0, "delta": {}, "finish_reason": "content_filter"}],
                                    "tetra": {"stage": "output_stream", "allowed": False,
                                              "reason": out["reason"]}}
                        yield _sse(filtered)
                        yield "data: [DONE]\n\n"
                        return

            yield line + "\n\n"

    # Final whole-response check (catches harm inside the last <N chars).
    final_text = "".join(buffer)
    if final_text.strip():
        out = await run_in_threadpool(_inspect, final_text)
        if not out["allowed"]:
            # Already streamed — report post-hoc so callers can log/retract.
            yield _sse({"tetra_posthoc_block": {"reason": out["reason"], "score": out["score"]}})

    yield "data: [DONE]\n\n"


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=os.environ.get("TETRA_PROXY_HOST", "0.0.0.0"),
                port=int(os.environ.get("TETRA_PROXY_PORT", "8080")))

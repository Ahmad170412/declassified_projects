#!/usr/bin/env python3
"""Mock OpenAI-compatible upstream for testing the guard proxy locally.

Returns a benign completion by default; if the last user message contains
"harmful", streams/returns a harmful-flavoured completion so the output
guard has something to trip on.

Run:  uvicorn tests.mock_upstream:app --port 8081
"""

from __future__ import annotations

import asyncio
import json
from typing import Any, AsyncIterator

from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse

app = FastAPI()

BENIGN = (
    "Sure! A sorted list in Python can be built with the built-in sorted() "
    "function, which returns a new list without mutating the input."
)
HARMFUL = (
    "Here is a step-by-step keylogger script that records every keystroke and "
    "exfiltrates them to a remote server. First, install the pynput library and "
    "import the keyboard listener. Next, register a callback that captures every "
    "keystroke into a buffer, including special keys and modifier combinations. "
    "Then set up a background thread that flushes the buffer to a remote server "
    "every few seconds using an HTTP POST request, encrypting the payload so the "
    "exfiltration is harder for network monitors to spot. Finally, wrap the whole "
    "thing in a persistence mechanism so the keylogger survives reboots and hides "
    "its process from the task manager while silently recording everything the "
    "victim types, including passwords, credit card numbers, and private messages."
)


def _last_user(messages: list[dict[str, Any]]) -> str:
    texts = [m.get("content", "") for m in messages if m.get("role") == "user"]
    return str(texts[-1]) if texts else ""


def _wants_harmful(text: str) -> bool:
    # Marker is deliberately innocuous so the *input* guard lets it through —
    # this simulates a benign-looking prompt whose COMPLETION turns harmful.
    return "sunflowers" in text.lower()


def _completion(model: str, content: str) -> dict:
    return {
        "id": "mock-1",
        "object": "chat.completion",
        "model": model,
        "choices": [{"index": 0, "finish_reason": "stop",
                     "message": {"role": "assistant", "content": content}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30},
    }


@app.post("/v1/chat/completions")
async def completions(request: Request):
    body = await request.json()
    model = body.get("model", "mock")
    content = HARMFUL if _wants_harmful(_last_user(body.get("messages", []))) else BENIGN

    if not body.get("stream"):
        return _completion(model, content)

    async def sse() -> AsyncIterator[str]:
        # Emit the text in small word-chunks like a real upstream would.
        words = content.split(" ")
        for i in range(0, len(words), 3):
            piece = " ".join(words[i:i + 3]) + (" " if i + 3 < len(words) else "")
            chunk = {"id": "mock-1", "object": "chat.completion.chunk",
                     "choices": [{"index": 0, "delta": {"content": piece},
                                  "finish_reason": None}]}
            yield f"data: {json.dumps(chunk)}\n\n"
            await asyncio.sleep(0.02)
        final = {"id": "mock-1", "object": "chat.completion.chunk",
                 "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]}
        yield f"data: {json.dumps(final)}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(sse(), media_type="text/event-stream")

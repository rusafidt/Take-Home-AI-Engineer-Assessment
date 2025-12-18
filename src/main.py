from __future__ import annotations

import json
import time
from typing import Any, Dict

from fastapi import FastAPI
from pydantic import BaseModel, Field

from .agent import Agent
from .tools import build_tool_registry
from .schemas import QAResponse


app = FastAPI(title="Agentic QA Service", version="0.1.0")

# Build tools + agent once at startup (cheap and fast).
TOOLS = build_tool_registry()
AGENT = Agent(TOOLS, max_concurrency=3)


class QARequest(BaseModel):
    query: str = Field(..., min_length=1, description="User question")


def log_event(event: Dict[str, Any]) -> None:
    """
    Minimal observability: JSON logs to stdout.
    In real systems, you'd push to OpenTelemetry/Datadog/etc.
    """
    print(json.dumps(event, ensure_ascii=False))


@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok"}


@app.post("/qa", response_model=QAResponse)
async def qa(req: QARequest) -> QAResponse:
    start = time.perf_counter()

    log_event(
        {
            "event": "request_start",
            "path": "/qa",
            "query": req.query,
        }
    )

    try:
        resp = await AGENT.answer(req.query)

        elapsed_ms = int((time.perf_counter() - start) * 1000)
        log_event(
            {
                "event": "request_end",
                "path": "/qa",
                "ok": True,
                "latency_ms": elapsed_ms,
                "latency_breakdown_ms": resp.latency_ms.by_step,
                "sources_count": len(resp.sources),
                "tokens": resp.tokens.model_dump(),
            }
        )
        return resp

    except Exception as e:
        elapsed_ms = int((time.perf_counter() - start) * 1000)
        log_event(
            {
                "event": "request_end",
                "path": "/qa",
                "ok": False,
                "latency_ms": elapsed_ms,
                "error": str(e),
            }
        )
        # FastAPI will convert raised exceptions to 500 automatically if not handled.
        raise


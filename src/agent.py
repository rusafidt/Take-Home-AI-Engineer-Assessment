from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

import asyncio

from .schemas import (
    QAResponse,
    LatencyBreakdown,
    TokenBreakdown,
    Plan,
    ToolCall,
    Source,
)
from .tools import Tool, ToolError


@dataclass
class StepTimer:
    by_step_ms: Dict[str, int]

    def __init__(self) -> None:
        self.by_step_ms = {}

    def track(self, name: str):
        return _TimerContext(self.by_step_ms, name)


class _TimerContext:
    def __init__(self, store: Dict[str, int], name: str) -> None:
        self.store = store
        self.name = name
        self.start = 0.0

    def __enter__(self):
        self.start = time.perf_counter()
        return self

    def __exit__(self, exc_type, exc, tb):
        elapsed = (time.perf_counter() - self.start) * 1000
        self.store[self.name] = int(elapsed)


class Agent:
    """
    A small, production-minded agent:
      1) plan (decide tools)
      2) execute tools (parallel, with concurrency limit)
      3) synthesize grounded answer + citations
      4) return structured JSON with latency + token fields

    This intentionally favors predictability & debuggability over "clever" prompting.
    """

    def __init__(
        self,
        tools: Dict[str, Tool],
        *,
        max_concurrency: int = 3,
    ) -> None:
        self.tools = tools
        self.semaphore = asyncio.Semaphore(max_concurrency)

    # -----------------------------
    # Planning
    # -----------------------------

    def plan(self, user_query: str) -> Plan:
        """
        Human-first planner:
        - Uses simple heuristics that are explainable and stable.
        - Returns a Plan object (structured, JSON-serializable).

        If you later want, you can replace this with an LLM planner
        that outputs the same schema.
        """
        q = (user_query or "").strip()
        q_lower = q.lower()

        calls: List[ToolCall] = []
        rationale_parts: List[str] = []

        # Heuristic triggers
        weather_keywords = ["weather", "temperature", "forecast", "rain", "snow", "wind"]
        web_keywords = ["latest", "news", "today", "yesterday", "current", "who is", "what is", "when", "where"]

        wants_weather = any(k in q_lower for k in weather_keywords)
        wants_web = any(k in q_lower for k in web_keywords)

        # If the user asks for weather, we use weather tool.
        if wants_weather:
            location = _extract_location(q) or "London"
            calls.append(ToolCall(tool="weather", input={"location": location}))
            rationale_parts.append(f"Used weather tool because the query mentions weather/forecast; location='{location}'.")

        # If the user asks for “latest/current/news” or generally factual lookups, use web search.
        # Also use web when query is broad and likely needs fresh info.
        if wants_web or (not wants_weather):
            calls.append(ToolCall(tool="web_search", input={"query": q}))
            rationale_parts.append("Used web_search tool to gather grounded external context and citations.")

        rationale = " ".join(rationale_parts).strip()
        return Plan(calls=calls, rationale=rationale)

    # -----------------------------
    # Execution
    # -----------------------------

    async def _run_one_tool(self, call: ToolCall) -> Tuple[str, Any]:
        if call.tool not in self.tools:
            raise ToolError(f"Unknown tool: {call.tool}")

        tool = self.tools[call.tool]

        async with self.semaphore:
            result = await tool.run(call.input)
            return call.tool, result

    async def execute(self, plan: Plan) -> Dict[str, Any]:
        """
        Executes tools in parallel. Returns a dict of tool_name -> result.
        """
        tasks = [self._run_one_tool(call) for call in plan.calls]
        results: Dict[str, Any] = {}

        # gather with return_exceptions=True so one tool failing doesn't nuke the whole request
        gathered = await asyncio.gather(*tasks, return_exceptions=True)
        for item in gathered:
            if isinstance(item, Exception):
                # Record tool error in results rather than throwing immediately.
                # This keeps the service robust and allows a partial answer.
                key = f"tool_error_{len(results)+1}"
                results[key] = {"error": str(item)}
                continue

            tool_name, tool_result = item
            results[tool_name] = tool_result

        return results

    # -----------------------------
    # Synthesis
    # -----------------------------

    def synthesize(self, user_query: str, plan: Plan, tool_outputs: Dict[str, Any]) -> Tuple[str, List[Source]]:
        """
        Produces a grounded answer without needing a heavyweight LLM dependency.
        This is intentionally simple: it summarizes tool outputs and cites them.

        In a real system, you'd pass tool_outputs into an LLM for nicer language,
        but the structure here already enforces grounding.
        """
        sources: List[Source] = []

        # Collect sources from tool outputs (best-effort)
        for key, val in tool_outputs.items():
            if hasattr(val, "sources"):
                sources.extend(list(val.sources))

        # Make a concise, grounded narrative from available tool results
        parts: List[str] = []
        parts.append(f"Question: {user_query.strip()}")

        if "weather" in tool_outputs and hasattr(tool_outputs["weather"], "dict"):
            w = tool_outputs["weather"]
            parts.append(
                f"Weather ({w.location}): {w.temperature_c:.1f}°C, {w.condition}."
            )

        if "web_search" in tool_outputs and hasattr(tool_outputs["web_search"], "results"):
            ws = tool_outputs["web_search"]
            if ws.results:
                parts.append("Web search highlights:")
                for i, r in enumerate(ws.results[:3], start=1):
                    title = r.get("title") or "Result"
                    snippet = (r.get("snippet") or "").strip()
                    url = r.get("url") or ""
                    # keep it readable and not spammy
                    short_snip = snippet if len(snippet) <= 180 else snippet[:177] + "..."
                    parts.append(f"{i}. {title} — {short_snip} ({url})")
            else:
                parts.append("Web search returned no strong results from the API response.")

        # Include the planner rationale (short and human)
        if plan.rationale:
            parts.append(f"Tools used: {plan.rationale}")

        answer = "\n".join(parts).strip()

        # Deduplicate sources by url (human-friendly)
        dedup: Dict[str, Source] = {}
        for s in sources:
            dedup[str(s.url)] = s
        sources_clean = list(dedup.values())

        return answer, sources_clean

    # -----------------------------
    # End-to-end run
    # -----------------------------

    async def answer(self, user_query: str) -> QAResponse:
        timer = StepTimer()
        total_start = time.perf_counter()

        with timer.track("plan"):
            plan = self.plan(user_query)

        with timer.track("tools"):
            tool_outputs = await self.execute(plan)

        with timer.track("synthesize"):
            answer, sources = self.synthesize(user_query, plan, tool_outputs)

        total_ms = int((time.perf_counter() - total_start) * 1000)

        # Token accounting: for this minimal version, we are not calling an LLM,
        # so tokens are 0. (Still included to match the required output schema.)
        tokens = TokenBreakdown(prompt=0, completion=0)

        return QAResponse(
            answer=answer,
            sources=sources,
            latency_ms=LatencyBreakdown(total=total_ms, by_step=timer.by_step_ms),
            tokens=tokens,
        )


def _extract_location(query: str) -> str | None:
    q = query.lower()

    for marker in [" in ", " at "]:
        if marker in q:
            tail = query.split(marker.strip(), 1)[-1].strip()

            # Stop at conjunctions (e.g. "and", "&")
            lower_tail = tail.lower()
            for splitter in [" and ", " & "]:
                if splitter in lower_tail:
                    tail = tail[: lower_tail.index(splitter)].strip()
                    break

            # Stop at punctuation
            for stop in [".", "?", "!", ","]:
                if stop in tail:
                    tail = tail.split(stop, 1)[0].strip()

            if tail:
                return tail[:60]

    return None


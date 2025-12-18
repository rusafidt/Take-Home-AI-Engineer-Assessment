from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, HttpUrl


class Source(BaseModel):
    name: str
    url: HttpUrl


class LatencyBreakdown(BaseModel):
    total: int
    by_step: Dict[str, int] = Field(default_factory=dict)


class TokenBreakdown(BaseModel):
    prompt: int = 0
    completion: int = 0


class QAResponse(BaseModel):
    answer: str
    sources: List[Source] = Field(default_factory=list)
    latency_ms: LatencyBreakdown
    tokens: TokenBreakdown


# -------- Tool schemas --------

class ToolCall(BaseModel):
    tool: Literal["web_search", "weather"]
    input: Dict[str, Any] = Field(default_factory=dict)


class Plan(BaseModel):
    """Planner output: which tools to call, in what order, with what inputs."""
    calls: List[ToolCall] = Field(default_factory=list)
    rationale: str = ""  # short human explanation (not chain-of-thought)


class WebSearchResult(BaseModel):
    query: str
    results: List[Dict[str, Any]] = Field(default_factory=list)
    sources: List[Source] = Field(default_factory=list)


class WeatherResult(BaseModel):
    location: str
    temperature_c: float
    condition: str
    sources: List[Source] = Field(default_factory=list)

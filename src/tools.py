from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple

import httpx

from .schemas import Source, WebSearchResult, WeatherResult


# -----------------------------
# Simple in-memory TTL cache
# -----------------------------

@dataclass
class CacheEntry:
    value: Any
    expires_at: float


class TTLCache:
    def __init__(self, ttl_seconds: int = 60):
        self.ttl = ttl_seconds
        self._store: Dict[str, CacheEntry] = {}

    def get(self, key: str) -> Optional[Any]:
        entry = self._store.get(key)
        if not entry:
            return None
        if time.time() > entry.expires_at:
            self._store.pop(key, None)
            return None
        return entry.value

    def set(self, key: str, value: Any) -> None:
        self._store[key] = CacheEntry(value=value, expires_at=time.time() + self.ttl)


# -----------------------------
# Tool registry + base
# -----------------------------

class ToolError(RuntimeError):
    pass


class Tool:
    name: str

    async def run(self, tool_input: Dict[str, Any]) -> Any:
        raise NotImplementedError


# -----------------------------
# Web Search Tool (DuckDuckGo)
# -----------------------------

class DuckDuckGoSearchTool(Tool):
    name = "web_search"

    def __init__(
        self,
        *,
        timeout_s: float = 8.0,
        retries: int = 2,
        cache_ttl_s: int = 120,
    ):
        self.timeout_s = timeout_s
        self.retries = retries
        self.cache = TTLCache(ttl_seconds=cache_ttl_s)

    async def run(self, tool_input: Dict[str, Any]) -> WebSearchResult:
        query = (tool_input.get("query") or "").strip()
        if not query:
            raise ToolError("web_search requires non-empty 'query'.")

        cache_key = f"ddg:{query.lower()}"
        cached = self.cache.get(cache_key)
        if cached:
            return cached

        url = "https://api.duckduckgo.com/"
        params = {"q": query, "format": "json", "no_html": "1"}

        last_err: Optional[Exception] = None
        for attempt in range(self.retries + 1):
            try:
                async with httpx.AsyncClient(timeout=self.timeout_s) as client:
                    resp = await client.get(url, params=params)
                    resp.raise_for_status()
                    data = resp.json()

                # DuckDuckGo Instant Answer API can be sparse.
                # We'll pull a few useful fields + related topics.
                results = []

                abstract = (data.get("AbstractText") or "").strip()
                abstract_url = (data.get("AbstractURL") or "").strip()
                heading = (data.get("Heading") or "").strip()
                if abstract and abstract_url:
                    results.append(
                        {
                            "title": heading or "DuckDuckGo Abstract",
                            "snippet": abstract,
                            "url": abstract_url,
                        }
                    )

                related = data.get("RelatedTopics") or []
                # RelatedTopics can be nested (topics and subtopics)
                def _flatten(items):
                    for item in items:
                        if "Topics" in item and isinstance(item["Topics"], list):
                            yield from _flatten(item["Topics"])
                        else:
                            yield item

                for item in _flatten(related):
                    text = (item.get("Text") or "").strip()
                    first_url = (item.get("FirstURL") or "").strip()
                    if text and first_url:
                        results.append({"title": text[:80], "snippet": text, "url": first_url})
                    if len(results) >= 5:
                        break

                sources = []
                for r in results:
                    try:
                        sources.append(Source(name=r["title"], url=r["url"]))
                    except Exception:
                        # If URL is malformed, skip it rather than failing the whole tool.
                        continue
                
                if not sources:
                    sources = [Source(name="DuckDuckGo Instant Answer API (no direct results)",
                                      url=f"https://api.duckduckgo.com/?q={query}&format=json&no_html=1")]

                out = WebSearchResult(query=query, results=results, sources=sources)
                self.cache.set(cache_key, out)
                return out

            except Exception as e:
                last_err = e
                # small backoff
                await _sleep_ms(250 * (attempt + 1))

        raise ToolError(f"web_search failed after retries: {last_err}")


async def _sleep_ms(ms: int) -> None:
    # tiny async sleep helper to avoid importing asyncio everywhere
    import asyncio
    await asyncio.sleep(ms / 1000.0)


# -----------------------------
# Dummy Weather Tool
# -----------------------------

class DummyWeatherTool(Tool):
    name = "weather"

    def __init__(self, cache_ttl_s: int = 60):
        self.cache = TTLCache(ttl_seconds=cache_ttl_s)

    async def run(self, tool_input: Dict[str, Any]) -> WeatherResult:
        location = (tool_input.get("location") or "London").strip()

        cache_key = f"weather:{location.lower()}"
        cached = self.cache.get(cache_key)
        if cached:
            return cached

        # Dummy data (stable, predictable, good for assessment)
        # In a real system this would call a weather API.
        sample = WeatherResult(
            location=location,
            temperature_c=12.0,
            condition="Cloudy",
            sources=[
                Source(
                    name="DummyWeatherTool (synthetic data)",
                    url="https://example.com/dummy-weather",
                )
            ],
        )
        self.cache.set(cache_key, sample)
        return sample


# -----------------------------
# Tool registry helper
# -----------------------------

def build_tool_registry() -> Dict[str, Tool]:
    tools: Dict[str, Tool] = {
        "web_search": DuckDuckGoSearchTool(),
        "weather": DummyWeatherTool(),
    }
    return tools

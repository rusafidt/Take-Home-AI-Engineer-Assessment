import pytest

from src.agent import Agent
from src.schemas import Source


class FakeWebSearchTool:
    name = "web_search"

    async def run(self, tool_input):
        q = tool_input.get("query", "")
        return type(
            "WebSearchResultLike",
            (),
            {
                "query": q,
                "results": [],
                "sources": [
                    Source(
                        name="DuckDuckGo Instant Answer API (no direct results)",
                        url=f"https://api.duckduckgo.com/?q={q}&format=json&no_html=1",
                    )
                ],
            },
        )()


class FakeWeatherTool:
    name = "weather"

    async def run(self, tool_input):
        loc = tool_input.get("location", "London")
        return type(
            "WeatherResultLike",
            (),
            {
                "location": loc,
                "temperature_c": 12.0,
                "condition": "Cloudy",
                "sources": [
                    Source(
                        name="DummyWeatherTool (synthetic data)",
                        url="https://example.com/dummy-weather",
                    )
                ],
            },
        )()


@pytest.mark.asyncio
async def test_agent_returns_structured_response_and_sources():
    tools = {
        "web_search": FakeWebSearchTool(),
        "weather": FakeWeatherTool(),
    }
    agent = Agent(tools, max_concurrency=2)

    resp = await agent.answer("Explain machine learning")

    assert isinstance(resp.answer, str)
    assert len(resp.answer) > 0
    assert isinstance(resp.sources, list)
    assert len(resp.sources) >= 1  # critical: cited answers
    assert resp.latency_ms.total >= 1
    assert "tools" in resp.latency_ms.by_step
    assert resp.tokens.prompt == 0
    assert resp.tokens.completion == 0


@pytest.mark.asyncio
async def test_mixed_query_calls_weather_and_web_search():
    tools = {
        "web_search": FakeWebSearchTool(),
        "weather": FakeWeatherTool(),
    }
    agent = Agent(tools, max_concurrency=2)

    resp = await agent.answer("What's the weather in Birmingham and what is Python?")

    # Should include weather line (shows location parsing + tool usage)
    assert "Weather (Birmingham)" in resp.answer
    # Should still include at least one web citation
    assert any("duckduckgo.com" in str(s.url) for s in resp.sources)

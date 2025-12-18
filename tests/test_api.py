from fastapi.testclient import TestClient

import src.main as main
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


def test_post_qa_returns_required_schema(monkeypatch):
    # Patch the global AGENT in src.main so tests never hit the network
    fake_agent = Agent(
        tools={"web_search": FakeWebSearchTool(), "weather": FakeWeatherTool()},
        max_concurrency=2,
    )
    monkeypatch.setattr(main, "AGENT", fake_agent)

    client = TestClient(main.app)

    r = client.post("/qa", json={"query": "Explain machine learning"})
    assert r.status_code == 200

    data = r.json()
    assert "answer" in data
    assert "sources" in data
    assert "latency_ms" in data
    assert "tokens" in data

    assert isinstance(data["sources"], list)
    assert len(data["sources"]) >= 1  # critical per rubric

    assert "total" in data["latency_ms"]
    assert "by_step" in data["latency_ms"]
    assert "prompt" in data["tokens"]
    assert "completion" in data["tokens"]

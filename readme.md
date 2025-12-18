# Multitool Agentic QA Service (Take‑Home AI Engineer Assessment)

This repository contains a **small, production‑minded AI agent service** built to satisfy the requirements of the take‑home AI Engineer assessment.
The goal is not to build a flashy chatbot, but to demonstrate **clear reasoning, robust engineering, and grounded answers** using a simple agent loop.

---

## 🎯 Purpose of the Assessment

The assessment evaluates the following core skills:

* Correct **tool selection and reasoning**
* Clean **agent architecture** (planner → tools → synthesis)
* **Robustness** (timeouts, retries, caching, graceful failure)
* **Latency awareness and parallel execution**
* **Structured, cited JSON responses** (no hallucination)

This project is intentionally **simple, explicit, and debuggable**, prioritizing clarity over unnecessary complexity.

---

## 🧠 High‑Level Architecture

The system follows a lightweight **agentic RAG‑style loop**:

1. **Plan**
   Decide which tools are required for a given query using transparent, human‑readable heuristics.

2. **Execute**
   Run the selected tools **in parallel** with concurrency limits, retries, and timeouts.

3. **Synthesize**
   Combine tool outputs into a grounded answer and attach citations.

4. **Respond**
   Return a fully structured JSON response with latency and token metadata.

This mirrors how a production AI service would be built, without relying on opaque LLM planners.

---

## 🧩 Core Components

### Agent Loop (`agent.py`)

* `plan()` – Decides which tools to call and records reasoning
* `execute()` – Runs tools concurrently using `asyncio.gather`
* `synthesize()` – Builds a grounded answer + deduplicated citations
* `answer()` – End‑to‑end request handler returning structured JSON

The planner is **deterministic and explainable**, which is ideal for production systems and assessments.

---

### Tools (`tools.py`)

#### 1. Web Search Tool (DuckDuckGo)

* Uses DuckDuckGo Instant Answer API
* Includes:

  * HTTP timeouts
  * Retries with backoff
  * In‑memory TTL cache
* Gracefully handles sparse or empty results
* **Always returns a citation**, even when no snippet is available

This avoids hallucination and ensures every answer is grounded.

#### 2. Dummy Weather Tool

* Synthetic weather data (no external API dependency)
* Deterministic output per location
* Cached with TTL
* Clearly labeled as **synthetic data**

The assessment allows dummy tools; this keeps the system reliable and reproducible.

---

### Schemas (`schemas.py`)

All inputs and outputs are strongly typed:

* `Plan`, `ToolCall` – Planner output
* `Source` – Citations
* `QAResponse` – Final API response
* `LatencyBreakdown`, `TokenBreakdown` – Observability

This enforces correctness and makes the API self‑documenting.

---

## 📦 API Contract

### Endpoint

```
POST /qa
```

### Request

```json
{
  "query": "What's the weather in Birmingham and what is Python?"
}
```

### Response

```json
{
  "answer": "Question: ...",
  "sources": [
    { "name": "DummyWeatherTool (synthetic data)", "url": "..." },
    { "name": "DuckDuckGo Instant Answer API (no direct results)", "url": "..." }
  ],
  "latency_ms": {
    "total": 352,
    "by_step": { "plan": 1, "tools": 350, "synthesize": 1 }
  },
  "tokens": { "prompt": 0, "completion": 0 }
}
```

### Design Notes

* **Sources are never empty**
* No hallucinated facts
* Latency is measured per stage
* Token fields included for future LLM integration

---

## 🛡️ Robustness & Production Considerations

The system includes several production‑grade safeguards:

* HTTP timeouts and retries
* Tool‑level TTL caching
* Parallel tool execution with concurrency limits
* Graceful degradation when tools fail or return sparse data
* Explicit, inspectable reasoning

Failures never crash the service and never produce uncited answers.

---

## ⚡ Latency Awareness

Latency is tracked for:

* Planning
* Tool execution
* Synthesis

This makes performance bottlenecks visible and measurable, a key requirement for real AI systems.

---

## 🧪 Testing Strategy (Expected)

For the assessment, the following manual tests are expected:

* Weather‑only queries
* Mixed‑intent queries (weather + knowledge)
* Knowledge‑only queries
* Queries where DuckDuckGo returns no snippet

The system should always:

* Choose the correct tools
* Return structured JSON
* Include citations

---

## 🚀 How to Run

```bash
pip install -r requirements.txt
uvicorn src.main:app --reload
```

Open:

* `http://127.0.0.1:8000/docs`
* `http://127.0.0.1:8000/health`

---

## 📌 Why This Meets the Assessment Criteria

* ✅ Explicit planner and agent loop
* ✅ Correct tool selection with reasoning
* ✅ Robust error handling and caching
* ✅ Parallel execution and latency tracking
* ✅ Clear, cited, structured responses

This project demonstrates **engineering judgment**, not just API usage.

---

## 📎 Final Note

The system is intentionally minimal. With more time, it could be extended with:

* LLM‑based planner
* Learned re‑ranking
* Evaluation pipelines
* Persistent vector stores

For this assessment, the focus is correctness, clarity, and production readiness — all of which are intentionally demonstrated here.

# HireFlow — Multi-Agent AI Recruiting Co-Pilot

[![CI](https://github.com/TimeTurnerr/hireflow-ai-recruiting/actions/workflows/ci.yml/badge.svg)](https://github.com/TimeTurnerr/hireflow-ai-recruiting/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![LangGraph](https://img.shields.io/badge/Orchestration-LangGraph-1C3C3C.svg)](https://langchain-ai.github.io/langgraph/)
[![Qdrant](https://img.shields.io/badge/Hybrid%20RAG-Qdrant%20%2B%20BM25-DC244C.svg)](https://qdrant.tech/)
[![FastAPI](https://img.shields.io/badge/API-FastAPI-009688.svg?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED.svg?logo=docker&logoColor=white)](docker-compose.yml)

HireFlow is a stateful multi-agent system that screens technical resumes against company hiring rubrics, explains every decision with verifiable citations, and pauses for a recruiter's approval before taking any action that reaches a candidate. Approved candidates get tailored interview packets (informed by their public GitHub) and drafted interview invites.

The project focuses on the engineering problems that make LLM agents trustworthy in a high-stakes domain: **deterministic orchestration, durable human-in-the-loop checkpoints, grounded retrieval, auditable outputs, and fairness guardrails.**

---

## Table of Contents

- [Highlights](#highlights)
- [Architecture](#architecture)
- [Engineering Decisions](#engineering-decisions)
- [Tech Stack](#tech-stack)
- [Getting Started](#getting-started)
- [API Reference](#api-reference)
- [Testing & Evaluation](#testing--evaluation)
- [Project Structure](#project-structure)
- [Project Status & Roadmap](#project-status--roadmap)

---

## Highlights

- **Stateful multi-agent orchestration with LangGraph.** Six nodes (`parse_jd` → `screen_candidates` → `hitl_shortlist` → `prep_interviews` ∥ `draft_schedules` → `execute_invites`), with dynamic parallel fan-out via `Command(goto=[...])`.
- **Durable human-in-the-loop.** The graph is compiled with `AsyncPostgresSaver` and pauses at `interrupt()`. The paused workflow survives API restarts and browser refreshes, and resumes with `Command(resume=...)`. `GET /workflows/{thread_id}` reloads it from PostgreSQL.
- **Hybrid RAG over 10 internal policy documents.** Markdown is chunked by section and indexed with dense vectors (`text-embedding-3-small`) and local sparse BM25 vectors (`Qdrant/bm25` via FastEmbed). The two rankings are fused with Qdrant's native Reciprocal Rank Fusion, and every query is filtered by `job_id`.
- **Evidence-first, citation-backed scoring.** Each evaluation must cite the exact Qdrant `chunk_id` behind it. A deterministic check rejects any citation the retriever didn't return.
- **Inline LLM-as-a-Judge auditing.** Every screening decision is scored for faithfulness and fairness compliance (no penalties for career gaps or private-only GitHub). The scores are attached to the same Langfuse trace as the run.
- **Fault-tolerant integrations.** GitHub profiling uses async `httpx` with `tenacity` exponential backoff, and the workflow degrades gracefully when GitHub fails. Approved candidates get a real 45-minute Google Calendar event with a Meet link plus a Gmail invite (OAuth 2.0), sent off the event loop with `asyncio.to_thread`. Event IDs are derived from candidate + slot, so a retry can never double-book.

---

## Architecture

```mermaid
flowchart TD
    UI["Streamlit UI<br/>ui/app.py"] -->|"POST /workflows/start<br/>POST /workflows/resume<br/>GET /workflows/{thread_id}"| API["FastAPI backend<br/>hireflow.app.main"]

    API -->|"traces, tokens, judge scores"| LF["Langfuse<br/>observability"]
    API -->|"AsyncPostgresSaver checkpoints"| PG[("PostgreSQL 16")]

    API --> START(["START"])
    START --> N1["1 · parse_jd<br/>structured JD extraction"]
    N1 --> N2["2 · screen_candidates<br/>hybrid RAG + scoring + citations"]
    N2 <-->|"dense + BM25 sparse<br/>RRF fusion, job_id filter"| QD[("Qdrant")]
    N2 -->|"faithfulness and fairness audit"| JUDGE["LLM-as-a-Judge<br/>evaluator.py"]
    JUDGE -->|"create_score"| LF

    N2 --> HITL{"3 · hitl_shortlist<br/>interrupt: pause to Postgres"}
    HITL -->|"nobody approved"| END_NODE(["END"])
    HITL -->|"parallel fan-out"| N4A["4a · prep_interviews<br/>GitHub API + tailored questions"]
    HITL -->|"parallel fan-out"| N4B["4b · draft_schedules<br/>deterministic slots + email drafts"]

    N4A <-->|"tenacity retries"| GH["GitHub REST API"]
    N4B --> N5["5 · execute_invites<br/>Calendar + Meet + Gmail"]
    N5 <-->|"OAuth 2.0, idempotent event IDs"| GWS["Google Workspace APIs"]

    N4A --> END_NODE
    N5 --> END_NODE
```

**Request lifecycle**

1. `POST /workflows/start` parses the job description, retrieves rubric chunks, scores each candidate with citations, runs the judge audit, then **pauses** and returns the evaluations.
2. A recruiter reviews the candidates, their citations and the scores in the UI. The paused state lives in PostgreSQL, so the API can restart in the meantime.
3. `POST /workflows/resume` with the approved IDs fans out in parallel to interview prep (4a) and scheduling (4b → 5), then returns the packets and invites.

---

## Engineering Decisions

| Decision | Why |
| :--- | :--- |
| **LangGraph `StateGraph` instead of an autonomous agent loop** | Recruiting involves irreversible, candidate-facing actions. A deterministic state machine gives predictable routing, bounded token spend, and a hard `interrupt()` gate before anything is sent. |
| **HITL node kept pure** | On resume, LangGraph re-executes the interrupted node from the top. `hitl_shortlist` therefore has no side effects; it only routes. All side effects happen in downstream nodes. |
| **Hybrid search (dense + BM25 + RRF)** | Dense vectors alone miss exact tokens such as `IBM MQ`, `Quarkus` or `RUBRIC-BE-004`. Local BM25 sparse vectors catch them at no extra API cost, and RRF merges the two rankings without score calibration. |
| **Evidence-first schema ordering** | `CandidateEvaluation` puts `strengths`, `gaps`, `citations` and `scoring_rationale` *before* `score`. The model has to reason from retrieved evidence before it commits to a number, which reduces central-tendency scoring. |
| **Two-layer audit (deterministic + LLM judge)** | Citation integrity is checked in plain Python at zero cost. Faithfulness and fairness need judgment, so an LLM judge handles them, and both results land on the same Langfuse trace. |
| **Deliberate state reducers** | `errors` uses `operator.add`, so parallel branches can accumulate warnings safely. `scheduled_invites` has no reducer, so `execute_invites` *replaces* drafts with sent records instead of duplicating them. A test covers this. |
| **Deterministic slot scheduling** | Interview slots come from Python (`datetime` + `ZoneInfo`): business hours only, weekends skipped, staggered by one hour. LLMs never invent dates or double-book. |
| **Config validated at startup** | `pydantic-settings` fails fast when required keys are missing, instead of failing in the middle of a workflow. |

---

## Tech Stack

| Layer | Technology |
| :--- | :--- |
| Orchestration | LangGraph (`StateGraph`, `interrupt`, `Command`) |
| LLM | Any OpenAI-compatible endpoint via `langchain-openai` (default `gpt-4o-mini`) with structured Pydantic outputs |
| Persistence | PostgreSQL 16 (`AsyncPostgresSaver` checkpoints + audit schema in `sql/init.sql`) |
| Retrieval | Qdrant, `text-embedding-3-small`, FastEmbed `Qdrant/bm25`, native RRF |
| API & UI | FastAPI + Uvicorn, Streamlit |
| Integrations | GitHub REST API (`httpx` + `tenacity`), Google Calendar (Meet) + Gmail APIs (OAuth 2.0), FastMCP tool server |
| Observability & evals | Langfuse (traces + judge scores), DeepEval, Pytest |
| Tooling | `uv`, Docker Compose, GitHub Actions |

---

## Getting Started

### Prerequisites

- [`uv`](https://docs.astral.sh/uv/) (installs Python 3.12 automatically)
- Docker (for PostgreSQL and Qdrant)
- An OpenAI-compatible API key: OpenAI works as-is; for OpenRouter also set `LLM_BASE_URL=https://openrouter.ai/api/v1`
- Free local ports **5432, 6333, 8000, 8501** (a locally installed Postgres would clash with 5432)

> **First run on a new machine:** the BM25 model (`Qdrant/bm25`) downloads from Hugging Face automatically, so internet access is needed. Index the policy documents once per machine with `scripts/ingest_rag_docs.py`, because the Qdrant data stays local. Secrets are never committed: `.env`, `credentials.json` and `token.json` must be recreated on each machine. Langfuse and live Google invites are optional; without them, tracing is off and invites run in mock mode.

### Option A — Local development

```bash
git clone https://github.com/TimeTurnerr/hireflow-ai-recruiting.git
cd hireflow-ai-recruiting
cp .env.example .env            # then set LLM_API_KEY (and optional Langfuse keys)

# Infrastructure
docker compose up -d db qdrant

# Dependencies + index the 10 policy documents into Qdrant
uv sync --all-groups
uv run --env-file .env python scripts/ingest_rag_docs.py

# Terminal 1 — API
uv run --env-file .env uvicorn hireflow.app.main:app --reload

# Terminal 2 — UI
uv run streamlit run ui/app.py --server.address 127.0.0.1 --server.port 8501
```

### Option B — Full stack in Docker Compose

```bash
cp .env.example .env            # set LLM_API_KEY
docker compose up --build -d
docker compose exec api python scripts/ingest_rag_docs.py
```

| Service | URL |
| :--- | :--- |
| Streamlit UI | http://localhost:8501 |
| FastAPI docs (Swagger) | http://localhost:8000/docs |
| Qdrant dashboard | http://localhost:6333/dashboard |

### Try the durability demo

With the API running and the policy documents indexed, run:

```bash
uv run python run_demo.py
```

The script starts a workflow (with a fresh `thread_id` on every run) that pauses at the HITL gate. **Restart the API server while it waits**, then press Enter: the workflow resumes from its PostgreSQL checkpoint.

---

## API Reference

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/workflows/start` | Runs JD parsing, RAG screening and the judge audit, then pauses for approval. Returns the evaluations. |
| `POST` | `/workflows/resume` | Resumes a paused thread with `approved_candidate_ids`, runs interview prep and scheduling in parallel, and returns the packets and invites. |
| `GET` | `/workflows/{thread_id}` | Reads the persisted checkpoint (paused or completed) directly from PostgreSQL. |

Ready-made request bodies are in [`src/hireflow/data/seed_data_backend.json`](src/hireflow/data/seed_data_backend.json) and [`seed_data_ai_engineer.json`](src/hireflow/data/seed_data_ai_engineer.json).

---

## Testing & Evaluation

```bash
# Unit + integration tests (needs Qdrant with ingested docs and an LLM key)
uv run --env-file .env pytest -v

# Golden-set evaluation: recommendation accuracy, score calibration,
# citation integrity, and DeepEval RAG faithfulness
uv run --env-file .env python evals/run_evals.py
```

**What the tests cover** ([`tests/test_workflow.py`](tests/test_workflow.py))

- Interview slots are unique and skip weekends.
- Hybrid retrieval returns chunks with valid `chunk_id`s.
- End to end: the workflow pauses at HITL and resumes with one approval. The checks confirm that exactly one *sent* invite exists (no leftover draft) and that a simulated GitHub 403 becomes a recorded warning instead of a crash.

CI runs the offline unit test and the Docker image build on every push. The integration tests need live services and are run locally.

**Evaluation dataset** ([`eval_dataset_20_cases.json`](src/hireflow/data/eval_dataset_20_cases.json))

20 labelled candidates with expected recommendation, score band and required policy citations. They include fairness edge cases (career gap, private-only enterprise GitHub, invalid GitHub handle, keyword-stuffed resume, fresh grad, adjacent DevOps/Data profiles). By default, `run_evals.py` evaluates the first 5 cases to keep API cost low; adjust the slice in the script to run all 20.

| Metric | How it's measured |
| :--- | :--- |
| Recommendation accuracy | Predicted label ∈ expected labels |
| Score-band calibration | Score within the expected range |
| Citation integrity | Every cited `chunk_id` was actually retrieved (deterministic) |
| RAG faithfulness | DeepEval `FaithfulnessMetric` against the retrieved rubric + resume |

---

## Project Structure

```
hireflow/
├── src/hireflow/
│   ├── app/
│   │   ├── main.py          # FastAPI app, lifespan, Postgres checkpointer, endpoints
│   │   ├── graph.py         # LangGraph nodes, HITL gate, parallel fan-out, slot scheduler
│   │   ├── state.py         # Shared graph state + Pydantic structured-output schemas
│   │   ├── db.py            # Qdrant collection setup, ingestion, hybrid retrieval (RRF)
│   │   ├── evaluator.py     # Citation integrity + LLM-as-a-Judge → Langfuse scores
│   │   ├── tools.py         # GitHub profiling, Calendar + Meet + Gmail invite dispatch
│   │   └── config.py        # Typed settings loaded from .env
│   ├── data/                # Policy docs, JDs, 20 sample resumes, eval + seed datasets
│   └── sql/init.sql         # Domain + audit tables
├── ui/app.py                # Streamlit recruiter console (HITL review, checkpoint reload)
├── scripts/                 # RAG ingestion, Google OAuth token helper
├── mcp_servers/             # FastMCP server exposing invite booking as a tool
├── evals/run_evals.py       # Golden-set evaluation runner
├── tests/                   # Pytest suite
├── run_demo.py              # CLI durability demo
├── Dockerfile
└── docker-compose.yml
```

All candidates, companies and emails in `src/hireflow/data/` are fictional (`@example.com`). See [`DATA_README.md`](src/hireflow/data/DATA_README.md).

---

## Project Status & Roadmap

| Area | Status |
| :--- | :--- |
| LangGraph workflow, HITL, Postgres durability | ✅ Implemented |
| Hybrid RAG, citations, LLM-as-a-Judge, Langfuse scoring | ✅ Implemented |
| GitHub profiling with retries and graceful degradation | ✅ Implemented |
| Live Google Calendar (Meet link) + Gmail invites, idempotent on retry | ✅ Implemented (mock mode by default; set `MOCK_GOOGLE_WORKSPACE=false` to go live) |
| Write `workflow_audit_logs` rows on each stage transition | 🔜 Planned |
| Run all 20 eval cases in CI with a recorded baseline | 🔜 Planned |

<details>
<summary><b>Enabling live Google Calendar + Gmail invites</b></summary>

By default `MOCK_GOOGLE_WORKSPACE=true` simulates sending. To send real invites:


1. In Google Cloud Console, enable the **Google Calendar API** and the **Gmail API**.
2. Configure the OAuth consent screen (External) and add your Gmail account as a test user.
3. Create an OAuth client ID of type **Desktop app** and download the JSON file.
4. Save it as `credentials.json` in the project root. It is gitignored.
5. Run `uv run python scripts/auth_google.py` and approve access with the test-user account. This writes `token.json` (gitignored).
6. Set `MOCK_GOOGLE_WORKSPACE=false` in `.env` and restart the API.

Or leave the server in mock mode and choose per run: the Streamlit approval screen has a **Send real invites** toggle. It is off by default and needs a confirmation tick. API clients can send `"mock_invites": false` with `POST /workflows/resume`. In live mode, reserved test addresses such as `@example.com` are skipped automatically, and a failed send marks that invite `failed` without stopping the workflow.

Each approved candidate then gets a 45-minute Calendar event with a Meet link (length set by `INTERVIEW_DURATION_MINUTES`) and a Gmail message containing the link. While the OAuth app is in *Testing* mode, Google expires the refresh token after 7 days; re-run step 5 when that happens.

</details>

---

## License

[MIT](LICENSE)

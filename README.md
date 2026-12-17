# HireFlow — Autonomous Multi-Agent Recruiting Co-Pilot

[![Python 3.12](https://img.shields.io/badge/Python-3.12-blue.svg)](https://www.python.org/)
[![LangGraph](https://img.shields.io/badge/Orchestration-LangGraph-orange.svg)](https://langchain-ai.github.io/langgraph/)
[![Qdrant](https://img.shields.io/badge/Hybrid%20RAG-Qdrant%20%2B%20BM25-red.svg)](https://qdrant.tech/)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688.svg)](https://fastapi.tiangolo.com/)
[![Docker](https://img.shields.io/badge/Deployment-Docker%20Compose-2496ED.svg)](https://www.docker.com/)

**HireFlow** is a production-grade, multi-agent AI recruiting platform that automates technical resume screening, GitHub portfolio analysis, and interview scheduling while keeping human recruiters in control of high-stakes hiring decisions via durable Human-in-the-Loop (HITL) checkpoints[span_2](start_span)[span_2](end_span).

---

## Key Capabilities

- **Stateful Multi-Agent Orchestration (LangGraph):** 5 specialized nodes (`parse_jd`, `screen_candidates`, `prep_interviews`, `draft_schedules`, `execute_invites`) with dynamic parallel fan-out via `Command(goto=[...])`[span_3](start_span)[span_3](end_span)[span_4](start_span)[span_4](end_span).
- **Crash-Resilient Durability & HITL:** Compiled with `AsyncPostgresSaver` and `interrupt()` / `Command(resume=...)`[span_5](start_span)[span_5](end_span). Workflows pause safely to PostgreSQL and survive server restarts or browser refreshes via `GET /workflows/{thread_id}` checkpoint recovery[span_6](start_span)[span_6](end_span)[span_7](start_span)[span_7](end_span).
- **Production Hybrid RAG (Qdrant):** Section-aware Markdown chunking over 10 internal hiring rubrics and compliance policies, combining dense semantic vectors (`text-embedding-3-small`) with local sparse BM25 vectors (`Qdrant/bm25`) fused via native Reciprocal Rank Fusion (`Fusion.RRF`) and strict `job_id` metadata filtering[span_8](start_span)[span_8](end_span)[span_9](start_span)[span_9](end_span)[span_10](start_span)[span_10](end_span).
- **Automated Auditing & Observability (Langfuse + DeepEval):** Every screening decision undergoes a zero-cost deterministic `chunk_id` citation integrity check plus an inline **LLM-as-a-Judge** audit for faithfulness and anti-bias compliance (`COMPLIANCE-002`), logged directly to Langfuse traces alongside a 20-case DeepEval benchmark[span_11](start_span)[span_11](end_span)[span_12](start_span)[span_12](end_span)[span_13](start_span)[span_13](end_span).
- **Fault-Tolerant External Integrations:** Async GitHub REST API profiling (`httpx` + `tenacity` exponential backoff) and non-blocking Google Calendar (with Meet link) + Gmail dispatch (`asyncio.to_thread`)[span_14](start_span)[span_14](end_span)[span_15](start_span)[span_15](end_span).

---

## System Architecture

```mermaid
flowchart TD
    UI[Streamlit UI<br/>ui/app.py] -->|POST /workflows/start<br/>POST /workflows/resume<br/>GET /workflows/thread_id| API[FastAPI Backend<br/>hireflow.app.main]

    API -->|Traces, Latency, Tokens<br/>& Judge Scores| LF[Langfuse Cloud<br/>Observability]
    API -->|AsyncPostgresSaver<br/>Durable Checkpoints| PG[(PostgreSQL 16)]

    API --> START([START])
    START --> N1[Node 1: parse_jd<br/>Structured JD Extraction]
    N1 --> N2[Node 2: screen_candidates<br/>Hybrid RAG + Scoring + Citations]
    N2 <-->|Dense + BM25 Sparse<br/>Native RRF + job_id Filter| QD[(Qdrant Vector DB)]
    N2 -->|Inline Audit<br/>Faithfulness & Fairness| JUDGE[LLM-as-a-Judge<br/>evaluator.py]
    JUDGE -->|create_score| LF

    N2 --> HITL{Node 3: hitl_shortlist<br/>interrupt() -> PAUSE TO POSTGRES}
    HITL -->|No candidates approved| END_NODE([END])
    HITL -->|Command goto parallel fan-out| N4A[Node 4a: prep_interviews<br/>GitHub API + Technical Questions]
    HITL -->|Command goto parallel fan-out| N4B[Node 4b: draft_schedules<br/>Dynamic Weekday Slots + Email Drafts]

    N4A <-->|tenacity retries| GH[GitHub REST API]
    N4B --> N5[Node 5: execute_invites<br/>Google Calendar + Meet + Gmail]
    N5 <-->|asyncio.to_thread| GWS[Google Workspace APIs]

    N4A --> END_NODE
    N5 --> END_NODE
```

---

## Key Engineering Decisions

| Design Choice | Problem Solved |
| :--- | :--- |
| **LangGraph `StateGraph` over autonomous loops** | Recruiting involves irreversible external actions (emailing candidates)[span_16](start_span)[span_16](end_span). A deterministic state machine guarantees predictable routing, bounded token spend, and crash-safe `interrupt()` gates[span_17](start_span)[span_17](end_span). |
| **Qdrant Hybrid Search (Dense + BM25 + RRF)** | Pure vector search misses exact acronyms and policy tags (`IBM MQ`, `Quarkus`, `RUBRIC-BE-004`)[span_18](start_span)[span_18](end_span). Combining dense embeddings with local `Qdrant/bm25` sparse vectors via RRF captures both semantic meaning and exact keywords at zero extra API cost[span_19](start_span)[span_19](end_span). |
| **Evidence-First Pydantic Schema Ordering** | Placing `strengths`, `gaps`, `citations`, and `scoring_rationale` *before* `score` in `CandidateEvaluation` forces the LLM to reason from retrieved evidence before assigning a 0–100 score, eliminating central-tendency under-scoring. |
| **Clean State Reducers (`scheduled_invites` vs. `errors`)** | Removing `operator.add` from `scheduled_invites` lets `execute_invites` cleanly replace `"draft"` records with `"sent"` records (preventing duplicates), while retaining `operator.add` on `errors` so parallel branches safely accumulate non-fatal warnings[span_20](start_span)[span_20](end_span). |
| **Deterministic Slot Scheduling** | Future weekday business-hour slots are computed deterministically in Python (`datetime` + `ZoneInfo`) and staggered by 1 hour per candidate so LLMs never hallucinate dates or double-book slots. |

---

## Tech Stack

| Layer | Technology |
| :--- | :--- |
| **Orchestration** | LangGraph (`StateGraph`, `interrupt`, `Command`)[span_21](start_span)[span_21](end_span) |
| **Persistence & Audit DB** | PostgreSQL 16 (`AsyncPostgresSaver` + `sql/init.sql`)[span_22](start_span)[span_22](end_span)[span_23](start_span)[span_23](end_span) |
| **Hybrid RAG Vector DB** | Qdrant + FastEmbed (`Qdrant/bm25`) + Native RRF[span_24](start_span)[span_24](end_span)[span_25](start_span)[span_25](end_span) |
| **Backend & Frontend** | FastAPI + Uvicorn + Streamlit[span_26](start_span)[span_26](end_span) |
| **External Integrations** | GitHub REST API (`httpx` + `tenacity`), Google Calendar & Gmail APIs, FastMCP[span_27](start_span)[span_27](end_span)[span_28](start_span)[span_28](end_span) |
| **Observability & Evals** | Langfuse (Traces + Inline LLM-as-a-Judge) + DeepEval + Pytest[span_29](start_span)[span_29](end_span) |
| **Packaging & Runtime** | `uv` (Python 3.12) + Docker Compose[span_30](start_span)[span_30](end_span) |

---

## Quick Start (Local Development)

```bash
# 1. Clone the repository and create your .env file
git clone [https://github.com/](https://github.com/)<your-username>/hireflow-ai-recruiting.git
cd hireflow-ai-recruiting
cp .env.example .env
# Add your LLM_API_KEY and optional LANGFUSE_* keys to .env

# 2. Start PostgreSQL & Qdrant
docker compose up -d db qdrant

# 3. Install dependencies and index the 10 RAG policy documents
uv sync --all-groups
uv run python scripts/ingest_rag_docs.py

# 4. Run FastAPI (Terminal 1) and Streamlit UI (Terminal 2)
uv run uvicorn hireflow.app.main:app --reload
uv run streamlit run ui/app.py --server.address 127.0.0.1 --server.port 8501
```

### Full Containerized Stack (Docker Compose)
```bash
docker compose up --build -d
docker compose exec api python scripts/ingest_rag_docs.py
```
- **Streamlit UI:** `http://localhost:8501`
- **FastAPI Swagger Docs:** `http://localhost:8000/docs`
- **Qdrant Dashboard:** `http://localhost:6333/dashboard`

---

## Optional: Live Google Calendar & Gmail OAuth 2.0 Setup

By default, `MOCK_GOOGLE_WORKSPACE=true` in `.env` simulates invite dispatch so you can test immediately. To enable live 45-minute Google Calendar invites (with Google Meet links) and Gmail notifications:

| Step | Action | Configuration / Command |
| :--- | :--- | :--- |
| **1. Enable APIs** | Google Cloud Console → **APIs & Services → Library** | Enable **Google Calendar API** and **Gmail API** |
| **2. Consent Screen** | **APIs & Services → OAuth consent screen** | Select **External**, name app `HireFlow`, and add your Gmail under **Test users** |
| **3. Create Client** | **Credentials → + Create Credentials → OAuth client ID** | Choose **Desktop app** → **Download JSON** |
| **4. Place Secret** | Move downloaded file to project root | `mv ~/Downloads/client_secret_*.json ./credentials.json` |
| **5. Authorize** | Generate local OAuth refresh token | `uv run python scripts/auth_google.py` |
| **6. Go Live** | Update `.env` and restart FastAPI | Set `MOCK_GOOGLE_WORKSPACE=false` |

---

## Testing, Observability & Evaluation Benchmarks

```bash
# Run automated unit & HITL durability tests
uv run pytest -v

# Run the 20-case golden evaluation suite (DeepEval Faithfulness + Citation Integrity)
uv run python evals/run_evals.py
```

### Evaluation Metrics Tracked
- **Citation Integrity (`100%` target):** Deterministic check verifying every cited `chunk_id` exists in Qdrant's retrieved payload.
- **RAG Faithfulness (DeepEval):** Evaluates grounding of strengths, gaps, and scores against retrieved rubrics and candidate resumes.
- **Fairness Compliance (Langfuse Judge):** Audits adherence to `COMPLIANCE-002` (no penalties for career breaks) and `GITHUB-001` (no penalties for private-only enterprise GitHub profiles)[span_31](start_span)[span_31](end_span)[span_32](start_span)[span_32](end_span).

*(Paste your final 20-case `evals/run_evals.py` Markdown table and embed `docs/langfuse_trace.png` here after your final run.)*[span_33](start_span)[span_33](end_span)

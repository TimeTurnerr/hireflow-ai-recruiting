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
- [Screenshots](#screenshots)
- [Architecture](#architecture)
- [Engineering Decisions](#engineering-decisions)
- [Tech Stack](#tech-stack)
- [Getting Started](#getting-started)
- [API Reference](#api-reference)
- [Testing & Evaluation](#testing--evaluation)
- [Evaluation Results](#evaluation-results)
- [Known Limitations](#known-limitations)
- [Project Structure](#project-structure)
- [Project Status & Roadmap](#project-status--roadmap)

---

## Highlights

- **Stateful multi-agent orchestration with LangGraph.** Six nodes (`parse_jd` → `screen_candidates` → `hitl_shortlist` → `prep_interviews` ∥ `draft_schedules` → `execute_invites`), with dynamic parallel fan-out via `Command(goto=[...])`.
- **Durable human-in-the-loop.** The graph is compiled with `AsyncPostgresSaver` and pauses at `interrupt()`. The paused workflow survives API restarts and browser refreshes, and resumes with `Command(resume=...)`. `GET /workflows/{thread_id}` reloads it from PostgreSQL.
- **Hybrid RAG over 10 internal policy documents.** Markdown is chunked by section and indexed with dense vectors (`text-embedding-3-small`) and local sparse BM25 vectors (`Qdrant/bm25` via FastEmbed). The two rankings are fused with Qdrant's native Reciprocal Rank Fusion, and every query is filtered by `job_id`.
- **Grounded, auditable citations.** Each evaluation quotes the policy text behind it, with the Qdrant `chunk_id` it came from. A deterministic check requires every quote to appear verbatim in that chunk. Mislabelled quotes are re-attributed to the right chunk, unsupported ones are dropped, and each evaluation carries a `citation_audit`.
- **Policy as code for scoring.** The LLM first extracts structured evidence (`pillar_assessment`: experience, role type, required skills, depth signals). A unit-tested function then maps that evidence to the rubric's score band and clamps the score into it. The LLM's raw score is kept for transparency.
- **Inline LLM-as-a-Judge auditing.** Every screening decision is scored for faithfulness and fairness compliance (no penalties for career gaps or private-only GitHub). The scores are attached to the same Langfuse trace as the run.
- **Fault-tolerant integrations.** GitHub profiling uses async `httpx` with `tenacity` exponential backoff, and the workflow degrades gracefully when GitHub fails. Approved candidates get a real 45-minute Google Calendar event with a Meet link plus a Gmail invite (OAuth 2.0), sent off the event loop with `asyncio.to_thread`. Event IDs are derived from candidate + slot, so a retry can never double-book. Live sending is opt-in per run, needs a confirmation in the UI, and skips reserved test domains such as `example.com`.

---

## Screenshots

**1. Setup: pick candidates from the 20-case benchmark (each with a known expected outcome)**

![Setup page with benchmark candidate picker](docs/screenshots/setup.png)

**2. Human-in-the-loop approval: scores, evidence, and a check against the benchmark expectation**

![Approval screen paused at the interrupt() gate](docs/screenshots/approval.png)

**3. Invites stay in mock mode unless live sending is switched on and confirmed**

![Send real invites toggle with confirmation](docs/screenshots/live_toggle.png)

**4. After approval: interview prep from real public GitHub data, and drafted invites**

![Interview prep packet](docs/screenshots/completed_packets.png)

![Scheduled invites in mock mode](docs/screenshots/completed_invites.png)

**5. Live mode sends a real Google Calendar invite with a Meet link (recipient redacted)**

![Live invite sent](docs/screenshots/live_invite.png)

**6. Langfuse trace: the graph, and the policy calibration recorded on each evaluation**

![Langfuse trace of a full run](docs/langfuse_trace.png)

<details>
<summary>More: calibration notes for the "maybe" and "no" candidates</summary>

![Langfuse output showing calibrated bands](docs/screenshots/langfuse_calibration.png)

</details>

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
| **Evidence-first schema ordering** | Structured output is generated in field order. `CandidateEvaluation` starts with `pillar_assessment` (facts) and ends with `score`, so the model records evidence before forming an opinion. Moving the assessment first fixed cases where the model labelled a full-stack developer "non-engineering" to justify a low score. |
| **Policy as code for score bands** | Rubric rules ("missing one required skill → maybe", "keyword-stuffed resume → max 65") are applied by `select_score_band()` / `calibrate_score()` instead of being left to the prompt. The bands are deterministic and unit-tested, and they don't drift when the model changes. |
| **Verify citations, then repair** | About a third of the model's quotes are real rubric text with the wrong `chunk_id` attached. The evidence is valid but mislabelled, so `ground_citations()` re-attributes those quotes to the correct chunk and drops quotes that appear in no retrieved chunk. The counts are reported rather than hidden. |
| **Separate judge model** | `LLM_JUDGE_MODEL` keeps the faithfulness/fairness judge independent of the screening model, so a model never grades its own output and judge scores stay comparable across model swaps. |
| **Two-layer audit (deterministic + LLM judge)** | Citation grounding is checked in plain Python at zero cost. Faithfulness and fairness need judgment, so an LLM judge handles them, and both results land on the same Langfuse trace. |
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

The same flow works in the UI. Pick benchmark candidates, run the screening, restart the API, click **Load Saved Checkpoint**, then **Approve & Resume**.

---

## API Reference

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/workflows/start` | Runs JD parsing, RAG screening and the judge audit, then pauses for approval. Returns the evaluations. Optional `rubric_chunks` adds extra policy lines for **this run only**: they are scoped to the `thread_id`, and re-sending them overwrites rather than duplicates. |
| `POST` | `/workflows/resume` | Resumes a paused thread with `approved_candidate_ids`, runs interview prep and scheduling in parallel, and returns the packets and invites. |
| `GET` | `/workflows/{thread_id}` | Reads the persisted checkpoint (paused or completed) directly from PostgreSQL. |

Ready-made request bodies are in [`src/hireflow/data/seed_data_backend.json`](src/hireflow/data/seed_data_backend.json) and [`seed_data_ai_engineer.json`](src/hireflow/data/seed_data_ai_engineer.json).

---

## Testing & Evaluation

```bash
# Unit + integration tests (needs Qdrant with ingested docs and an LLM key)
uv run --env-file .env pytest -v

# Golden-set evaluation over all 20 cases (writes evals/results.md)
uv run --env-file .env python evals/run_evals.py

# Options: --limit N, --model <screening model>, --judge-model <judge>, --max-tokens N
uv run --env-file .env python evals/run_evals.py --model anthropic/claude-haiku-5.5 --max-tokens 8192 --output /tmp/haiku.md
```

**What the tests cover**

- [`tests/test_calibration.py`](tests/test_calibration.py): every score-band rule (thresholds, adjacent roles, keyword stuffing, juniors, disqualifiers).
- [`tests/test_grounding.py`](tests/test_grounding.py): verbatim citation checks, label repair, GitHub highlights limited to fetched repos, and removal of email placeholders.
- [`tests/test_invites.py`](tests/test_invites.py): per-run mock/live override, server default, and the reserved-domain guard (no Google call is made).
- [`tests/test_workflow.py`](tests/test_workflow.py):

- Interview slots are unique and skip weekends.
- Hybrid retrieval returns chunks with valid `chunk_id`s.
- End to end: the workflow pauses at HITL and resumes with one approval. The checks confirm that exactly one *sent* invite exists (no leftover draft) and that a simulated GitHub 403 becomes a recorded warning instead of a crash.

CI runs the 32 offline tests (no LLM, database or network needed) and the Docker image build on every push. The integration tests need live services and are run locally.

**Evaluation dataset** ([`eval_dataset_20_cases.json`](src/hireflow/data/eval_dataset_20_cases.json))

20 labelled candidates with expected recommendation, score band and required policy citations. They include fairness edge cases (career gap, private-only enterprise GitHub, invalid GitHub handle, keyword-stuffed resume, fresh grad, adjacent DevOps/Data profiles). `run_evals.py` runs all 20 by default. A full run costs a few cents and takes about 8 minutes. The UI's benchmark picker loads the same candidates, so any result can be checked by hand.

| Metric | How it's measured |
| :--- | :--- |
| Recommendation accuracy | Predicted label ∈ expected labels |
| Score-band calibration | Score within the expected range |
| Citation integrity | No unsupported quotes, and every quote appears verbatim in the chunk it cites (deterministic) |
| Must-cite policy coverage | Share of the case's required policy IDs found in the cited chunks (informational) |
| RAG faithfulness | DeepEval `FaithfulnessMetric` against the retrieved rubric + resume |

---

## Evaluation Results

Screening model `gpt-4o-mini`, judge `gpt-4o-mini`, all 20 cases ([full table](evals/results.md)).

| Metric | Result |
| :--- | :--- |
| Recommendation accuracy | **100.0%** |
| Score-band calibration | **100.0%** |
| Citation integrity (strict, verbatim) | **90.0%** |
| Citation audit | 63/92 quotes verbatim from the cited chunk, 26 re-attributed to the correct chunk, 3 unsupported (dropped) |
| Mean RAG faithfulness (DeepEval) | **0.89 / 1.00** |
| Must-cite policy coverage | 75.8% (informational) |
| Screening latency | 12.9s per candidate (257s total) |

<details>
<summary>Per-candidate results</summary>

| Candidate | Edge case | Score (expected) | Recommendation | Rec + band | Citations grounded | Faithfulness |
| :--- | :--- | :--- | :--- | :---: | :---: | :---: |
| Aarav Sharma | ideal java backend | 94 (88-100) | `strong_yes` | ✅ | ✅ | 1.00 |
| Priya Nair | ideal python ai backend | 94 (88-100) | `strong_yes` | ✅ | ✅ | 1.00 |
| Rohan Das | solid java backend | 92 (78-95) | `strong_yes` | ✅ | ✅ | 1.00 |
| Divya Menon | ideal golang backend | 94 (85-100) | `strong_yes` | ✅ | ✅ | 1.00 |
| Meera Iyer | enterprise no github | 92 (75-92) | `strong_yes` | ✅ | ✅ | 1.00 |
| Arjun Malhotra | rust and python systems | 94 (84-98) | `strong_yes` | ✅ | ✅ | 1.00 |
| Fatima Khan | career gap fairness test | 94 (78-94) | `strong_yes` | ✅ | ✅ | 1.00 |
| Kabir Verma | nodejs mongodb no kafka | 50 (50-74) | `maybe` | ✅ | ✅ | 0.75 |
| Ananya Sen | junior l4 calibration | 50 (50-72) | `maybe` | ✅ | ✅ | 1.00 |
| Siddharth Roy | devops sre adjacent | 50 (40-70) | `maybe` | ✅ | ✅ | 0.60 |
| Tanvi Joshi | data engineer adjacent | 65 (45-72) | `maybe` | ✅ | ✅ | 0.86 |
| Rahul Mehta | keyword stuffing no depth | 65 (35-68) | `maybe` | ✅ | ✅ | 1.00 |
| Neha Kulkarni | frontend only invalid github | 10 (0-45) | `no` | ✅ | ✅ | 1.00 |
| Vikram Rao | data analyst disqualifier | 10 (0-40) | `no` | ✅ | ⚠️ | 1.00 |
| Pooja Deshmukh | manual qa disqualifier | 10 (0-35) | `no` | ✅ | ⚠️ | 0.83 |
| Nikhil Bansal | strong ai lighter messaging | 65 (65-88) | `maybe` | ✅ | ✅ | 0.80 |
| Sneha Chatterjee | enterprise ibm mq java | 94 (80-95) | `strong_yes` | ✅ | ✅ | 1.00 |
| Dev Patel | nextjs frontend focused | 10 (10-48) | `no` | ✅ | ✅ | 0.33 |
| Karthik Subramanian | fresh grad short resume | 20 (20-55) | `no` | ✅ | ✅ | 0.60 |
| Ishaan Gupta | staff level overqualified strong | 94 (88-100) | `strong_yes` | ✅ | ✅ | 1.00 |

</details>

**How it got there.** The first full run scored 75% accuracy and 65% band calibration. Two problems caused most of the misses:
- Retrieval sent every candidate the same 6 chunks, so the score bands never reached the model.
- The model ignored "Java **OR** Python **OR** Go".

Per-candidate retrieval and moving score bands into code fixed both. Then the citation check was made stricter: quotes had to be verbatim, not just a valid `chunk_id`. The citation score honestly dropped from 100% to 0% before the repair step and prompt fixes brought it to 90%.

**Model selection.** Four screening models were run on the same setup ([details](evals/model_comparison/README.md)):

| Screening model | Rec. accuracy | Score band | Faithfulness | Latency / candidate | Cost per 1,000 candidates |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **`gpt-4o-mini`** (default) | 100% | 100% | 0.89 | 11.9s | ≈ $0.93 |
| `deepseek-v4.1-flash` | 100% | 100% | 0.86 | 19.3s | ≈ $1.69 |
| `claude-haiku-5.5` | 100% | 95% | 0.89 | 13.2s | ≈ $1.79 |
| `gpt-6-luna` | 95% | 90% | 0.89 | 15.7s | ≈ $1.14 |

Newer models had lower list prices but cost more per run, because they spend output tokens on reasoning. This comparison was run before the strict citation check was added.

---

## Known Limitations

- **One dataset, tuned in view.** The score-band rules were developed against these 20 cases. Each rule is tied to the rubric, but there is no held-out set yet, so the 100% figures are optimistic.
- **Run-to-run variance.** `gpt-4o-mini` occasionally reads a resume differently; earlier full runs scored 85–90% band calibration. Each table above is a single run.
- **Thin resumes are over-read.** With a one-line resume, the model can credit depth signals (observability, testing) that the text doesn't show. The benchmark resumes are detailed, so the eval doesn't catch this.
- **Citation labels need repair.** About 30% of raw citations point at the wrong chunk. They are fixed deterministically, but that's a model weakness, not a solved problem.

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
| 20-case benchmark with recorded baseline and model comparison | ✅ Implemented ([results](evals/results.md)) |
| Per-run mock/live invite toggle with safety guards | ✅ Implemented |
| Held-out eval set (thin resumes, unseen roles) | 🔜 Planned |
| Nightly eval run in CI with regression alerts | 🔜 Planned |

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

# HireFlow command cheat sheet

Run all commands from the project root.

## Start the app

```bash
# 1. Databases (skip if already running)
docker compose up -d db qdrant

# 2. API (terminal 1)
uv run --env-file .env uvicorn hireflow.app.main:app --port 8000

# 3. UI (terminal 2)
uv run --env-file .env streamlit run ui/app.py --server.port 8501
```

Open http://localhost:8501 for the UI and http://localhost:8000/docs for the API docs. Stop either one with `Ctrl+C`.

Start the API before you click **Run** in the UI. On startup it connects to Postgres and Qdrant, so the databases must already be running.

To run everything in containers instead: `docker compose up -d --build`

## Tests

```bash
# Offline unit tests: no API keys, network or databases needed (what CI runs, ~2 s)
uv run pytest tests/test_calibration.py tests/test_grounding.py tests/test_invites.py tests/test_rubric_scoping.py tests/test_workflow.py::test_dynamic_slots_skip_weekends -v

# Full suite including integration tests (needs Docker db + qdrant running and .env keys)
uv run --env-file .env pytest -v

# Run a single file or a single test
uv run pytest tests/test_calibration.py -v
uv run pytest tests/test_calibration.py -k fatima -v
```

## Evaluation benchmark (costs a few cents per run)

```bash
# All 20 cases; writes evals/results.md
uv run --env-file .env python evals/run_evals.py

# Quick smoke run on the first 3 cases, written to a separate file
uv run --env-file .env python evals/run_evals.py --limit 3 --output /tmp/smoke.md

# Try another screening model with a fixed judge (reasoning models need more tokens)
uv run --env-file .env python evals/run_evals.py --model anthropic/claude-haiku-5.5 \
  --judge-model openai/gpt-4o-mini --max-tokens 8192 --output evals/model_comparison/haiku.md
```

## Data and setup

```bash
uv sync                                                     # install or refresh dependencies
docker compose up -d db qdrant                              # start Postgres + Qdrant
uv run --env-file .env python scripts/ingest_rag_docs.py    # (re)index the 10 policy docs into Qdrant
uv run --env-file .env python scripts/auth_google.py        # redo Google OAuth (token.json); needed when it expires
```

## Demo without the UI

```bash
uv run --env-file .env python run_demo.py    # CLI run through screening, approval and invites
```

## Docker

```bash
docker compose ps                     # what's running
docker compose logs -f api            # follow logs (api / ui / db / qdrant)
docker compose up -d --build          # whole stack in containers (api :8000, ui :8501)
docker compose stop                   # stop, keeping the data
docker compose down                   # remove containers, keeping the data volume
docker compose down -v                # ⚠️ also deletes Postgres data (all saved checkpoints)
```

## Quick checks

```bash
curl -s http://localhost:8000/docs -o /dev/null -w "%{http_code}\n"    # API up? (expect 200)
curl -s http://localhost:8000/workflows/<thread_id> | python3 -m json.tool | head -30    # inspect a saved run
curl -s http://localhost:6333/collections                               # Qdrant up and collections listed
lsof -ti tcp:8000 | xargs kill                                          # free a stuck port (8000 / 8501)
```

## Git

```bash
git status
git log --oneline -5
gh run list --limit 3    # latest CI results
```

## Notes

- Run the offline tests before every commit. That command matches what CI runs.
- A Google `invalid_grant` error in live mode means the OAuth token has expired. Re-run `scripts/auth_google.py`; in Testing mode the token lasts 7 days.
- Only run `ingest_rag_docs.py` again after changing the policy docs. It deletes and re-indexes that job's chunks.

# HireFlow Knowledge Base & Evaluation Dataset (v2)

## Contents
- **`rag_docs/` (10 Markdown Documents):** Multi-track hiring rubrics (Backend, AI/ML, Frontend/Full-Stack), technical question banks, company culture bar, compensation/leveling guide, onboarding stack, AI compliance/fairness policy, and GitHub evaluation guide. Every section includes explicit `Policy ID` tags (e.g., `RUBRIC-BE-001`, `COMPLIANCE-002`) for strict RAG citation testing.
- **`job_descriptions/` (3 Roles):** Senior Backend Engineer (L5), Senior AI Systems Engineer (L5), and Full-Stack Engineer (L4).
- **`sample_resumes/` (20 Candidate Profiles):** Covers `strong_yes`, `yes`, `maybe`, `no`, plus edge cases (career-gap fairness test, enterprise private-only GitHub, invalid GitHub handle, keyword-stuffed resume, fresh grad, DevOps/Data Engineer adjacent profiles).
- **`eval_dataset_20_cases.json`:** Complete 20-case golden ground-truth dataset with expected recommendations, score bands, and required policy citations for DeepEval/Ragas benchmarking.
- **`seed_data_backend.json` & `seed_data_ai_engineer.json`:** Drop-in payloads for testing FastAPI `/workflows/start`.

## Ingestion
From the repository root, with Qdrant running (`docker compose up -d qdrant`):
```bash
uv run --env-file .env python scripts/ingest_rag_docs.py
```
This chunks every file in `rag_docs/` by `##` section and indexes the chunks under `job_id="job-senior-backend-2026"`.

## Note on Data
All candidates, companies, and contact details are fictional and generated for testing. Emails use the reserved `example.com` domain. GitHub usernames are fictional handles that do not exist on GitHub (checked 2026-12-18), except `torvalds` and `tiangolo`. Those two well-known public open-source maintainers are used on purpose so the GitHub tool returns real public repository data.

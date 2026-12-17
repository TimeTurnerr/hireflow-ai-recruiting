# HireFlow — Autonomous Multi-Agent Recruiting Co-Pilot

> Built for **AGENTFORGE 2026** (Theme 1: AI-Powered Talent & Workforce Platforms)

## Problem Statement
Technical recruiting teams spend hours manually cross-referencing resumes against internal hiring rubrics, auditing GitHub profiles, and coordinating interview schedules. **HireFlow** automates this end-to-end pipeline using specialized LangGraph agents while keeping human recruiters in control of high-stakes hiring decisions.

## Key Features
- **Multi-Agent Orchestration (LangGraph):** 5 specialized nodes (JD Parser, RAG Resume Screener, Interview Prep Agent, Scheduling Agent, Execution Agent) with parallel fan-out.
- **Durable Workflows & HITL:** Uses `AsyncPostgresSaver` + `interrupt()` / `Command(resume=...)` so workflows survive server restarts and pause for recruiter shortlist approval.
- **Production-Grade Hybrid RAG:** Combines `pgvector` cosine similarity with PostgreSQL `tsvector` full-text search via Reciprocal Rank Fusion (RRF) and enforces strict `chunk_id` citations.
- **External Integrations:** Live GitHub REST API profiling + Google Calendar (with Meet link) and Gmail API dispatch with `tenacity` exponential-backoff retries.
- **Observability & Evals:** Full token, latency, and trace visibility via Langfuse + 10-case DeepEval RAG faithfulness and accuracy benchmark.

## Architecture Diagram
*(Embed your Mermaid diagram from earlier or export it to `docs/architecture.png`)*

## Tech Stack
| Layer | Technology |
|---|---|
| Orchestration | LangGraph (`StateGraph`, `interrupt`, `Command`) |
| Persistence & RAG | PostgreSQL 16 + `pgvector` + `AsyncPostgresSaver` |
| Backend & UI | FastAPI + Streamlit |
| External Tools | GitHub REST API, Google Calendar API, Gmail API |
| Observability & Evals | Langfuse (Free Tier) + DeepEval + Pytest |
| Package Manager | `uv` (Python 3.12) |

## Quick Start
1. **Start PostgreSQL + pgvector:**
   ```bash
   docker compose up -d

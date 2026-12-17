# Internal Engineering Tech Stack & 30-60-90 Day Onboarding

## Core Production Stack
- **Backend Services:** Java 21 (Spring Boot 3 / Quarkus) and Python 3.12 (FastAPI, LangGraph for AI workflows), plus Rust for deterministic high-throughput workers.
- **Data & Messaging:** PostgreSQL 16 (with `pgvector` for hybrid RAG), Redis, Apache Kafka, and IBM MQ for enterprise integrations.
- **Observability & Evaluation:** OpenTelemetry, Grafana, Prometheus, Langfuse (LLM traces & token cost tracking), and DeepEval for automated AI regression suites.
- **Deployment & Tooling:** Docker, Kubernetes, GitHub Actions CI/CD, and `uv` for deterministic Python environments.

## 30-60-90 Day Expectations for New L5 Hires
- **First 30 Days:** Complete local environment setup, ship 2+ production PRs with full test coverage, shadow on-call rotation, and review core architecture docs.
- **First 60 Days:** Own a medium-sized feature or third-party integration end-to-end (design doc, implementation, observability dashboards, safe rollout).
- **First 90 Days:** Act as primary module owner for a core backend service, participate in on-call rotation, and contribute to technical interviews and design reviews.

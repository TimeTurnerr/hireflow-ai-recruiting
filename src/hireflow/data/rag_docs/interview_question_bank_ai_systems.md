# Technical Interview Question Bank — AI & Agentic Systems (2026)

## LangGraph & Multi-Agent Architecture
- **Question AI-Q1 (Checkpointing & Idempotency):** In LangGraph, when a node calls `interrupt()` and later resumes via `Command(resume=...)`, the node re-executes from its first line. How do you prevent duplicate side effects (like sending an email twice)?
  - *Strong Signal:* Keeps `interrupt()` nodes pure or places side effects in a downstream node after the interrupt gate; uses idempotency keys.
- **Question AI-Q2 (Token Optimization):** Your multi-agent pipeline spends $0.12 per run because a Supervisor LLM routes every trivial step. How do you cut token costs by 70% without hurting accuracy?
  - *Strong Signal:* Replaces LLM routing with deterministic Python/Rust code where rules suffice, uses smaller models (e.g., 4B–8B local or mini models) for extraction/classification, and caches embeddings/tool results.

## Production RAG & Retrieval Quality
- **Question AI-Q3 (Hybrid Search & RRF):** Why does pure dense vector search often miss exact technical acronyms (like `IBM MQ` or `RUBRIC-BE-004`), and how does Reciprocal Rank Fusion (RRF) solve it?
  - *Strong Signal:* Explains lexical sparsity in dense embeddings, pairing BM25/`tsvector` with cosine similarity, and rank-based fusion without needing score normalization.
- **Question AI-Q4 (Hallucinated Citations):** How do you programmatically guarantee that a RAG agent never fabricates a `chunk_id` or misquotes a policy document?
  - *Strong Signal:* Structured Pydantic output + deterministic post-validation checking cited `chunk_id` against the retrieved set + automated faithfulness evals (DeepEval/Ragas).

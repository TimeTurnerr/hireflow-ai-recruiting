# Engineering Hiring Rubric — AI & Agentic Systems Track (2026)

## Role Overview & Experience Thresholds
- **Policy ID:** RUBRIC-AI-001
- **Target Level:** Senior AI Systems Engineer (L5)
- **Minimum Experience:** 3+ years of production software engineering (Python/FastAPI or Backend) with at least 1.5+ years building production LLM, RAG, or multi-agent systems.
- **Core Distinction:** We hire *AI Systems Engineers* who ship reliable, observable, cost-conscious workflows—not prompt-only prototypers.

## Agentic Orchestration & Durable Workflows
- **Policy ID:** RUBRIC-AI-002
- **Mandatory:** Production experience with stateful orchestration frameworks (LangGraph, Temporal, or custom state machines) supporting checkpointing, retries, and Human-in-the-Loop (HITL) interrupts.
- **Tool Calling & MCP:** Experience building typed tool wrappers (Pydantic schemas), MCP (Model Context Protocol) servers, or deterministic router/worker topologies that minimize unnecessary LLM calls.

## Production RAG & Retrieval Engineering
- **Policy ID:** RUBRIC-AI-003
- **Mandatory:** Experience beyond naive chunking—must demonstrate hybrid search (dense vector + BM25/sparse), reranking (cross-encoders/Cohere), metadata filtering, and strict source attribution/citations.
- **Vector Stores:** Hands-on experience with `pgvector`, Qdrant, Weaviate, or Milvus.

## LLM Observability, Evals & Cost Engineering
- **Policy ID:** RUBRIC-AI-004
- **Mandatory:** Experience with automated evaluation frameworks (DeepEval, Ragas, LangSmith, or custom golden datasets) measuring faithfulness, context precision, and tool-call accuracy.
- **Observability & Cost:** Practical usage of Langfuse, LangSmith, or Arize Phoenix for trace debugging, token usage tracking, caching, and hybrid local/cloud model routing.

## Disqualifiers for AI Systems Track
- **Policy ID:** RUBRIC-AI-005
- **0–49 (`no`):** Pure academic researchers with zero API/backend deployment experience, or candidates who have only built single-file ChatGPT wrappers without retrieval, persistence, or evaluations.

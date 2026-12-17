# Technical Interview Question Bank — Backend Systems (2026)

## Distributed Messaging & Event Streaming (Kafka / RabbitMQ / IBM MQ)
- **Question BE-Q1 (Idempotency):** Your Kafka consumer reads payment or biometric validation events and updates PostgreSQL. If the pod crashes after committing to Postgres but before committing the Kafka offset, how do you prevent duplicate processing?
  - *Strong Signal:* Mentions idempotency keys/unique constraints in Postgres, outbox pattern, or transactional deduplication table.
  - *Weak Signal:* Assumes Kafka "exactly-once" magically solves external DB writes without schema design.
- **Question BE-Q2 (Poison Pills & Retries):** A malformed message keeps crashing your consumer and blocking the partition. How do you design retries and Dead-Letter Queues (DLQs) without stalling healthy traffic?
  - *Strong Signal:* Differentiates transient vs. permanent errors, bounded exponential backoff, retry topics, DLQ alerting, and replay tooling.
- **Question BE-Q3 (Sync vs. Async Trade-offs):** When integrating a slow, unreliable third-party biometric validation API, when would you expose a synchronous API vs. an asynchronous job/webhook architecture?
  - *Strong Signal:* Discusses SLA latency budgets, thread-pool exhaustion, webhook callbacks, polling endpoints, and circuit breakers.

## Java, Spring Boot, Quarkus & Python/FastAPI Internals
- **Question BE-Q4 (JPA/Hibernate Performance):** You notice a Spring Boot endpoint executing 101 SQL queries to render 100 records. Diagnose the N+1 query problem and explain two production fixes.
  - *Strong Signal:* Mentions `JOIN FETCH`, `@EntityGraph`, batch fetching, and verifying generated SQL via logs/metrics.
- **Question BE-Q5 (Java 8+ Streams & Concurrency):** When should you avoid `.parallelStream()` inside a Spring Boot web request handler?
  - *Strong Signal:* Explains shared `ForkJoinPool.commonPool()` starvation across concurrent HTTP requests and blocking I/O hazards.
- **Question BE-Q6 (FastAPI Async Loop):** In FastAPI, what happens if you invoke a blocking synchronous SDK (like `google-api-python-client` or a sync DB driver) inside an `async def` route, and how do you fix it?
  - *Strong Signal:* Explains event loop blocking/starvation and offloading via `asyncio.to_thread()` or dedicated worker pools.

## Relational Databases & PostgreSQL
- **Question BE-Q7 (Query Tuning):** A high-traffic endpoint querying a 50M-row table regressed from 20ms to 4 seconds. Walk through your debugging steps.
  - *Strong Signal:* Runs `EXPLAIN (ANALYZE, BUFFERS)`, checks sequential scans vs. index scans, composite index column ordering, table bloat/autovacuum, and connection pool saturation.
- **Question BE-Q8 (Concurrency Control):** Compare pessimistic locking (`SELECT ... FOR UPDATE`) vs. optimistic locking (version column) for preventing double-booking in a scheduling or inventory service.
  - *Strong Signal:* Articulates contention trade-offs, deadlock risks, retry loops for optimistic lock failures, and `SKIP LOCKED` for worker queues.

## System Design Prompts (L5 Senior Backend)
- **Prompt BE-SD1 (High-Throughput Webhook Dispatcher):** Design a multi-tenant webhook delivery system handling 50,000 events/sec with per-tenant rate limiting, exponential backoff retries, HMAC signature verification, and delivery audit logs.
- **Prompt BE-SD2 (Durable Workflow Engine):** Design a workflow orchestration service that executes multi-step pipelines, pauses for human approval, survives server restarts via persistent checkpoints, and resumes cleanly without repeating completed side effects.
- **Prompt BE-SD3 (Biometric Validation Gateway):** Design an enterprise API gateway bridging legacy IBM MQ producers with modern synchronous/asynchronous third-party biometric validation APIs with strict audit logging and SLA tracking.

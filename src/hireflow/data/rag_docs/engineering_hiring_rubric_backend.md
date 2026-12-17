# Engineering Hiring Rubric — Backend Track (2026)

## Role Overview & Experience Thresholds
- **Policy ID:** RUBRIC-BE-001
- **Target Level:** Senior Backend Engineer (L5)
- **Minimum Experience:** At least 4+ years of production backend engineering experience owning, deploying, and operating live services.
- **Preferred Experience:** 5–8 years building high-throughput distributed systems, REST/gRPC APIs, and event-driven microservices.
- **Level Calibration:** Candidates with 2–3.5 years of solid backend experience who lack distributed systems or high-scale ownership should be marked `maybe` for L4 (Mid-Level) consideration rather than `strong_yes` for L5.
- **Career Gaps:** Employment gaps are NOT disqualifiers; evaluate solely on demonstrated technical depth and production impact.

## Core Languages, Frameworks & APIs
- **Policy ID:** RUBRIC-BE-002
- **Primary Stack:** Production proficiency in Java (Spring Boot 3, JPA/Hibernate, Quarkus) OR Python (FastAPI, AsyncIO) OR Go (Gin/gRPC) OR Rust (Actix/Axum/Tokio).
- **API Design:** Demonstrated experience designing both synchronous APIs (REST/gRPC, contract versioning, pagination, validation, OpenAPI) and asynchronous workflows (webhooks, callbacks, background job queues).
- **Third-Party Integrations:** Strong positive signal for engineers who have integrated external or regulated third-party services (payment gateways, biometric/KYC validation, identity providers) with strict timeout handling, circuit breakers, and idempotency keys.

## Databases & Data Modeling
- **Policy ID:** RUBRIC-BE-003
- **Relational Databases (Mandatory for L5):** Deep hands-on experience with PostgreSQL, MySQL, or Oracle—including normalized schema design, composite indexing, query plan analysis (`EXPLAIN ANALYZE`), connection pooling, and transaction isolation levels.
- **Caching & NoSQL (Preferred):** Experience with Redis for caching, distributed locks, or rate limiting.
- **NoSQL-Only Caveat:** Candidates whose *only* database experience is MongoDB or DynamoDB without relational modeling must be flagged for a database depth probe (`maybe` unless other distributed signals are exceptional).

## Event-Driven Architecture & Messaging
- **Policy ID:** RUBRIC-BE-004
- **Mandatory Requirement:** Hands-on production experience with at least one message broker or event streaming platform: Apache Kafka, RabbitMQ, IBM MQ, NATS, or AWS SQS/SNS.
- **Key Signals:** Understanding of consumer groups, partitioning, at-least-once delivery, idempotent consumers, transactional outbox pattern, and dead-letter queues (DLQ).

## Production Reliability, Resilience & Observability
- **Policy ID:** RUBRIC-BE-005
- **Fault Tolerance:** Practical experience implementing retries with exponential backoff, jitter, circuit breakers, bulkheads, and graceful degradation.
- **Observability:** Experience instrumenting services with structured logging, metrics, and distributed tracing (OpenTelemetry, Prometheus, Grafana, Datadog, ELK).
- **Testing:** Automated unit and integration testing (JUnit 5, Mockito, Pytest, Testcontainers) is mandatory for L5 hires.

## Scoring Guidelines & Automatic Disqualifiers
- **Policy ID:** RUBRIC-BE-006
- **90–100 (`strong_yes`):** Meets all mandatory requirements (4+ yrs backend, relational DB, message broker, microservices) plus strong module ownership, third-party integration, or observability depth.
- **75–89 (`yes`):** Meets core backend, relational DB, and messaging requirements with minor gaps in one secondary area (e.g., observability or caching).
- **50–74 (`maybe`):** Partial match—e.g., 2–3.5 years backend, Node.js/MongoDB without Kafka/relational DB, DevOps/SRE with limited app coding, or buzzword-heavy resume lacking concrete production metrics.
- **0–49 (`no` — Disqualifier):**
  - Frontend-only profiles (React, Angular, CSS, Tailwind, WordPress, Figma) with no backend service or database ownership.
  - Non-engineering profiles (pure Data Analysts, BI/Tableau, Manual QA, Scrum Masters, Project Managers) without production backend coding experience.

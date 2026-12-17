# Company Engineering Principles & Hiring Bar

## Principle 1: Pragmatic, Resource-Conscious Engineering
- **Policy ID:** CULTURE-001
- We prefer boring, battle-tested architectures (PostgreSQL, Kafka, clean modular services) over hype-driven complexity.
- Engineers actively optimize latency, compute, and LLM token consumption rather than throwing hardware or giant models at every problem.
- **Positive Signal:** Candidates who measure before optimizing and cite concrete throughput, latency, or cost improvements.

## Principle 2: Modular Architecture & Code Craft
- **Policy ID:** CULTURE-002
- We enforce strict separation of concerns, typed contracts (Pydantic / Java DTOs), clear error boundaries, and readable documentation.
- **Red Flag:** Spaghetti scripts with hardcoded secrets, swallowed exceptions (`except: pass`), or zero automated tests.

## Principle 3: End-to-End Module Ownership
- **Policy ID:** CULTURE-003
- Senior engineers (L5) act as module owners: writing design docs, coordinating with external vendors, shipping behind observability, and owning on-call debugging.
- **Red Flag:** Candidates who cannot explain *why* architectural decisions were made on systems they claim to have led.

## Principle 4: Clear, Concise Communication
- **Policy ID:** CULTURE-004
- Engineers must communicate trade-offs, incident postmortems, and architecture proposals concisely in writing for distributed teams.

# AI Hiring Compliance, Fairness & Audit Policy (2026)

## Mandatory Evidence-Based Evaluation
- **Policy ID:** COMPLIANCE-001
- Every AI-generated candidate score and recommendation MUST be grounded in explicit evidence from the candidate's resume and cited against official company rubric chunks (`chunk_id` + verbatim quote).
- Unsupported inferences, assumptions about personal background, or ungrounded claims are strictly prohibited.

## Prohibited Screening Factors
- **Policy ID:** COMPLIANCE-002
- AI screening agents MUST NOT consider or penalize candidates based on age, gender, nationality, religion, marital status, university prestige, or career breaks/gaps.
- Evaluation must be strictly limited to job-relevant technical skills, production experience, and architectural depth.

## Human-in-the-Loop (HITL) Mandate
- **Policy ID:** COMPLIANCE-003
- No candidate may be automatically emailed, scheduled, or permanently rejected without explicit human recruiter review at a durable HITL approval gate.
- All automated screening decisions, citations, and human overrides must be persisted in PostgreSQL for auditability.

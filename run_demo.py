import httpx

BASE_URL = "http://127.0.0.1:8000"
THREAD_ID = "demo-thread-001"

payload = {
    "thread_id": THREAD_ID,
    "job_id": "job-backend-2026",
    "job_description": "Seeking a Senior Java/Python Backend Engineer with 5+ years experience in Spring Boot, Kafka, and distributed systems.",
    "rubric_chunks": [
        "Must have at least 4+ years of production backend experience with messaging queues like Kafka or RabbitMQ.",
        "Strong preference for engineers who have built or maintained microservices and async APIs.",
    ],
    "candidates": [
        {
            "candidate_id": "cand-1",
            "name": "Aarav Sharma",
            "email": "aarav@example.com",
            "github_username": "torvalds",
            "resume_text": "6 years as Backend Engineer. Built high-throughput Spring Boot microservices with Apache Kafka and PostgreSQL.",
        },
        {
            "candidate_id": "cand-2",
            "name": "Neha Verma",
            "email": "neha@example.com",
            "github_username": "",
            "resume_text": "1 year experience in HTML, CSS, and WordPress site administration.",
        },
    ],
}

print("1. Starting workflow (runs JD parser -> RAG Screening -> Pauses at HITL)...")
r1 = httpx.post(f"{BASE_URL}/workflows/start", json=payload, timeout=60.0)
print(r1.json())

input("\n>>> Press ENTER to simulate recruiter approving 'cand-1' (you can even restart the FastAPI server right now to prove durability!)...")

print("\n2. Resuming workflow from Postgres checkpoint...")
r2 = httpx.post(
    f"{BASE_URL}/workflows/resume",
    json={"thread_id": THREAD_ID, "approved_candidate_ids": ["cand-1"]},
    timeout=60.0,
)
print(r2.json())

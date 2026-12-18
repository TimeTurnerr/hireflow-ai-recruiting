import json
import os
import uuid
from pathlib import Path

import httpx
import streamlit as st

# ==============================================================================
# 1. PAGE SETUP & ENVIRONMENT-AWARE API URL
# ==============================================================================
# Must be the VERY FIRST Streamlit command in the script.
# layout="wide" gives us room for side-by-side candidate cards and citation drawers.
st.set_page_config(page_title="HireFlow — Autonomous AI Recruiting", layout="wide")


def get_default_api_url() -> str:
    """
    Resolves the FastAPI backend URL cleanly across environments:
    1. Checks Streamlit Cloud secrets (st.secrets["API_URL"]) when deployed.
    2. Falls back to OS environment variable API_URL (e.g., Docker).
    3. Defaults to local FastAPI dev server (http://127.0.0.1:8000).
    """
    try:
        if "API_URL" in st.secrets:
            return st.secrets["API_URL"]
    except Exception:
        pass
    return os.getenv("API_URL", "http://127.0.0.1:8000")


# ==============================================================================
# 2. SESSION STATE INITIALIZATION (Crucial Streamlit Concept!)
# ==============================================================================
# INTERVIEW EXPLANATION:
# Streamlit re-executes this ENTIRE Python file from top to bottom on EVERY button
# click or text edit. Without `st.session_state`, variables would reset on every click.
# We store our UI state machine (`stage`), `thread_id`, and API responses here.
def init_session_state() -> None:
    defaults = {
        # Unique ID mapped to PostgreSQL's AsyncPostgresSaver & Langfuse trace_id
        "thread_id": f"thread-{uuid.uuid4().hex[:8]}",
        # 3-stage UI state machine: "setup" -> "hitl" -> "completed"
        "stage": "setup",
        "evaluations": [],
        "final_result": None,
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


init_session_state()

# ==============================================================================
# BENCHMARK DATASET (20 fictional candidates with expected outcomes)
# ==============================================================================
BENCHMARK_PATH = Path(__file__).resolve().parents[1] / "src/hireflow/data/eval_dataset_20_cases.json"
DEFAULT_BENCHMARK_IDS = ["cand-01-aarav", "cand-07-fatima", "cand-08-kabir", "cand-13-neha"]


@st.cache_data
def load_benchmark() -> dict:
    """Loads the 20-case evaluation dataset so the UI can demo verifiable edge cases."""
    try:
        return json.loads(BENCHMARK_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"cases": [], "job_description": ""}


BENCHMARK = load_benchmark()
BENCHMARK_BY_ID = {c["candidate_id"]: c for c in BENCHMARK["cases"]}


def expected_label(case: dict) -> str:
    low, high = case["expected_score_range"]
    return f"{' / '.join(case['expected_recs'])} · {low}-{high}"


# ==============================================================================
# 3. API HELPER FUNCTIONS (Separation of Concerns)
# ==============================================================================
# Keeping HTTP calls in small helper functions keeps UI rendering code clean
# and makes timeout / error handling consistent.
def fetch_checkpoint(api_url: str, thread_id: str) -> dict:
    """
    Calls GET /workflows/{thread_id} to pull persisted state from PostgreSQL.
    Proves durability: even after a browser refresh or FastAPI restart, the
    exact paused HITL state or completed results reload instantly.
    """
    resp = httpx.get(f"{api_url}/workflows/{thread_id}", timeout=30.0)
    resp.raise_for_status()
    return resp.json()


def start_screening_workflow(api_url: str, payload: dict) -> dict:
    """Calls POST /workflows/start -> runs JD Parser + Qdrant RAG + Judge -> Pauses at HITL."""
    # Generous timeout: each candidate runs retrieval + screening + judge (~15s each)
    resp = httpx.post(f"{api_url}/workflows/start", json=payload, timeout=300.0)
    resp.raise_for_status()
    return resp.json()


def resume_screening_workflow(
    api_url: str, thread_id: str, approved_ids: list[str], mock_invites: bool = True
) -> dict:
    """Calls POST /workflows/resume -> sends Command(resume=...) to LangGraph."""
    resp = httpx.post(
        f"{api_url}/workflows/resume",
        json={
            "thread_id": thread_id,
            "approved_candidate_ids": approved_ids,
            "mock_invites": mock_invites,
        },
        timeout=300.0,
    )
    resp.raise_for_status()
    return resp.json()


# ==============================================================================
# 4. SIDEBAR: WORKFLOW CONTROLS & DURABILITY RECOVERY
# ==============================================================================
with st.sidebar:
    st.header("Workflow Controls")
    api_url = st.text_input("FastAPI Base URL", value=get_default_api_url()).rstrip("/")
    st.session_state.thread_id = st.text_input(
        "LangGraph Thread ID",
        value=st.session_state.thread_id,
        help="Persisted in PostgreSQL via AsyncPostgresSaver and traced in Langfuse.",
    )
    job_id = st.text_input("Job ID", value="job-senior-backend-2026")

    st.divider()
    st.caption(f"**Current UI Stage:** `{st.session_state.stage.upper()}`")

    # DURABILITY DEMO BUTTON:
    # Enter any previous thread_id (even after restarting FastAPI or refreshing browser)
    # and click this to restore the exact state from PostgreSQL.
    if st.button("Load Saved Checkpoint", use_container_width=True):
        try:
            data = fetch_checkpoint(api_url, st.session_state.thread_id)
            st.session_state.evaluations = data.get("evaluations", [])
            if data["status"] == "completed":
                st.session_state.final_result = data
                st.session_state.stage = "completed"
            else:
                st.session_state.stage = "hitl"
            # st.rerun() immediately redraws the page with the restored stage
            st.rerun()
        except Exception as e:
            st.error(f"Could not load checkpoint: {e}")

    if st.button("Start New Workflow", use_container_width=True):
        st.session_state.thread_id = f"thread-{uuid.uuid4().hex[:8]}"
        st.session_state.stage = "setup"
        st.session_state.evaluations = []
        st.session_state.final_result = None
        st.rerun()


# ==============================================================================
# 5. MAIN HEADER
# ==============================================================================
st.title("HireFlow — Multi-Agent Recruiting Co-Pilot")
st.caption(
    "LangGraph StateGraph • Qdrant Hybrid RAG (Dense + BM25 RRF) • "
    "Postgres Checkpointing • LLM-as-a-Judge (Langfuse)"
)


# ==============================================================================
# STAGE 1: SETUP (Job Description, Optional Inline Rubric & Candidates)
# ==============================================================================
if st.session_state.stage == "setup":
    source = st.radio(
        "Candidate source",
        ["Benchmark dataset (20 fictional candidates)", "Manual entry (2 candidates)"],
        horizontal=True,
        disabled=not BENCHMARK["cases"],
    )
    use_benchmark = source.startswith("Benchmark") and bool(BENCHMARK["cases"])

    col1, col2 = st.columns(2)

    with col1:
        st.subheader("1. Job Description")
        jd_text = st.text_area(
            "Paste Job Description",
            height=150,
            key="jd_benchmark" if use_benchmark else "jd_manual",
            value=BENCHMARK["job_description"] if use_benchmark else (
                "Seeking a Senior Backend Engineer (L5, 5+ years) experienced in Java/Spring Boot "
                "or Python/FastAPI, Apache Kafka or RabbitMQ, PostgreSQL, and distributed microservices."
            ),
        )

    with col2:
        st.subheader("2. Additional Rubric Rules (Optional)")
        st.caption(
            "Optional. Applies to this run only, on top of the 10 pre-ingested policy docs. "
            "Lines are indexed in Qdrant and can be cited like any policy."
        )
        rubric_text = st.text_area(
            "One extra rubric rule per line",
            height=120,
            value="",
        )

    st.subheader("3. Candidates to Screen")
    if use_benchmark:
        labels = {
            c["candidate_id"]: f"{c['name']} — {c['edge_case_type'].replace('_', ' ')}"
            for c in BENCHMARK["cases"]
        }
        selected_ids = st.multiselect(
            "Pick up to 6 candidates (each has a known expected outcome)",
            options=list(labels),
            default=[cid for cid in DEFAULT_BENCHMARK_IDS if cid in labels],
            format_func=labels.get,
            max_selections=6,
        )
        st.caption(
            "Fictional resumes from `eval_dataset_20_cases.json`. The expected recommendation and "
            "score band are shown so you can verify the AI's output on the approval screen."
        )
        for cid in selected_ids:
            case = BENCHMARK_BY_ID[cid]
            with st.expander(f"{case['name']} · expected: {expected_label(case)}"):
                st.caption(f"{case['email']} · GitHub: {case.get('github_username') or '(none)'}")
                st.markdown(case["resume_text"])
        candidates = [
            {
                "candidate_id": cid,
                "name": BENCHMARK_BY_ID[cid]["name"],
                "email": BENCHMARK_BY_ID[cid]["email"],
                "github_username": BENCHMARK_BY_ID[cid].get("github_username") or None,
                "resume_text": BENCHMARK_BY_ID[cid]["resume_text"],
            }
            for cid in selected_ids
        ]
    else:
        c1, c2 = st.columns(2)

        # Using unique `key=` arguments prevents Streamlit duplicate widget ID errors
        with c1:
            with st.container(border=True):
                st.markdown("**Candidate 1 (Strong Match)**")
                c1_name = st.text_input("Name", value="Aarav Sharma", key="c1_n")
                c1_email = st.text_input("Email", value="aarav.sharma@example.com", key="c1_e")
                c1_gh = st.text_input("GitHub Username", value="torvalds", key="c1_g")
                c1_resume = st.text_area(
                    "Resume Summary",
                    value=(
                        "6 years Senior Backend Engineer. Built Spring Boot microservices with "
                        "Apache Kafka, IBM MQ, and PostgreSQL. Led third-party biometric API integrations."
                    ),
                    key="c1_r",
                )

        with c2:
            with st.container(border=True):
                st.markdown("**Candidate 2 (Disqualifier + Invalid GitHub Edge Case)**")
                c2_name = st.text_input("Name", value="Neha Kulkarni", key="c2_n")
                c2_email = st.text_input("Email", value="neha.kulkarni@example.com", key="c2_e")
                c2_gh = st.text_input("GitHub Username", value="nonexistent-user-xyz-99999", key="c2_g")
                c2_resume = st.text_area(
                    "Resume Summary",
                    value=(
                        "4 years Frontend Engineer. Focused on React, TypeScript, Tailwind CSS, "
                        "and WordPress. No backend service or relational database experience."
                    ),
                    key="c2_r",
                )

        candidates = [
            {
                # Distinct IDs so manual entries are never mistaken for benchmark cases
                "candidate_id": "manual-1",
                "name": c1_name,
                "email": c1_email,
                "github_username": c1_gh or None,
                "resume_text": c1_resume,
            },
            {
                "candidate_id": "manual-2",
                "name": c2_name,
                "email": c2_email,
                "github_username": c2_gh or None,
                "resume_text": c2_resume,
            },
        ]

    if st.button(
        f"Run AI Screening Workflow ({len(candidates)} candidates)",
        type="primary",
        use_container_width=True,
        disabled=not candidates,
    ):
        payload = {
            "thread_id": st.session_state.thread_id,
            "job_id": job_id,
            "job_description": jd_text,
            "rubric_chunks": [line.strip() for line in rubric_text.splitlines() if line.strip()],
            "candidates": candidates,
        }

        # st.spinner shows live feedback while FastAPI runs parse_jd -> screen_candidates -> judge
        with st.spinner("Running JD Parser → Qdrant Hybrid RAG → Screening & Judge Audit..."):
            try:
                data = start_screening_workflow(api_url, payload)
                st.session_state.evaluations = data.get("evaluations", [])
                st.session_state.stage = "hitl"
                st.rerun()
            except Exception as e:
                st.error(f"Failed to start workflow: {e}")


# ==============================================================================
# STAGE 2: HUMAN-IN-THE-LOOP (HITL) APPROVAL GATE
# ==============================================================================
elif st.session_state.stage == "hitl":
    st.warning(
        f"**Workflow Paused at HITL Gate (`interrupt()`)** — State is safely checkpointed in "
        f"PostgreSQL under `{st.session_state.thread_id}`. You can even restart the FastAPI "
        f"server right now and click **Approve & Resume** without losing progress."
    )

    approved_ids = []
    badge_colors = {"strong_yes": "green", "yes": "blue", "maybe": "orange", "no": "red"}

    for ev in st.session_state.evaluations:
        cid = ev["candidate_id"]
        rec = ev["recommendation"]
        color = badge_colors.get(rec, "gray")

        with st.container(border=True):
            top_left, top_right = st.columns([4, 1])
            with top_left:
                st.subheader(f"{ev['name']} ({ev['email']})")
                st.markdown(
                    f"Recommendation: :{color}[**{rec.upper()}**]  |  Score: **{ev['score']} / 100**"
                )
                # Visual 0.0–1.0 progress bar for quick recruiter scanning
                st.progress(ev["score"] / 100)
                case = BENCHMARK_BY_ID.get(cid)
                if case:  # benchmark candidate: show its known expected outcome
                    low, high = case["expected_score_range"]
                    hit = ev["recommendation"] in case["expected_recs"] and low <= ev["score"] <= high
                    st.caption(
                        f"Benchmark expectation: {expected_label(case)} → "
                        + ("✅ matches" if hit else "⚠️ differs")
                    )
            with top_right:
                # Pre-check strong_yes / yes candidates, leave maybe / no unchecked
                default_approve = rec in ("strong_yes", "yes")
                if st.checkbox("Approve", value=default_approve, key=f"approve_{cid}"):
                    approved_ids.append(cid)

            s_col, g_col = st.columns(2)
            with s_col:
                st.markdown("**Strengths**")
                for s in ev.get("strengths", []):
                    st.markdown(f"- {s}")
            with g_col:
                st.markdown("**Gaps**")
                for g in ev.get("gaps", []):
                    st.markdown(f"- {g}")

            # Expandable drawer showing exact Qdrant chunk_id + verbatim policy quote
            citations = ev.get("citations", [])
            with st.expander(f"View Verifiable RAG Citations ({len(citations)})"):
                for cit in citations:
                    st.markdown(
                        f"> \"{cit['quote']}\"\n\n"
                        f"— *{cit['source_name']}* (`chunk_id: {cit['chunk_id']}`)"
                    )

    # Invite delivery mode: mock by default; live needs an explicit confirmation
    st.divider()
    live_invites = st.toggle(
        "Send real invites (Google Calendar + Meet + Gmail)",
        value=False,
        help="Off = mock mode: invites are drafted and logged, nothing is sent.",
    )
    live_confirmed = True
    if live_invites:
        st.warning(
            "Live mode creates real Calendar events with Meet links and emails each approved "
            "candidate from the Google account in token.json. Reserved test addresses "
            "(e.g. @example.com) are skipped automatically."
        )
        live_confirmed = st.checkbox("I confirm the approved candidates' email addresses are real and expecting this invite.")
    else:
        st.caption("Mock mode: invites are drafted but not sent.")

    if st.button(
        f"Approve Selected ({len(approved_ids)}) & Resume Workflow"
        + (" (LIVE invites)" if live_invites else ""),
        type="primary",
        use_container_width=True,
        disabled=not live_confirmed,
    ):
        with st.spinner("Resuming from Postgres checkpoint → Parallel GitHub Prep & Scheduling..."):
            try:
                data = resume_screening_workflow(
                    api_url, st.session_state.thread_id, approved_ids, mock_invites=not live_invites
                )
                st.session_state.final_result = data
                st.session_state.stage = "completed"
                st.rerun()
            except Exception as e:
                st.error(f"Failed to resume workflow: {e}")


# ==============================================================================
# STAGE 3: COMPLETED WORKFLOW OUTPUTS (Parallel Worker Results + Errors)
# ==============================================================================
elif st.session_state.stage == "completed":
    res = st.session_state.final_result or {}
    st.success(f"Workflow `{st.session_state.thread_id}` completed successfully!")

    tab1, tab2 = st.tabs(["Interview Prep Packets (GitHub + Resume)", "Scheduled Invites"])

    with tab1:
        packets = res.get("interview_packets", [])
        if not packets:
            st.info("No candidates were approved for interviews.")
        for pkt in packets:
            with st.container(border=True):
                st.subheader(f"Candidate ID: `{pkt['candidate_id']}`")
                st.markdown("**Tailored Technical Questions**")
                for i, q in enumerate(pkt.get("technical_questions", []), 1):
                    st.markdown(f"{i}. {q}")
                st.markdown("**GitHub Highlights**")
                for h in pkt.get("github_highlights", []):
                    st.markdown(f"- {h}")

    with tab2:
        invites = res.get("scheduled_invites", [])
        if not invites:
            st.info("No invites were scheduled.")
        for inv in invites:
            with st.container(border=True):
                st.markdown(
                    f"**To:** {inv['email']} | **Slot:** `{inv['proposed_slot_iso']}` | "
                    f"**Status:** `{inv['status'].upper()}`"
                    + (f" ({inv['delivery'].upper()})" if inv.get("delivery") else "")
                )
                if inv.get("meet_link"):
                    st.markdown(f"**Meet:** {inv['meet_link']}")
                if inv.get("reason"):
                    st.caption(inv["reason"])
                st.markdown(f"**Subject:** {inv['email_subject']}")
                st.text(inv["email_body"])

    # Surfaces non-fatal tool errors (e.g., GitHub 404/403) without crashing the UI
    if res.get("errors"):
        with st.expander(f"Non-Fatal Tool Warnings ({len(res['errors'])})"):
            for err in res["errors"]:
                st.warning(err)

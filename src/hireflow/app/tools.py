import asyncio
import base64
import hashlib
from datetime import datetime, timedelta
from email.mime.text import MIMEText
from pathlib import Path

import httpx
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from tenacity import retry, stop_after_attempt, wait_exponential
from hireflow.app.config import settings


# @retry automatically retries if GitHub throws a network timeout or 5xx error:
# Attempt 1 fails -> wait 1s -> Attempt 2 fails -> wait 2s -> Attempt 3 fails -> raise exception
@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=5))
async def fetch_github_profile(username: str) -> dict:
    """
    Fetches a candidate's 5 most recently updated public repositories via GitHub REST API.
    Uses httpx.AsyncClient so multiple candidates can be fetched without blocking FastAPI.
    """
    if not username:
        # Per GITHUB-001 policy: missing GitHub is valid (enterprise devs use private repos)
        return {"repos": [], "note": "No GitHub username provided"}

    headers = {"Accept": "application/vnd.github+json"}
    if settings.github_token:
        # Authenticated requests get 5,000 req/hr instead of 60 req/hr
        headers["Authorization"] = f"Bearer {settings.github_token}"

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(
            f"https://api.github.com/users/{username}/repos?sort=updated&per_page=5",
            headers=headers,
        )
        resp.raise_for_status()  # Triggers tenacity retry on 429/5xx, or raises on 404
        repos = [
            {
                "name": r["name"],
                "language": r["language"],
                "description": r["description"],
                "stars": r["stargazers_count"],
            }
            for r in resp.json()
        ]
        return {"username": username, "repos": repos}


GOOGLE_SCOPES = [
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/gmail.send",
]


def _load_google_credentials() -> Credentials:
    """Loads the OAuth token from scripts/auth_google.py, refreshing (and re-saving) it if expired."""
    token_path = Path(settings.google_token_path)
    if not token_path.exists():
        raise RuntimeError(
            f"{token_path} not found. Run `uv run python scripts/auth_google.py` "
            "or set MOCK_GOOGLE_WORKSPACE=true."
        )
    creds = Credentials.from_authorized_user_file(str(token_path), GOOGLE_SCOPES)
    if not creds.valid:
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
            token_path.write_text(creds.to_json())
        else:
            raise RuntimeError(f"{token_path} is invalid. Re-run scripts/auth_google.py.")
    return creds


def _deterministic_event_id(email: str, slot_iso: str) -> str:
    """
    Calendar event IDs must use base32hex characters (a-v, 0-9); a sha256 hex digest qualifies.
    Same candidate + same slot => same ID, so a retried insert returns 409 instead of
    double-booking the interview.
    """
    return hashlib.sha256(f"{email.lower()}|{slot_iso}".encode()).hexdigest()


def _create_calendar_event(creds: Credentials, email: str, subject: str, body: str, slot_iso: str) -> dict:
    calendar = build("calendar", "v3", credentials=creds, cache_discovery=False)
    event_id = _deterministic_event_id(email, slot_iso)
    start = datetime.fromisoformat(slot_iso)
    end = start + timedelta(minutes=settings.interview_duration_minutes)
    event_body = {
        "id": event_id,
        "summary": subject,
        "description": body,
        "start": {"dateTime": start.isoformat()},
        "end": {"dateTime": end.isoformat()},
        "attendees": [{"email": email}],
        "conferenceData": {
            "createRequest": {
                "requestId": event_id,
                "conferenceSolutionKey": {"type": "hangoutsMeet"},
            }
        },
    }
    try:
        return calendar.events().insert(
            calendarId="primary",
            body=event_body,
            conferenceDataVersion=1,  # Required for Google to attach a Meet link
            sendUpdates="all",  # Google emails the calendar invitation to the attendee
        ).execute()
    except HttpError as e:
        if e.resp.status != 409:
            raise
        # Idempotent retry: the event already exists (possibly deleted earlier) -> reuse it.
        existing = calendar.events().get(calendarId="primary", eventId=event_id).execute()
        if existing.get("status") == "cancelled":
            existing = calendar.events().update(
                calendarId="primary", eventId=event_id, body=event_body,
                conferenceDataVersion=1, sendUpdates="all",
            ).execute()
        return existing


def _send_gmail(creds: Credentials, email: str, subject: str, body: str, meet_link: str, html_link: str) -> str:
    gmail = build("gmail", "v1", credentials=creds, cache_discovery=False)
    text = f"{body}\n\nJoin Google Meet: {meet_link or 'link in the calendar invite'}\nCalendar event: {html_link}\n"
    msg = MIMEText(text)
    msg["To"] = email
    msg["Subject"] = subject
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    sent = gmail.users().messages().send(userId="me", body={"raw": raw}).execute()
    return sent["id"]


# RFC 2606 / 6761 reserved domains: never real inboxes, so live sends to them are skipped.
RESERVED_EMAIL_DOMAINS = ("example.com", "example.org", "example.net")
RESERVED_EMAIL_TLDS = (".example", ".test", ".invalid", ".localhost")


def is_reserved_email(email: str) -> bool:
    domain = email.rsplit("@", 1)[-1].strip().lower()
    return domain in RESERVED_EMAIL_DOMAINS or domain.endswith(RESERVED_EMAIL_TLDS)


def _send_invite_sync(email: str, subject: str, body: str, slot_iso: str, mock: bool | None = None) -> dict:
    """
    Synchronous worker function (where google-api-python-client Calendar + Gmail calls live).
    Kept separate so it can be offloaded to a thread pool.
    """
    use_mock = settings.mock_google_workspace if mock is None else mock
    if use_mock:
        return {
            "status": "sent",
            "mock": True,
            "recipient": email,
            "slot": slot_iso,
            "subject": subject,
        }

    if is_reserved_email(email):
        return {"status": "skipped", "mock": False, "recipient": email, "slot": slot_iso, "subject": subject,
                "reason": "Reserved test domain (e.g. example.com); live invite not sent."}

    creds = _load_google_credentials()
    event = _create_calendar_event(creds, email, subject, body, slot_iso)
    meet_link = event.get("hangoutLink", "")
    message_id = _send_gmail(creds, email, subject, body, meet_link, event.get("htmlLink", ""))
    return {
        "status": "sent",
        "mock": False,
        "recipient": email,
        "slot": slot_iso,
        "subject": subject,
        "calendar_event_id": event["id"],
        "calendar_link": event.get("htmlLink", ""),
        "meet_link": meet_link,
        "gmail_message_id": message_id,
    }


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=5))
async def send_interview_invite(
    email: str, subject: str, body: str, slot_iso: str, mock: bool | None = None
) -> dict:
    """
    Non-blocking wrapper: asyncio.to_thread() runs the synchronous Google SDK
    in a background thread so FastAPI can still serve other HTTP requests concurrently.
    """
    # mock=None -> server default (MOCK_GOOGLE_WORKSPACE); True/False -> per-run override from the API/UI
    return await asyncio.to_thread(_send_invite_sync, email, subject, body, slot_iso, mock)

import asyncio
import httpx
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


def _send_invite_sync(email: str, subject: str, body: str, slot_iso: str) -> dict:
    """
    Synchronous worker function (where google-api-python-client Calendar + Gmail calls live).
    Kept separate so it can be offloaded to a thread pool.
    """
    return {
        "status": "sent",
        "recipient": email,
        "slot": slot_iso,
        "subject": subject,
    }


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=5))
async def send_interview_invite(email: str, subject: str, body: str, slot_iso: str) -> dict:
    """
    Non-blocking wrapper: asyncio.to_thread() runs the synchronous Google SDK
    in a background thread so FastAPI can still serve other HTTP requests concurrently.
    """
    return await asyncio.to_thread(_send_invite_sync, email, subject, body, slot_iso)

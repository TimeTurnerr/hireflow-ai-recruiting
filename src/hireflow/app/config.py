import os

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Automatically reads values from the .env file (or OS environment variables)
    and validates their data types.
    Example: If LLM_API_KEY is missing from .env, Python immediately raises a
    ValidationError on startup instead of crashing 10 minutes later mid-workflow.
    """
    # Required fields (no default value = app refuses to start if missing)
    llm_api_key: str
    database_url: str

    # Optional fields with safe defaults
    # Changing llm_base_url lets you switch from OpenAI to OpenRouter or local Ollama/vLLM
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    # LLM-as-a-Judge model. Kept separate from the screening model so a model never grades
    # its own output and judge scores stay comparable when the screener changes.
    # Empty = fall back to llm_model.
    llm_judge_model: str = ""
    embedding_model: str = "text-embedding-3-small"
    # Caps completion length. Providers like OpenRouter reserve credit for max_tokens up front,
    # so an uncapped request (16k default) can be rejected even with credits left.
    llm_max_tokens: int = 2048

    # Qdrant Vector DB settings
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str = ""
    qdrant_collection: str = "hireflow_rag"

    # Langfuse Observability (leave empty to disable tracing locally)
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    # Region-specific, e.g. https://cloud.langfuse.com (EU) or https://us.cloud.langfuse.com (US)
    langfuse_base_url: str = "https://cloud.langfuse.com"

    # External Tool Auth
    github_token: str = ""
    google_credentials_path: str = "credentials.json"
    google_token_path: str = "token.json"
    # True = simulate invite dispatch (safe default). False = real Calendar + Meet + Gmail
    # via the OAuth token created by scripts/auth_google.py.
    mock_google_workspace: bool = True
    interview_duration_minutes: int = 45
    # Sender identity used to sign interview invites (avoids "[Your Name]" placeholders)
    recruiter_name: str = "HireFlow Recruiting Team"
    company_name: str = "HireFlow"

    # Tells Pydantic to read from ".env" and ignore unrelated env vars on the machine
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


# Singleton instance imported across the entire app
settings = Settings()

# pydantic-settings reads .env into `settings` but does NOT export it to os.environ.
# The Langfuse SDK (get_client / CallbackHandler) reads its credentials from os.environ,
# so mirror the validated values there. setdefault keeps any real env var taking precedence.
for _key, _value in {
    "LANGFUSE_PUBLIC_KEY": settings.langfuse_public_key,
    "LANGFUSE_SECRET_KEY": settings.langfuse_secret_key,
    "LANGFUSE_BASE_URL": settings.langfuse_base_url,
}.items():
    if _value:
        os.environ.setdefault(_key, _value)

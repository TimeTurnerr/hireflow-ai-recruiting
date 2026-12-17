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
    embedding_model: str = "text-embedding-3-small"

    # Qdrant Vector DB settings
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str = ""
    qdrant_collection: str = "hireflow_rag"

    # Langfuse Observability (leave empty to disable tracing locally)
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = "https://cloud.langfuse.com"

    # External Tool Auth
    github_token: str = ""
    google_credentials_path: str = "credentials.json"
    google_token_path: str = "token.json"

    # Tells Pydantic to read from ".env" and ignore unrelated env vars on the machine
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


# Singleton instance imported across the entire app
settings = Settings()

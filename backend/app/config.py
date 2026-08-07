from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Postgres — asyncpg for the app, psycopg2 for Alembic migrations (sync).
    database_url: str = "postgresql+asyncpg://evalops:evalops_dev_password@localhost:5432/evalops"

    # Redis (used starting Phase 2, defined now so config is centralized)
    redis_url: str = "redis://localhost:6379/0"

    # Judge model (Groq, OpenAI-compatible)
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    groq_base_url: str = "https://api.groq.com/openai/v1"


settings = Settings()

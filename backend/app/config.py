"""Application settings.

Values are read from backend/.env (or from real environment variables).
Secrets (database password, JWT secret, Azure key) live only in .env, never in code.
See CONTRACTS.md section 10 for what each value means.
"""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BACKEND_DIR / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8", extra="ignore")

    APP_NAME: str = "AI Recruitment Platform"

    # --- Database ---
    DATABASE_URL: str  # required
    DB_POOL_SIZE: int = 10

    # --- Authentication ---
    JWT_SECRET: str  # required: a long random string
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 480

    # --- Resumes ---
    MAX_RESUME_MB: int = 15
    RESUME_STORAGE_DIR: Path = BACKEND_DIR / "storage" / "resumes"

    # --- Background worker (CONTRACTS.md section 9) ---
    WORKER_ENABLED: bool = True
    SCREENING_POLL_SECONDS: int = 10
    SCREENING_MAX_PARALLEL: int = 4
    MAX_SCREENING_ATTEMPTS: int = 3
    STUCK_SCREENING_MINUTES: int = 15
    SHUTDOWN_GRACE_SECONDS: int = 30
    TIME_CHECK_SECONDS: int = 300
    OUTCOME_GRACE_MINUTES: int = 30
    MISSED_RESYNC_DELAY_MINUTES: int = 2

    # --- AI ---
    # "azure" = real model on Azure AI Foundry. "fake" = demo/test mode without any AI service.
    AI_PROVIDER: str = "fake"
    AZURE_OPENAI_ENDPOINT: str = ""
    AZURE_OPENAI_API_KEY: str = ""
    AZURE_OPENAI_API_VERSION: str = ""
    AZURE_OPENAI_DEPLOYMENT: str = ""
    AI_TIMEOUT_SECONDS: int = 60  # screening and recommendation
    AI_SHORT_TIMEOUT_SECONDS: int = 20  # slot suggestion and tracking
    AI_MAX_RETRIES: int = 2

    @property
    def max_resume_bytes(self) -> int:
        return self.MAX_RESUME_MB * 1024 * 1024

    @property
    def checkpoint_database_url(self) -> str:
        """LangGraph's checkpointer uses psycopg directly, which expects postgresql://"""
        return self.DATABASE_URL.replace("postgresql+psycopg://", "postgresql://", 1)


settings = Settings()

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "PodMind AI API"
    APP_VERSION: str = "0.1.0"
    APP_ENV: str = "development"
    DEBUG: bool = True

    DATABASE_URL: str = "postgresql+psycopg://podmind:podmind_dev_password@localhost:5439/podmind_db"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    JWT_SECRET_KEY: str = "change-me-in-production-use-a-long-random-string"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 14
    REFRESH_COOKIE_NAME: str = "podmind_refresh_token"
    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: str = "lax"

    YOUTUBE_API_KEY: str = ""
    YOUTUBE_MIN_EPISODE_DURATION_SECONDS: int = 1800

    MONITORING_ENABLED: bool = False
    MONITORING_INTERVAL_HOURS: int = 5
    MANUAL_MONITORING_COOLDOWN_SECONDS: int = 60

    # Phase 4: Whisper Local CPU Transcription
    WHISPER_MODEL: str = "base"
    WHISPER_DEVICE: str = "cpu"
    WHISPER_DOWNLOAD_ENABLED: bool = False
    RSS_AUDIO_TRANSCRIPTION_ENABLED: bool = False
    MAX_AUDIO_FILE_SIZE_MB: int = 100
    MAX_AUDIO_DURATION_SECONDS: int = 7200
    MAX_TRANSCRIPT_FILE_SIZE_MB: int = 5

    # Phase 4: Provider-Independent LLM Analysis
    LLM_PROVIDER: str = "openai_compatible"
    LLM_API_KEY: str = ""
    LLM_BASE_URL: str = "https://api.openai.com/v1"
    LLM_MODEL: str = "gpt-4o-mini"
    LLM_CHAT_MODEL: str = ""
    LLM_CHAT_MAX_TOKENS: int = 1200
    LLM_ANALYSIS_MAX_TOKENS: int = 1536
    LLM_CHAT_TEMPERATURE: float = 0.2
    LLM_TIMEOUT_SECONDS: int = 60
    LLM_MAX_RETRIES: int = 2
    CHAT_RATE_LIMIT_SECONDS: int = 3

    # Phase 4: Sequential Processing Queue
    AUTO_PROCESS_ON_DISCOVERY: bool = False
    AI_ANALYSIS_ENABLED: bool = False
    PROCESSING_MAX_RETRIES: int = 3
    MANUAL_PROCESSING_COOLDOWN_SECONDS: int = 30

    # Phase 6: Personalized Email Digest System (disabled by default)
    EMAIL_ENABLED: bool = False
    EMAIL_SCHEDULER_ENABLED: bool = False
    EMAIL_PROVIDER: str = "smtp"
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = "noreply@podmind.local"
    SMTP_FROM_NAME: str = "PodMind AI"
    SMTP_USE_TLS: bool = True
    EMAIL_MAX_RETRIES: int = 3
    EMAIL_TEST_COOLDOWN_SECONDS: int = 60
    FRONTEND_BASE_URL: str = "http://localhost:5173"

    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()

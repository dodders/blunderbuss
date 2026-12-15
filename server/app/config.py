from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://blunderbuss:blunderbuss@localhost:5432/blunderbuss"
    redis_url: str = "redis://localhost:6379/0"
    cors_origins: list[str] = ["http://localhost:5173"]
    # Signs CSRF tokens. Set a long random value in .env for any real deployment.
    secret_key: str = "dev-only-change-me"
    # Secure cookies are not sent over plain http; turn off only for local http dev.
    cookie_secure: bool = True
    session_days: int = 30
    invite_days: int = 7
    login_max_failures: int = 5
    login_window_s: int = 900
    # Sent in the Chess.com User-Agent as that API asks. Unset: the agent is just the app name.
    contact_email: str | None = None
    sse_heartbeat_s: float = 20.0
    engine_threads: int = 1
    engine_hash_mb: int = 256


def get_settings() -> Settings:
    return Settings()

from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://blunderbuss:blunderbuss@localhost:5432/blunderbuss"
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
    # Stockfish. Depth per preset, MultiPV lines per position, and a cap on the time spent on
    # one position (seconds, 0 = no cap; whichever of depth or time hits first ends the search).
    # A position stopped by the cap is still cached under the preset's depth.
    engine_threads: int = 3
    engine_hash_mb: int = 256
    engine_multipv: int = Field(default=3, ge=1, le=5)
    engine_move_time_s: float = Field(default=5.0, ge=0)
    engine_depth_quick: int = Field(default=14, ge=1, le=40)
    engine_depth_standard: int = Field(default=18, ge=1, le=40)
    engine_depth_deep: int = Field(default=22, ge=1, le=40)
    # Preset used when a request or a user's preferences do not name one.
    default_preset: Literal["quick", "standard", "deep"] = "quick"

    def preset_depths(self) -> dict[str, int]:
        return {
            "quick": self.engine_depth_quick,
            "standard": self.engine_depth_standard,
            "deep": self.engine_depth_deep,
        }


def get_settings() -> Settings:
    return Settings()

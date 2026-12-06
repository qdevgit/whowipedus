"""Settings from environment variables. See .env.example."""

import os
from collections.abc import Mapping
from dataclasses import dataclass

REQUIRED = ("WCL_CLIENT_ID", "WCL_CLIENT_SECRET")


@dataclass(frozen=True, slots=True)
class Settings:
    wcl_client_id: str
    wcl_client_secret: str
    discord_token: str | None = None
    telegram_token: str | None = None
    anthropic_api_key: str | None = None
    gemini_api_key: str | None = None
    openai_api_key: str | None = None


def load_settings(env: Mapping[str, str] = os.environ) -> Settings:
    """Read settings from env. Empty values count as unset; missing required ones exit."""
    missing = [name for name in REQUIRED if not env.get(name)]
    if missing:
        raise SystemExit(f"Missing required environment variables: {', '.join(missing)}")
    return Settings(
        wcl_client_id=env["WCL_CLIENT_ID"],
        wcl_client_secret=env["WCL_CLIENT_SECRET"],
        discord_token=env.get("DISCORD_TOKEN") or None,
        telegram_token=env.get("TELEGRAM_TOKEN") or None,
        anthropic_api_key=env.get("ANTHROPIC_API_KEY") or None,
        gemini_api_key=env.get("GEMINI_API_KEY") or None,
        openai_api_key=env.get("OPENAI_API_KEY") or None,
    )

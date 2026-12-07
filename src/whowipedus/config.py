"""Settings from environment variables. See .env.example."""

import logging
import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

REQUIRED = ("WCL_CLIENT_ID", "WCL_CLIENT_SECRET")
DEFAULT_LOG_FILE = Path("whowipedus.log")  # relative to the directory the app is started from
DEFAULT_LOG_LEVEL = "INFO"


@dataclass(frozen=True, slots=True)
class DiscordSettings:
    token: str
    channel_id: int  # the only channel where /check works


@dataclass(frozen=True, slots=True)
class Settings:
    wcl_client_id: str
    wcl_client_secret: str
    discord: DiscordSettings | None = None
    telegram_token: str | None = None
    anthropic_api_key: str | None = None
    gemini_api_key: str | None = None
    openai_api_key: str | None = None
    log_file: Path = DEFAULT_LOG_FILE
    log_level: str = DEFAULT_LOG_LEVEL


def load_settings(env: Mapping[str, str] = os.environ) -> Settings:
    """Read settings from env. Empty values count as unset; missing or invalid ones exit."""
    missing = [name for name in REQUIRED if not env.get(name)]
    if missing:
        raise SystemExit(f"Missing required environment variables: {', '.join(missing)}")
    return Settings(
        wcl_client_id=env["WCL_CLIENT_ID"],
        wcl_client_secret=env["WCL_CLIENT_SECRET"],
        discord=_discord_settings(env),
        telegram_token=env.get("TELEGRAM_TOKEN") or None,
        anthropic_api_key=env.get("ANTHROPIC_API_KEY") or None,
        gemini_api_key=env.get("GEMINI_API_KEY") or None,
        openai_api_key=env.get("OPENAI_API_KEY") or None,
        log_file=Path(env.get("LOG_FILE") or DEFAULT_LOG_FILE),
        log_level=_log_level(env),
    )


def _log_level(env: Mapping[str, str]) -> str:
    level = (env.get("LOG_LEVEL") or DEFAULT_LOG_LEVEL).upper()
    if level not in logging.getLevelNamesMapping():
        raise SystemExit(f"LOG_LEVEL must be one of DEBUG, INFO, WARNING, ERROR, CRITICAL: {level}")
    return level


def _discord_settings(env: Mapping[str, str]) -> DiscordSettings | None:
    """None when DISCORD_TOKEN is unset. With a token, DISCORD_CHANNEL_ID is required."""
    token = env.get("DISCORD_TOKEN")
    if not token:
        return None
    return DiscordSettings(
        token=token,
        channel_id=_discord_id(env, "DISCORD_CHANNEL_ID", "the channel where /check works"),
    )


def _discord_id(env: Mapping[str, str], name: str, what: str) -> int:
    try:
        return int(env.get(name, ""))
    except ValueError:
        raise SystemExit(f"{name} must be the numeric ID of {what}.") from None

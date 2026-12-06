from pathlib import Path

import pytest

from whowipedus.config import DiscordSettings, Settings, load_settings

WCL = {"WCL_CLIENT_ID": "id", "WCL_CLIENT_SECRET": "secret"}


def test_reads_required_and_optional_values() -> None:
    env = {**WCL, "DISCORD_TOKEN": "discord", "DISCORD_CHANNEL_ID": "123", "OPENAI_API_KEY": ""}

    assert load_settings(env) == Settings(
        wcl_client_id="id",
        wcl_client_secret="secret",
        discord=DiscordSettings(token="discord", channel_id=123),
    )


def test_names_missing_required_values() -> None:
    with pytest.raises(SystemExit, match="WCL_CLIENT_SECRET"):
        load_settings({"WCL_CLIENT_ID": "id"})


def test_reads_log_settings() -> None:
    settings = load_settings({**WCL, "LOG_FILE": "logs/bot.log", "LOG_LEVEL": "debug"})

    assert (settings.log_file, settings.log_level) == (Path("logs/bot.log"), "DEBUG")


def test_rejects_unknown_log_level() -> None:
    with pytest.raises(SystemExit, match="LOG_LEVEL"):
        load_settings({**WCL, "LOG_LEVEL": "loud"})


@pytest.mark.parametrize("channel_id", [None, "", "general"])
def test_discord_token_needs_a_numeric_channel_id(channel_id: str | None) -> None:
    env = {**WCL, "DISCORD_TOKEN": "discord"}
    if channel_id is not None:
        env["DISCORD_CHANNEL_ID"] = channel_id

    with pytest.raises(SystemExit, match="DISCORD_CHANNEL_ID"):
        load_settings(env)

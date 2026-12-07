import pytest

from whowipedus.__main__ import check_channels, parse_args
from whowipedus.config import DiscordSettings, Settings


def test_runs_the_bot_without_a_command() -> None:
    assert parse_args([]).command is None
    assert parse_args(["bot"]).command == "bot"


def test_check_takes_a_link_and_an_optional_question() -> None:
    args = parse_args(
        ["check", "https://www.warcraftlogs.com/reports/abc?fight=1", "--question", "Why?"]
    )

    assert (args.command, args.url, args.question) == (
        "check",
        "https://www.warcraftlogs.com/reports/abc?fight=1",
        "Why?",
    )


def test_prompt_takes_a_link_and_an_optional_question() -> None:
    args = parse_args(["prompt", "https://www.warcraftlogs.com/reports/abc?fight=1"])

    assert (args.command, args.url, args.question) == (
        "prompt",
        "https://www.warcraftlogs.com/reports/abc?fight=1",
        None,
    )


def test_the_bot_needs_discord_and_refuses_the_telegram_stub() -> None:
    discord = DiscordSettings(token="token", channel_id=1)
    check_channels(Settings(wcl_client_id="id", wcl_client_secret="secret", discord=discord))

    with pytest.raises(SystemExit, match="No channel configured"):
        check_channels(Settings(wcl_client_id="id", wcl_client_secret="secret"))
    with pytest.raises(SystemExit, match="unset TELEGRAM_TOKEN"):
        check_channels(
            Settings(
                wcl_client_id="id", wcl_client_secret="secret", discord=discord, telegram_token="t"
            )
        )

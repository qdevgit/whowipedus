from whowipedus.__main__ import parse_args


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

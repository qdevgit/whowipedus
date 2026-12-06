import pytest

pytest.importorskip("markdown_it")

from whowipedus.channels.discord_markdown import to_discord

SUPPORTED = """\
# Ula'tek

## Summary

Some **bold**, *italic*, ~~gone~~ and `code`, see [the log](https://example.com/log).

- one
- two
  - nested

1. first
2. second

> quoted

```python
x = 1
```"""


def test_keeps_markdown_that_discord_shows() -> None:
    assert to_discord(SUPPORTED) == (SUPPORTED, [])


def test_converts_what_discord_cannot_show() -> None:
    text, notes = to_discord(
        "#### Deep\n\n"
        "| Player | Deaths |\n|---|---|\n| Ann | 2 |\n\n"
        "***\n\n"
        "__strong__ and _em_ and ![map](https://example.com/map.png)\n\n"
        "    indented code\n"
    )

    assert text == (
        "**Deep**\n\n"
        "```\nPlayer | Deaths\n-------|-------\nAnn    | 2\n```\n\n"
        "**strong** and *em* and [map](https://example.com/map.png)\n\n"
        "```\nindented code\n```"
    )
    assert notes == [
        "level 4-6 headings → bold: 1",
        "tables → code blocks: 1",
        "indented code → code blocks: 1",
        "images → links: 1",
        "horizontal rules dropped: 1",
    ]


def test_unwraps_an_answer_wrapped_in_a_markdown_block() -> None:
    assert to_discord("```markdown\n# Title\n\n- a\n```") == (
        "# Title\n\n- a",
        ["unwrapped a ```markdown block"],
    )


def test_escapes_formatting_characters_but_not_urls() -> None:
    text, _ = to_discord("Ann_Bee took 2*3 hits, see https://example.com/a_b?fight=1")

    assert text == r"Ann\_Bee took 2\*3 hits, see https://example.com/a_b?fight=1"


def test_keeps_line_breaks_and_bare_links() -> None:
    assert to_discord("Line one\nLine two <https://example.com>")[0] == (
        "Line one\nLine two https://example.com"
    )


def test_keeps_blank_lines_only_where_the_source_had_them() -> None:
    text = "**Summary**\n- a\n- b\n\n1. one\n\n2. two\n### Next\nText"

    assert to_discord(text)[0] == text


def test_reports_plain_text() -> None:
    assert to_discord("Just text.") == ("Just text.", ["no Markdown formatting found"])

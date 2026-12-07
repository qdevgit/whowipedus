"""Code in Discord's Markdown: code blocks and inline code."""

import re


def code_block(code: str, info: str = "") -> str:
    return f"```{info}\n{code.rstrip(chr(10))}\n```"


def code_span(code: str) -> str:
    ticks = "`" * (max(map(len, re.findall("`+", code)), default=0) + 1)
    pad = " " if code.startswith("`") or code.endswith("`") else ""
    return f"{ticks}{pad}{code}{pad}{ticks}"

"""Inline content: text, emphasis, inline code and links, with what Discord would misread
escaped."""

import re

from markdown_it.tree import SyntaxTreeNode

from whowipedus.channels.discord.markdown.code import code_span

URL_SPLIT = re.compile(r"(https?://\S+)")
SPECIAL = re.compile(r"([\\*_~`|])")
BREAK_TAG = re.compile(r"<br\s*/?>", re.IGNORECASE)


def inline(node: SyntaxTreeNode) -> str:
    return "".join(map(_span, node.children))


def _span(node: SyntaxTreeNode) -> str:
    match node.type:
        case "text":
            return escape(node.content)
        case "softbreak" | "hardbreak":
            return "\n"
        case "strong":
            return f"**{inline(node)}**"
        case "em":
            return f"*{inline(node)}*"
        case "s":
            return f"~~{inline(node)}~~"
        case "code_inline":
            return code_span(node.content)
        case "link":
            return _link(inline(node), str(node.attrs["href"]))
        case "image":
            return _link(escape(plain(node)), str(node.attrs["src"]))
        case "html_inline":
            return "\n" if BREAK_TAG.fullmatch(node.content) else node.content
        case _:
            return inline(node) if node.children else escape(node.content)


def _link(text: str, url: str) -> str:
    """A masked link, or the bare URL when the link text is the URL itself."""
    return url if text == url else f"[{text}]({url})"


def plain(node: SyntaxTreeNode) -> str:
    """The text of a node without any formatting."""
    if node.type in ("text", "code_inline", "html_inline"):
        return node.content
    if node.type in ("softbreak", "hardbreak"):
        return " "
    return "".join(map(plain, node.children))


def escape(text: str) -> str:
    """Escape what Discord would read as formatting, except in URLs, which Discord links as is."""
    pieces = URL_SPLIT.split(text)
    return "".join(
        piece if index % 2 else SPECIAL.sub(r"\\\1", piece) for index, piece in enumerate(pieces)
    )

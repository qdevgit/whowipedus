"""Markdown for Discord: parse an answer as Markdown and re-render it in the subset Discord shows.

Part of the Discord channel: only channels/discord.py imports it. Needs the `discord` extra.

The answer is parsed as CommonMark with GFM tables and strikethrough. Discord shows headings up
to ###, bold, italics, strikethrough, inline code, code blocks, quotes, lists and masked links,
so those are written back as they are. Everything else is rewritten to keep its look:
- level 4 to 6 headings become bold lines;
- tables become code blocks with aligned columns;
- indented code becomes a fenced code block;
- images become links;
- horizontal rules are dropped (headings already separate sections);
- `__bold__` becomes `**bold**`, since Discord reads `__` as underline;
- an answer wrapped whole in a ```markdown block is unwrapped.
Characters that Discord would read as formatting in plain text are escaped, except in URLs.
"""

import re
from collections import Counter
from collections.abc import Sequence
from itertools import pairwise

from markdown_it import MarkdownIt
from markdown_it.tree import SyntaxTreeNode

MAX_HEADING_LEVEL = 3
MARKDOWN_FENCE_INFOS = frozenset({"markdown", "md"})
PLAIN_TEXT_NODES = frozenset({"root", "paragraph", "inline", "text", "softbreak", "hardbreak"})
CONVERSIONS = (
    ("deep_heading", "level 4-6 headings → bold"),
    ("table", "tables → code blocks"),
    ("code_block", "indented code → code blocks"),
    ("image", "images → links"),
    ("hr", "horizontal rules dropped"),
    ("html", "HTML kept as text"),
)
URL_SPLIT = re.compile(r"(https?://\S+)")
SPECIAL = re.compile(r"([\\*_~`|])")
BREAK_TAG = re.compile(r"<br\s*/?>", re.IGNORECASE)
TABLE_SEPARATOR = " | "


def to_discord(markdown: str) -> tuple[str, list[str]]:
    """The answer in the Markdown Discord shows, and notes on what was checked and converted."""
    tree, notes = parse(markdown)
    return blocks(tree.children).strip(), notes + conversions(tree)


def parse(markdown: str) -> tuple[SyntaxTreeNode, list[str]]:
    parser = MarkdownIt("commonmark", {"html": True}).enable(["table", "strikethrough"])
    tree = SyntaxTreeNode(parser.parse(markdown))
    only = tree.children[0] if len(tree.children) == 1 else None
    if only and only.type == "fence" and only.info.strip().lower() in MARKDOWN_FENCE_INFOS:
        return SyntaxTreeNode(parser.parse(only.content)), ["unwrapped a ```markdown block"]
    return tree, []


def conversions(tree: SyntaxTreeNode) -> list[str]:
    """What Discord can't show as is, counted by kind."""
    kinds = Counter(kind(node) for node in tree.walk())
    if kinds.keys() <= PLAIN_TEXT_NODES:
        return ["no Markdown formatting found"]
    return [f"{label}: {kinds[name]}" for name, label in CONVERSIONS if kinds[name]]


def kind(node: SyntaxTreeNode) -> str:
    if node.type == "heading" and int(node.tag[1:]) > MAX_HEADING_LEVEL:
        return "deep_heading"
    if node.type in ("html_block", "html_inline"):
        return "html"
    return node.type


# Blocks.


def blocks(nodes: Sequence[SyntaxTreeNode], gap: str = "\n\n") -> str:
    return joined([(node, block(node)) for node in nodes], gap)


def joined(rendered: list[tuple[SyntaxTreeNode, str]], gap: str) -> str:
    """Join rendered blocks with `gap` where the source had a blank line between them, and
    with a plain line break where it didn't. Blocks rendered as nothing are left out."""
    kept = [(node, text) for node, text in rendered if text]
    parts = [kept[0][1]] if kept else []
    for (before, _), (node, text) in pairwise(kept):
        parts += ["\n" if adjacent(before, node) else gap, text]
    return "".join(parts)


def adjacent(before: SyntaxTreeNode, after: SyntaxTreeNode) -> bool:
    """Whether `after` starts on the line right after `before` ends in the source."""
    start = after.map
    return start is not None and start[0] <= content_end(before)


def content_end(node: SyntaxTreeNode) -> int:
    """The line after a block's last line of content. A list's own line range also covers the
    blank line after it, so look at its last child instead."""
    last = next((child for child in reversed(node.children) if child.map), None)
    if last is not None:
        return content_end(last)
    return node.map[1] if node.map else 0


def block(node: SyntaxTreeNode) -> str:
    match node.type:
        case "heading":
            level = int(node.tag[1:])
            text = inline(node.children[0])
            return f"{'#' * level} {text}" if level <= MAX_HEADING_LEVEL else f"**{text}**"
        case "paragraph":
            return inline(node.children[0])
        case "bullet_list" | "ordered_list":
            return list_items(node)
        case "blockquote":
            return "\n".join(f"> {line}" for line in blocks(node.children, "\n").split("\n"))
        case "fence" | "code_block":
            return code_block(node.content, node.info.strip())
        case "table":
            return table(node)
        case "html_block":
            return node.content.strip()
        case _:  # hr, and anything else Discord has no form for
            return ""


def list_items(node: SyntaxTreeNode) -> str:
    ordered = node.type == "ordered_list"
    start = int(node.attrs.get("start", 1)) if ordered else 1
    items = []
    for number, item in enumerate(node.children, start):
        marker = f"{number}." if ordered else "-"
        body = blocks(item.children, "\n")
        items.append((item, f"{marker} {indent_rest(body, ' ' * (len(marker) + 1))}"))
    return joined(items, "\n\n")


def indent_rest(text: str, pad: str) -> str:
    """Indent every line but the first, so it stays inside its list item."""
    first, *rest = text.split("\n")
    return "\n".join([first, *(pad + line if line else line for line in rest)])


def code_block(code: str, info: str = "") -> str:
    return f"```{info}\n{code.rstrip(chr(10))}\n```"


def table(node: SyntaxTreeNode) -> str:
    """A table as a code block, with its columns aligned and a rule under the header."""
    sections = node.children
    rows = [[plain(cell) for cell in row.children] for part in sections for row in part.children]
    columns = max(map(len, rows), default=0)
    widths = [max(len(row[i]) for row in rows if i < len(row)) for i in range(columns)]
    lines = [table_row(row, widths) for row in rows]
    header_rows = len(sections[0].children) if sections and sections[0].type == "thead" else 0
    rule = "-|-".join("-" * width for width in widths)
    return code_block("\n".join([*lines[:header_rows], rule, *lines[header_rows:]]))


def table_row(cells: list[str], widths: list[int]) -> str:
    """Cells padded to their column's width. A short row leaves its last columns empty."""
    padded = (cell.ljust(width) for cell, width in zip(cells, widths, strict=False))
    return TABLE_SEPARATOR.join(padded).rstrip()


# Inline content.


def inline(node: SyntaxTreeNode) -> str:
    return "".join(map(span, node.children))


def span(node: SyntaxTreeNode) -> str:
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
            return link(inline(node), str(node.attrs["href"]))
        case "image":
            return link(escape(plain(node)), str(node.attrs["src"]))
        case "html_inline":
            return "\n" if BREAK_TAG.fullmatch(node.content) else node.content
        case _:
            return inline(node) if node.children else escape(node.content)


def link(text: str, url: str) -> str:
    """A masked link, or the bare URL when the link text is the URL itself."""
    return url if text == url else f"[{text}]({url})"


def code_span(code: str) -> str:
    ticks = "`" * (max(map(len, re.findall("`+", code)), default=0) + 1)
    pad = " " if code.startswith("`") or code.endswith("`") else ""
    return f"{ticks}{pad}{code}{pad}{ticks}"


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

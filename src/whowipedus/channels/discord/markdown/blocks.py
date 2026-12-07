"""Blocks: headings, paragraphs, lists, quotes and code, written in the Markdown Discord shows."""

from collections.abc import Sequence
from itertools import pairwise

from markdown_it.tree import SyntaxTreeNode

from whowipedus.channels.discord.markdown.code import code_block
from whowipedus.channels.discord.markdown.inline import inline
from whowipedus.channels.discord.markdown.tables import table

MAX_HEADING_LEVEL = 3


def blocks(nodes: Sequence[SyntaxTreeNode], gap: str = "\n\n") -> str:
    return _joined([(node, _block(node)) for node in nodes], gap)


def _joined(rendered: list[tuple[SyntaxTreeNode, str]], gap: str) -> str:
    """Join rendered blocks with `gap` where the source had a blank line between them, and
    with a plain line break where it didn't. Blocks rendered as nothing are left out."""
    kept = [(node, text) for node, text in rendered if text]
    parts = [kept[0][1]] if kept else []
    for (before, _), (node, text) in pairwise(kept):
        parts += ["\n" if _adjacent(before, node) else gap, text]
    return "".join(parts)


def _adjacent(before: SyntaxTreeNode, after: SyntaxTreeNode) -> bool:
    """Whether `after` starts on the line right after `before` ends in the source."""
    start = after.map
    return start is not None and start[0] <= _content_end(before)


def _content_end(node: SyntaxTreeNode) -> int:
    """The line after a block's last line of content. A list's own line range also covers the
    blank line after it, so look at its last child instead."""
    last = next((child for child in reversed(node.children) if child.map), None)
    if last is not None:
        return _content_end(last)
    return node.map[1] if node.map else 0


def _block(node: SyntaxTreeNode) -> str:
    match node.type:
        case "heading":
            level = int(node.tag[1:])
            text = inline(node.children[0])
            return f"{'#' * level} {text}" if level <= MAX_HEADING_LEVEL else f"**{text}**"
        case "paragraph":
            return inline(node.children[0])
        case "bullet_list" | "ordered_list":
            return _list_items(node)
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


def _list_items(node: SyntaxTreeNode) -> str:
    ordered = node.type == "ordered_list"
    start = int(node.attrs.get("start", 1)) if ordered else 1
    items = []
    for number, item in enumerate(node.children, start):
        marker = f"{number}." if ordered else "-"
        body = blocks(item.children, "\n")
        items.append((item, f"{marker} {_indent_rest(body, ' ' * (len(marker) + 1))}"))
    return _joined(items, "\n\n")


def _indent_rest(text: str, pad: str) -> str:
    """Indent every line but the first, so it stays inside its list item."""
    first, *rest = text.split("\n")
    return "\n".join([first, *(pad + line if line else line for line in rest)])

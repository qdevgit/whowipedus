"""Convert a whole answer to Discord's Markdown, and note what had to be converted."""

from collections import Counter

from markdown_it import MarkdownIt
from markdown_it.tree import SyntaxTreeNode

from whowipedus.channels.discord.markdown.blocks import MAX_HEADING_LEVEL, blocks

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


def to_discord(markdown: str) -> tuple[str, list[str]]:
    """The answer in the Markdown Discord shows, and notes on what was checked and converted."""
    tree, notes = _parse(markdown)
    return blocks(tree.children).strip(), notes + _conversions(tree)


def _parse(markdown: str) -> tuple[SyntaxTreeNode, list[str]]:
    parser = MarkdownIt("commonmark", {"html": True}).enable(["table", "strikethrough"])
    tree = SyntaxTreeNode(parser.parse(markdown))
    only = tree.children[0] if len(tree.children) == 1 else None
    if only and only.type == "fence" and only.info.strip().lower() in MARKDOWN_FENCE_INFOS:
        return SyntaxTreeNode(parser.parse(only.content)), ["unwrapped a ```markdown block"]
    return tree, []


def _conversions(tree: SyntaxTreeNode) -> list[str]:
    """What Discord can't show as is, counted by kind."""
    kinds = Counter(_kind(node) for node in tree.walk())
    if kinds.keys() <= PLAIN_TEXT_NODES:
        return ["no Markdown formatting found"]
    return [f"{label}: {kinds[name]}" for name, label in CONVERSIONS if kinds[name]]


def _kind(node: SyntaxTreeNode) -> str:
    if node.type == "heading" and int(node.tag[1:]) > MAX_HEADING_LEVEL:
        return "deep_heading"
    if node.type in ("html_block", "html_inline"):
        return "html"
    return node.type

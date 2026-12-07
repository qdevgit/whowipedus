"""Tables, which Discord doesn't show: rewritten as code blocks with aligned columns."""

from markdown_it.tree import SyntaxTreeNode

from whowipedus.channels.discord.markdown.code import code_block
from whowipedus.channels.discord.markdown.inline import plain

TABLE_SEPARATOR = " | "


def table(node: SyntaxTreeNode) -> str:
    """A table as a code block, with its columns aligned and a rule under the header."""
    sections = node.children
    rows = [[plain(cell) for cell in row.children] for part in sections for row in part.children]
    columns = max(map(len, rows), default=0)
    widths = [max(len(row[i]) for row in rows if i < len(row)) for i in range(columns)]
    lines = [_table_row(row, widths) for row in rows]
    header_rows = len(sections[0].children) if sections and sections[0].type == "thead" else 0
    rule = "-|-".join("-" * width for width in widths)
    return code_block("\n".join([*lines[:header_rows], rule, *lines[header_rows:]]))


def _table_row(cells: list[str], widths: list[int]) -> str:
    """Cells padded to their column's width. A short row leaves its last columns empty."""
    padded = (cell.ljust(width) for cell, width in zip(cells, widths, strict=False))
    return TABLE_SEPARATOR.join(padded).rstrip()

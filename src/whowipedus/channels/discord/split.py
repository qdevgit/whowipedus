"""Split a message to fit Discord's message limit, without breaking a code block."""

import re

MESSAGE_LIMIT = 2000
FENCE = "```"
# A code block's fence line. A block inside a quote or a list item has the quote markers, the
# list marker or the indentation in front of its fence: group 1.
FENCE_LINE = re.compile(r"((?:[ ]*(?:>|[-+*](?= )|\d{1,9}[.)](?= )))*[ ]*)```")


def split_message(text: str, limit: int = MESSAGE_LIMIT) -> list[str]:
    """Split text into chunks of at most `limit` characters, at line breaks where possible.

    A code block cut in two is closed at the end of one chunk and reopened in the next, so both
    halves still show as code. That holds for a block in a quote or a list item too.
    """
    chunks: list[str] = []
    rest = text.strip()
    while len(rest) > limit:
        chunk, rest = _first_chunk(rest, limit)
        chunks.append(chunk)
    return [*chunks, rest] if rest else chunks


def _first_chunk(text: str, limit: int) -> tuple[str, str]:
    """The first chunk of `text`, and the text left for the next ones, which is always shorter
    than `text`. A code block left open at the cut is closed, and reopened in what is left."""
    cut = _chunk_end(text, limit)
    chunk, rest = text[:cut], text[cut:].lstrip("\n")
    if (fence := _open_fence(chunk)) is not None:
        chunk, rest = chunk + _closing(fence), f"{_reopening(fence)}\n{rest}"
    if 0 < len(chunk) <= limit and len(rest) < len(text):
        return chunk, rest
    # A code block's opening line is too long for a chunk: cut anywhere, so the loop ends.
    return text[:limit], text[limit:].lstrip("\n")


def _chunk_end(text: str, limit: int) -> int:
    """Where the first chunk of `text` ends: at the last line break within `limit` that leaves
    room to close the code block it leaves open, if any.

    A chunk that would end on a block's opening line, with none of its code, ends before the
    block instead. When the block starts the text, its first line of code is too long for a
    chunk, so the chunk ends inside that line.
    """
    cut = _cut_point(text, limit)
    fence = _open_fence(text[:cut])
    if fence is None:
        return cut
    cut = _cut_point(text, limit - len(_closing(fence)))
    fence = _open_fence(text[:cut])
    if fence is None or text[:cut].rpartition("\n")[2] != fence:
        return cut
    start = cut - len(fence)
    return start - 1 if start > 0 else limit - len(_closing(fence))


def _cut_point(text: str, limit: int) -> int:
    """Where to cut: the last line break within `limit`, or `limit` if there is none."""
    cut = text.rfind("\n", 0, limit + 1)
    return cut if cut > 0 else limit


def _open_fence(text: str) -> str | None:
    """The opening line of a code block that `text` leaves open, if any."""
    opening: str | None = None
    for line in text.split("\n"):
        if FENCE_LINE.match(line):
            opening = None if opening else line
    return opening


def _closing(opening: str) -> str:
    """The line break and line that close the code block `opening` opened."""
    return f"\n{_indentation(opening)}{FENCE}"


def _reopening(opening: str) -> str:
    """`opening` as the first line of the next chunk, without the list marker it may have."""
    prefix = _indentation(opening)
    return prefix + opening[len(prefix) :]


def _indentation(opening: str) -> str:
    """What goes in front of each line in the code block `opening` opens: the quote markers and
    indentation in front of its fence, with a list marker turned into spaces."""
    match = FENCE_LINE.match(opening)
    return re.sub(r"[^ >]", " ", match[1]) if match else ""

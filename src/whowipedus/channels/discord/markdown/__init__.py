"""Markdown for Discord: parse an answer as Markdown and re-render it in the subset Discord shows.

Part of the Discord channel. Needs the `discord` extra.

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

Modules, each importing only those below it: convert (`to_discord`), blocks, tables, inline
(`escape`), code.
"""

from whowipedus.channels.discord.markdown.convert import to_discord
from whowipedus.channels.discord.markdown.inline import escape

__all__ = ["escape", "to_discord"]

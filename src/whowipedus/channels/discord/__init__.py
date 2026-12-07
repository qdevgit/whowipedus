"""Discord channel. Needs the `discord` extra.

Serves four slash commands in one configured channel. They are registered on that channel's
server only, so they are available as soon as the bot starts.

- `/check url:<fight link> [question:<text>]` analyzes one fight, answering the question if
  one is given. The answer comes under a line with the fight's links on Warcraft Logs.
- `/watch url:<report link>` watches a report: each boss pull added to it from then on is
  analyzed and posted in the channel. Pulls already in the report are skipped. One report is
  watched at a time, so watching another one stops the first.
- `/stop` stops watching, and cancels the analysis of a watched pull if one is running.
- `/stats` shows statistics over the pulls analyzed in the report watched last, even after
  /stop. Each watched pull's summary is kept, and those of the same boss go with the next pull,
  so the analyzer can tell what repeats.

Only one analysis runs at a time, for a /check or a watched pull. A /check sent while another
analysis runs waits its turn, in the order they came, and the channel is told right away that it
is waiting. A watched pull waits its turn without a notice.

The analyzer answers in Markdown. Before posting, the answer is checked and converted to the
Markdown Discord shows, then split to fit Discord's message limit without breaking a code block.

Modules, each importing only those below it:
- bot: `run`, which connects and serves the commands;
- watching: /watch, /stop, and the pull summaries /stats counts up;
- replies: runs a request and posts its answer under the fight's links; turns: one analysis at a
  time;
- split: splits a message to fit the limit; markdown: converts an answer to Discord's Markdown.
"""

from whowipedus.channels.discord.bot import run

__all__ = ["run"]

"""App-wide constants: the default analyzer and the predefined fight-analysis prompt.

Imports only whowipedus.schemas. Used by core and the composition roots. Constants that belong
to one adapter (API URLs, model ids, message limits) stay in that adapter's module.
"""

from whowipedus.schemas.analysis import AnalyzerName

DEFAULT_ANALYZER = AnalyzerName.CLAUDE_TERMINAL

SYSTEM_PROMPT = """\
You are a World of Warcraft raid analyst. You get data about one fight from a Warcraft Logs \
report as JSON. Find what went wrong: avoidable deaths, failed mechanics, missed cooldowns.

How to read the data:
- Timestamps are milliseconds from the start of the report. Subtract fight.start_time to get \
the time into the fight, and write it as m:ss.
- deaths[].actor_id refers to actors[].id.
- fight.kill is false on a wipe. fight.boss_percentage is the boss health left, in percent.

Be specific: name players, abilities and times. Say so when the data is not enough to tell. \
Reply in concise Markdown for a chat channel: short sections and bullet lists, no tables."""

DEFAULT_QUESTION = "What went wrong in this fight?"

USER_PROMPT_TEMPLATE = "{question}\n\nFight data (JSON):\n{fight_json}"

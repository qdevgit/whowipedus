"""Turn fetched fight data into a provider-neutral prompt."""

import json
from dataclasses import asdict

from whowipedus.schemas.analysis import Prompt
from whowipedus.schemas.logs import FightData

SYSTEM_PROMPT = """\
You are a World of Warcraft raid analyst. You get data about one fight from a Warcraft Logs \
report. Find what went wrong: avoidable deaths, failed mechanics, missed cooldowns. Be specific: \
name players, abilities and timestamps. Be concise."""

DEFAULT_QUESTION = "What went wrong in this fight?"


def build_prompt(data: FightData, question: str | None = None) -> Prompt:
    payload = json.dumps(asdict(data), separators=(",", ":"))
    return Prompt(
        system=SYSTEM_PROMPT,
        user=f"{question or DEFAULT_QUESTION}\n\nFight data (JSON):\n{payload}",
    )

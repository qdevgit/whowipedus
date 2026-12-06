"""Turn fetched fight data into a provider-neutral prompt. The prompt text is in constants."""

import json
from dataclasses import asdict

from whowipedus.constants import DEFAULT_QUESTION, SYSTEM_PROMPT, USER_PROMPT_TEMPLATE
from whowipedus.schemas.analysis import Prompt
from whowipedus.schemas.logs import FightData


def build_prompt(data: FightData, question: str | None = None) -> Prompt:
    fight_json = json.dumps(asdict(data), ensure_ascii=False, separators=(",", ":"))
    return Prompt(
        system=SYSTEM_PROMPT,
        user=USER_PROMPT_TEMPLATE.format(
            question=question or DEFAULT_QUESTION, fight_json=fight_json
        ),
    )

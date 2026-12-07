"""Turn fetched fight data into a provider-neutral prompt. The prompt text is in constants."""

import json
from collections.abc import Sequence
from dataclasses import asdict
from typing import Any

from whowipedus.constants import (
    DEFAULT_QUESTION,
    PREVIOUS_PULLS_TEMPLATE,
    REFERENCE_TEMPLATE,
    SYSTEM_PROMPT,
    USER_PROMPT_TEMPLATE,
)
from whowipedus.schemas.analysis import Prompt
from whowipedus.schemas.logs import FightData
from whowipedus.schemas.pulls import PullSummary
from whowipedus.schemas.reference import ReferenceComparison

# Earlier pulls are of the fight's own boss and difficulty, so these would only repeat it.
SAME_FOR_EVERY_PULL = frozenset({"fight_id", "encounter_id", "boss", "difficulty"})


def build_prompt(
    data: FightData,
    question: str | None = None,
    previous: Sequence[PullSummary] = (),
    reference: ReferenceComparison | None = None,
) -> Prompt:
    user = USER_PROMPT_TEMPLATE.format(
        question=question or DEFAULT_QUESTION, fight_json=compact_json(asdict(data))
    )
    if previous:
        pulls = [
            {key: value for key, value in asdict(pull).items() if key not in SAME_FOR_EVERY_PULL}
            for pull in previous
        ]
        user += PREVIOUS_PULLS_TEMPLATE.format(pulls_json=compact_json(pulls))
    if reference is not None:
        user += REFERENCE_TEMPLATE.format(reference_json=compact_json(asdict(reference)))
    return Prompt(system=SYSTEM_PROMPT, user=user)


def compact_json(value: Any) -> str:
    """JSON with no spaces, and Cyrillic names as they are: \\u codes cost far more tokens."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))

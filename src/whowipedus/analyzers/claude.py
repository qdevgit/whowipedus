"""Claude analyzer (Anthropic API). Needs the `claude` extra. The default analyzer.

Streams the reply so large fights don't hit HTTP timeouts, and opts into server-side refusal
fallbacks: if Claude's safety classifiers decline, the API reruns the request on Anthropic's
recommended fallback model within the same call.
"""

import logging
from collections.abc import Sequence
from typing import Final

from anthropic import AsyncAnthropic
from anthropic.types.beta import BetaContentBlock

from whowipedus.schemas.analysis import AnalysisResult, AnalyzerName, Prompt
from whowipedus.schemas.errors import RequestRejected

MODEL = "claude-opus-5-5"
EFFORT: Final = "high"
MAX_TOKENS = 64_000
FALLBACK_BETA = "server-side-fallback-2026-07-01"

log = logging.getLogger(__name__)


def create_client(api_key: str) -> AsyncAnthropic:
    return AsyncAnthropic(api_key=api_key)


async def analyze(prompt: Prompt, *, client: AsyncAnthropic) -> AnalysisResult:
    """Send the prompt to Claude and return its answer."""
    async with client.beta.messages.stream(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        system=prompt.system,
        messages=[{"role": "user", "content": prompt.user}],
        thinking={"type": "adaptive"},
        output_config={"effort": EFFORT},
        betas=[FALLBACK_BETA],
        fallbacks="default",
    ) as stream:
        message = await stream.get_final_message()
    if message.stop_reason == "refusal":
        raise RequestRejected("Claude declined to analyze this fight.")
    if message.stop_reason == "max_tokens":
        log.warning("Claude's reply was cut off at max_tokens=%d", MAX_TOKENS)
    return AnalysisResult(
        analyzer=AnalyzerName.CLAUDE, model=message.model, text=reply_text(message.content)
    )


def reply_text(content: Sequence[BetaContentBlock]) -> str:
    """Join the text blocks of the model that served the reply.

    A streamed reply keeps any partial output of a model that declined, ending at a `fallback`
    block, so only text after the last `fallback` block counts.
    """
    start = max((i + 1 for i, block in enumerate(content) if block.type == "fallback"), default=0)
    return "\n\n".join(block.text for block in content[start:] if block.type == "text")

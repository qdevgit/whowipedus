"""Claude analyzer (Anthropic API). Needs the `claude` extra."""

from whowipedus.schemas.analysis import AnalysisResult, Prompt


async def analyze(prompt: Prompt, *, api_key: str) -> AnalysisResult:
    """Send the prompt to Claude and return its answer."""
    raise NotImplementedError

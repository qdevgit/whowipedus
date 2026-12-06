"""Claude analyzer (Anthropic API). Needs the `claude` extra. Not implemented yet.

Until the project has API access, Claude is reached through `claude_terminal` instead.
"""

from whowipedus.schemas.analysis import AnalysisResult, Prompt


async def analyze(prompt: Prompt, *, api_key: str) -> AnalysisResult:
    """Send the prompt to Claude through the Anthropic API and return its answer."""
    raise NotImplementedError

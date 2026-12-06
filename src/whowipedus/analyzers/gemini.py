"""Gemini analyzer (Google Gen AI API). Needs the `gemini` extra."""

from whowipedus.schemas.analysis import AnalysisResult, Prompt


async def analyze(prompt: Prompt, *, api_key: str) -> AnalysisResult:
    """Send the prompt to Gemini and return its answer."""
    raise NotImplementedError

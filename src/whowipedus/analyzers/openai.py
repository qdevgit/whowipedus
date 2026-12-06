"""GPT analyzer (OpenAI API). Needs the `openai` extra."""

from whowipedus.schemas.analysis import AnalysisResult, Prompt


async def analyze(prompt: Prompt, *, api_key: str) -> AnalysisResult:
    """Send the prompt to an OpenAI GPT model and return its answer."""
    raise NotImplementedError

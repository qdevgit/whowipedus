"""AI analyzers (driven adapters): one module per provider, each with
`analyze(prompt, *, api_key) -> AnalysisResult`, which implements the Analyze port.

An analyzer imports only whowipedus.schemas and its provider SDK, which is an optional extra:
the composition root imports an analyzer only when its API key is configured.
"""

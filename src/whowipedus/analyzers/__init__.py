"""AI analyzers (driven adapters): one module per provider, each with
`analyze(prompt, *, <dependencies>) -> AnalysisResult`, which implements the Analyze port.

An analyzer imports only whowipedus.schemas and its provider SDK, which is an optional extra.
`wiring.build_analyzers` (composition code, not an adapter) binds the configured ones and
imports an SDK-backed analyzer only when its API key is set.
"""

"""Chat channels (driving adapters): one module or package per platform, each with
`run(handle, watch, *, token)`.

A channel parses user commands into AnalyzeRequest, calls the HandleRequest port and formats
the AnalysisResult for its platform. It imports only whowipedus.schemas and its platform SDK,
which is an optional extra. `wiring.run_channels` (composition code, not an adapter) imports
and runs a channel only when it is configured.
"""

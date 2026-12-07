"""Chat channels (driving adapters): one module or package per platform, each with
`run(handle, watch, stats, *, token)`.

A channel parses user commands into AnalyzeRequest and WatchRequest, calls the HandleRequest
and WatchReport ports, and formats the FightAnalysis for its platform. It keeps a summary of
each watched pull, sends the earlier ones with the next pull, and shows PullStats over them. It
imports only whowipedus.schemas and its platform SDK, which is an optional extra.
`wiring.run_channels` (composition code, not an adapter) imports and runs a channel only when it
is configured.
"""

# Cognara token estimator

This package estimates the provider-token cost of Cognara's owned model message
types. It counts visible content, replayed reasoning and provider artifacts,
tool calls, multimodal parts and tool definitions.

The model response `usage` remains authoritative. Estimates are for incremental
context budgeting between calls and can be calibrated with `SetScale`.

It has no dependency on WeKnora sessions, repositories, EventBus, logging or
model-provider catalogs.

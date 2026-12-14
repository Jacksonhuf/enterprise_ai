# Cognara context compaction

This package is a host-independent port of the pinned WeKnora token budget,
cut-point, summarization, fallback and overflow algorithms.

Cognara owns the `Message`, `Summarizer`, `Response` and `Checkpoint` boundaries.
The caller provides its selected model client and persists checkpoints through
Cognara's session/continuation store.

Guarantees:

- the system prompt is never summarized;
- the retained recent tail is a token ceiling, not a floor;
- a tool result is never detached from the assistant call that created it;
- summaries that hit a token or incomplete-stream stop are rejected;
- summarizer failure degrades to a bounded raw archive;
- progress is updated in place instead of recursively summarizing summaries;
- ambiguous provider overflow is compacted and retried at most once;
- messages marked `Preserve` (evidence, authorization scope and similar data)
  are copied through verbatim, and compaction fails closed if they alone exceed
  the configured threshold.

WeKnora EventBus, Langfuse, session repositories, sandbox/file tools and runtime
logging are not part of this package.

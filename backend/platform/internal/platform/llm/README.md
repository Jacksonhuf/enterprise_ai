# Cognara LLM adapter

This package owns the OpenAI-compatible model protocol used by Cognara.

It is derived from the pinned WeKnora source revision
`cbdcebabf48c5ee2d6868b370326aa8341703f62`, principally:

- `internal/models/api/openaicompletions`
- the OpenAI-related request and stream types in `internal/models/api`
- the minimal `Chat` contract from `internal/models/chat`

The transplant intentionally excludes provider catalogs, tenant model storage,
GORM repositories, Redis concurrency control, Langfuse wrappers, Ollama,
embedding/rerank/VLM/ASR clients, and host configuration.

The original WeKnora source is MIT licensed. Existing repository license and
third-party notices continue to apply.

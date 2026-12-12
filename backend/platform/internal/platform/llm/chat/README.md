# Cognara model contract

This package owns the model-facing messages, Tool Call, options, streaming
events and usage used by Cognara runtime/API code.

It is intentionally narrower than WeKnora's model package: no provider
catalog, GORM model records, tenant model registry, SSRF wrapper or host
service resolution.

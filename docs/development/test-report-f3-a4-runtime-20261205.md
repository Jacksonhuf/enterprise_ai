# F3 Direct A4 Runtime Acceptance (2026-12-05)

## Scope

This verifies Issue #389: F3 chat-time discovery and context reads go directly
to the trusted A4 host instead of the legacy D/E catalog.

The run used the isolated stage at:

- F/G: `127.0.0.1:18085`
- A/B/C: `127.0.0.1:18082`
- D/E: `127.0.0.1:8034`, intentionally stopped during the F/G chat
- Asset: `62c8b0ca15f840aca61cc627fd7fc2f6`
- Version: `1.1.0`

## Runtime changes

- `FG_CATALOG_MODE=abc` creates an A4 client using the F/G service token plus
  a signed user/application delegation.
- `cognitive_discover_assets` carries search query, clues, expanded terms,
  preferred kinds, domain, related-asset policy, limit, and both A4 cursor
  forms.
- Discovery preserves `MATCHES / NO_MATCH`, ambiguity, match evidence, Exact
  reference, completeness, associations, and catalog source.
- `cognitive_get_asset_context` reads directly from A4 and supports
  `SUMMARY`/`STANDARD`.
- A4 mode fails closed on upstream failure; it never falls back to the D/E
  bridge implicitly.
- A tool-only release is now valid, so an application can use dynamic A4
  discovery without pre-listing an asset ID.
- A/B/C pre-production derives a dedicated cursor-signing key so enhanced A4
  search is enabled.

Execution remains separate: D/E still issues the execution context receipt and
performs the controlled `TaskEnvelope` call. Physical Mapping and ConfigRef are
not exposed to F3 discovery.

## Acceptance result

With D/E stopped:

```text
A4 direct search: HTTP 200
match status: MATCHES
ambiguous: false
candidate count: 1
asset: 62c8b0ca15f840aca61cc627fd7fc2f6

A4 direct context: HTTP 200
level: STANDARD
version: 1.1.0

tool-only release: PASS
asset_refs: []
release: release_557ed674058f1c3bd966d1e7

F3 chat: HTTP 200 while D/E was stopped
session: session_1a08816d60bcdcde70ac9ae1
resources:
  ASSET 62c8b0ca15f840aca61cc627fd7fc2f6 asset.discover
  ASSET 62c8b0ca15f840aca61cc627fd7fc2f6 asset.context.read
```

This proves the discovery/context path used A4 rather than D/E. D/E was
restarted after the test.

## Tests

```text
A/B/C focused pytest: 59 passed
Go abc connector/runtime/API focused tests: PASS
Python compile: PASS
git diff --check: PASS
```

## Not included

- The richer A4 Context Bundle API remains Issue #390.
- Multi-step planning and generalized TaskEnvelope remain Issues #391/#392.
- Formal IdP/HTTPS and production F/G cutover remain Issue #393.

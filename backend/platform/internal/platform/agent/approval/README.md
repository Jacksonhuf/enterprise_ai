# Cognara approval state machine

This package owns the P2 human-confirmation state machine without importing
WeKnora users, grants, approval tables, notifications or host handlers.

States:

- `PENDING`
- `APPROVED`
- `DENIED`
- `EXPIRED`
- `CANCELLED`
- `RESUMED`

Guarantees:

- approval authorization is delegated to an injected G1 `Policy`;
- the requester cannot self-approve unless the caller explicitly allows it;
- only listed approvers can decide;
- every transition is optimistic-version CAS, so concurrent consumes have at
  most one winner;
- the requester can re-confirm denied, expired or cancelled requests with the
  same action fingerprint;
- a successful approval is consumed once with its exact action fingerprint;
- caller wait cancellation does not silently mutate approval state;
- storage is represented by `Store` so Cognara's session/approval persistence
  remains the write authority.

Notification UI and durable schema migrations are intentionally supplied by the
F/G application layer.

"""C2 bounded, independently attested snapshot reader. No caller-supplied rows or query text."""

from typing import Annotated

from pydantic import Field

from .c2_model import C2Error, ConfigRef, Digest, Record, Ref, Token, digest


class WindowRequest(Record):
    config: ConfigRef
    call_id: Ref
    review_ref: Digest
    batch: Token
    observation: Token
    metric_digest: Digest

    @property
    def request_digest(self):
        return digest(self.model_dump(mode="json"))


class WindowRead(Record):
    request_digest: Digest
    batch: Token
    observation: Token
    complete: bool
    # Rows keyed by the source authority, never by their array position.
    collections: dict[Token, Annotated[list[dict[str, object]], Field(max_length=10000)]]


class WindowReceipt(Record):
    request_digest: Digest
    evidence_ref: Ref
    query_digest: Digest
    coverage: tuple[Digest, ...]


def read_window(ports, evidence, request, proof, query_digest, *, scoped=False):
    """The reader and recorder are trusted C ports. G1 covers the full bounded window."""
    rows = ports.read(evidence, request, proof=proof) if scoped else ports.read(evidence, request)
    result = WindowRead.model_validate(rows)
    if (not result.complete or result.request_digest != request.request_digest
            or result.batch != request.batch or result.observation != request.observation
            or result.collections.keys() != {p.name for p in proof.collections}
            or len(result.model_dump_json().encode()) > 8 * 1024 * 1024):
        raise C2Error("FACT_MISMATCH")
    for part in proof.collections:
        rows = result.collections[part.name]
        if len(rows) != part.count or digest(rows) != part.content_digest:
            raise C2Error("FACT_MISMATCH")
        keys = set()
        for row in rows:
            key = tuple(row.get(k) for k in part.keys)
            if (not all(type(k) in (str, int) and str(k).strip() for k in key) or key in keys
                    or not set(part.fields.values()) <= row.keys()):
                raise C2Error("FACT_MISMATCH")
            keys.add(key)
    record = dict(request_digest=request.request_digest, query_digest=query_digest,
                  coverage=tuple(p.coverage for p in proof.collections))
    receipt = WindowReceipt.model_validate(ports.record(evidence, request, record.copy()))
    if receipt.model_dump(exclude={"evidence_ref"}) != record:
        raise C2Error("FACT_EVIDENCE_UNAVAILABLE")
    return result.collections, receipt.evidence_ref

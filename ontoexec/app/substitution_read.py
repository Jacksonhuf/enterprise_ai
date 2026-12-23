"""Assemble qualification rows from complete, independently scoped C2 field reads."""

from collections.abc import Mapping

from .substitution_execution import QualificationRead
from .substitution_source import FIELDS


OBJECT = "substitution-qualification"
SUBJECT_PREFIX = "urn:abc-val:substitution-qualification/"


def read_qualifications(reader, *, covered_subjects):
    """Read the exact approved snapshot scope, supplied by an internal authority.

    `covered_subjects` is the independently attested set for the entire selected
    BOM/plant scope, not a list inferred from query results or client input.
    Passing None deliberately yields unknown coverage and performs no read.
    """
    if covered_subjects is None:
        return QualificationRead((), False, ())
    if (type(covered_subjects) is not frozenset or len(covered_subjects) > 100
            or any(not isinstance(s, str) or not s.startswith(SUBJECT_PREFIX)
                   or len(s) <= len(SUBJECT_PREFIX) for s in covered_subjects)):
        raise ValueError("Invalid attested qualification subjects")
    if getattr(reader, "strict_receipts", None) is not True:
        raise ValueError("Qualification reads require strict C2 receipts")
    records = {subject: {} for subject in covered_subjects}
    receipt_ids = []
    for field in sorted(FIELDS):
        item = f"{OBJECT}.{field}"
        prior = len(reader.receipts)
        values = reader.read(OBJECT, item)
        if (not isinstance(values, Mapping) or set(values) != covered_subjects
                or len(reader.receipts) != prior + 1):
            raise ValueError("Qualification field coverage disagrees with the attested scope")
        receipt = reader.receipts[-1]
        if (not isinstance(receipt, dict) or receipt.get("object_item") != OBJECT
                or receipt.get("field_item") != item or receipt.get("has_more") is not False
                or not isinstance(receipt.get("call_id"), str) or not receipt["call_id"]
                or receipt["call_id"] in receipt_ids):
            raise ValueError("Qualification field lacks a unique matching C2 receipt")
        receipt_ids.append(receipt["call_id"])
        for subject, value in values.items():
            records[subject][field] = value
    for subject, row in records.items():
        if row["qualification_id"] != subject.removeprefix(SUBJECT_PREFIX):
            raise ValueError("Qualification identity disagrees with its C2 subject")
    return QualificationRead(tuple(records[s] for s in sorted(records)), True, tuple(receipt_ids))

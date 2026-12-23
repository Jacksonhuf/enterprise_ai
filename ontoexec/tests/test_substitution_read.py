import pytest

from app.substitution_read import OBJECT, SUBJECT_PREFIX, read_qualifications
from app.substitution_source import FIELDS


SUBJECT = SUBJECT_PREFIX + "q1"


class Reader:
    strict_receipts = True

    def __init__(self, subjects=(SUBJECT,), fault=None):
        self.subjects = subjects
        self.fault = fault
        self.receipts = []

    def read(self, root, field):
        k = field.rsplit(".", 1)[-1]
        values = {s: s.rsplit("/", 1)[1] if k == "qualification_id" else "value" for s in self.subjects}
        self.receipts.append({"object_item": root, "field_item": field, "has_more": self.fault == "paginated",
                              "call_id": "duplicate" if self.fault == "duplicate" else field})
        if k == "qualification_id" and self.fault == "identity":
            return {s: "other" for s in self.subjects}
        return values


def test_all_fields_and_distinct_receipt_ids_are_required():
    r = Reader()
    result = read_qualifications(r, covered_subjects=frozenset({SUBJECT}))
    assert result.complete and set(result.rows[0]) == FIELDS and result.rows[0]["qualification_id"] == "q1"
    assert result.receipt_refs == tuple(f"{OBJECT}.{field}" for field in sorted(FIELDS))


def test_no_attestation_is_unknown_and_does_not_send_requests():
    r = Reader()
    assert not read_qualifications(r, covered_subjects=None).complete
    assert not r.receipts
    verified = read_qualifications(Reader(()), covered_subjects=frozenset())
    assert verified.complete and not verified.rows and len(verified.receipt_refs) == len(FIELDS)


@pytest.mark.parametrize("reader", [Reader(()), Reader((SUBJECT, SUBJECT_PREFIX + "q2")),
                                     Reader(fault="paginated"), Reader(fault="duplicate"), Reader(fault="identity")])
def test_partial_extra_or_unverifiable_results_are_rejected(reader):
    with pytest.raises(ValueError):
        read_qualifications(reader, covered_subjects=frozenset({SUBJECT}))

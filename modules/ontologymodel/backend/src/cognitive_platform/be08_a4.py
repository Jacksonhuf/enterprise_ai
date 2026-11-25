"""A4's narrow BE-08 execution reference reader."""

from cognitive_platform.domains.a_assets.a4_model import ExecutionCandidate
from cognitive_platform.shared.errors import AuthorizationDenied


class ExecutionEvidenceReferences:
    def __init__(self, queries, reader, evidence_id=None):
        self._queries, self._reader = queries, reader
        self.evidence_id = evidence_id

    def read(self, evidence, version):
        snapshot = self._queries.describe_context_snapshot(evidence, version)
        if snapshot is None:
            return None
        evidence_id = self.evidence_id
        if evidence_id is not None:
            try:
                receipt = self._reader.read(evidence, evidence_id, snapshot)
            except AuthorizationDenied:
                evidence_id = None
            else:
                if receipt.status != "SUCCEEDED":
                    evidence_id = None
        return ExecutionCandidate(version, snapshot.dependency(), evidence_id)

"""P1-3 opt-in read comparison. Requires enrolled ports and an isolated P4-2 host."""
from datetime import UTC, datetime
from hashlib import sha256
import json
from math import ceil
from time import monotonic

from cognitive_platform.domains.c_resources.c2_model import Query, QueryRequest
from cognitive_platform.domains.c_resources.c2_ontop import OntopAdapter
from cognitive_platform.domains.c_resources.c2_query import compile_query, normalize
from cognitive_platform.domains.c_resources.c2_sets import SetQuery, query_sets
from scripts.initialization.supply_chain import local_02_mapping as am, local_02_runtime as rt


def shift_observation(active, readonly):
    """Read only the already reviewed generation. Never enumerate other mappings."""
    am.check_upstream(active)
    mapping = am.LocalMapping(active, readonly, am.check_facts(active.read))
    auth, evidence = active.authority, active.evidence
    auth.allow("a5.read", "a5.mapping", f"a5/mapping/{am.TARGET}", am.RESOURCE_SCOPE)

    def inspect():
        snapshot = mapping.reader.get(evidence, am.TARGET, revision=1)
        release = mapping.reader.get_formal_revision(evidence, am.TARGET)
        assert am.select_mapping([snapshot]) == snapshot and am.release_generation(release, snapshot) == 1
        return snapshot, release

    mapping.inspect = inspect
    mapping.validate(am.TARGET)
    auth.allow("a5.derive", "a5.mapping", rt.TARGETS[1], am.RESOURCE_SCOPE)
    deps = rt.LocalDependencies(mapping)
    observation = deps.observe(evidence, rt.KEY)
    return deps, observation, rt.compile_config(observation, 1)


def compare(active, readonly, engine):
    """Use the actual C2 compiler and executor, with no mutation of the C2 runtime slot."""
    if not __debug__:
        raise RuntimeError("Assertions required")
    deps, obs, config = shift_observation(active, readonly)
    auth, evidence = active.authority, active.evidence
    ports = rt.LocalPorts(deps, config)
    rt.allow(auth, "read", "query")
    engine.role = "facts_ro"
    engine.targets = [("shift", "shift-name", ports.template.format(shift_id=ports.facts[0][0]),
                       ports.facts[0][0], "work_center_shifts")]
    engine.load(evidence, config)
    adapter = OntopAdapter(engine, rt.LIMITS, transport=engine.transport)
    binding = adapter.validate(config, obs.connection)
    stats = []

    def grant(query, index):
        request = QueryRequest(config=config.ref, call_id=f"p13/{index}", query=query)
        scope = ports.resolve(evidence, auth.authenticate(evidence), request)
        assert scope and scope.expires_at > datetime.now(UTC)
        return scope

    def fetch(scope):
        query = scope.request.query
        compiled = compile_query(config, query, scope, rt.LIMITS)
        body = adapter.execute(config, obs.connection, binding, compiled, timeout=rt.LIMITS.timeout)
        rows = normalize(body, compiled, edge=False)
        assert scope.same_access(grant(query, scope.request.call_id.split("/")[-1]))
        assert len(rows) <= rt.LIMITS.rows
        assert all("subject" not in row or row["subject"].value in scope.subjects for row in rows)
        reads.append(len(rows))
        return Result(scope, compiled, rows)

    for limited in (True, False):
        ports.select_range(limited)
        for op in ("pushdown", "batch", "list"):
            elapsed = []
            for attempt in range(11):
                reads = []
                start = monotonic()
                if op == "pushdown":
                    rows = fetch(grant(Query(object_item="shift", operation="COUNT"), 0)).rows
                    result = [{"count": rows[0]["count"].value}]
                else:
                    spec = SetQuery(query_version=2, object_item="shift",
                                    select=[dict(name="name", property="shift-name")],
                                    operation="LIST" if op == "list" else "COUNT")
                    result = query_sets(config, spec, {"shift-name": "string"}, rt.LIMITS, grant,
                                        fetch, start + rt.LIMITS.timeout)["rows"]
                if attempt:
                    elapsed.append(1000 * (monotonic() - start))
                expected = [dict(subject=k, name=v) for k, v in ports.expected]
                assert result == (expected if op == "list" else [{"count": str(len(expected))}])
            size = len(json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode())
            stats.append(dict(scope=len(expected), operation=op, source_rows=reads, returned=len(result),
                              bytes=size, p95_ms=round(sorted(elapsed)[ceil(.95 * len(elapsed)) - 1], 2)))
    assert deps.observe(evidence, rt.KEY).dependencies == config.dependencies
    assert rt.independent(active) == ports.facts
    return stats


class Result:
    def __init__(self, scope, compiled, rows):
        self.call_id = scope.request.call_id
        self.scope_ref = scope.scope_ref
        self.rows = rows
        self.has_more = False
        self.submitted_sparql_digest = sha256(compiled.sparql.encode()).hexdigest()

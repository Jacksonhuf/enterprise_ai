"""Maintain B2 professional objects independently of A1 identity and A6 lifecycle."""

from datetime import UTC, datetime

from cognitive_platform.domains.g_governance.access_control import AccessControl, AccessRequest
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode, SecurityContext

from .b1_model import B1Error, token
from .b2_model import (
    B1Reference, B2Error, B2Reference, DEFINITIONS, Key, Metric, MetricAcquisition, MetricFactsSource, MetricSlice,
    EffectiveMetric, MetricCoverage, MetricSourceBinding, MetricSourceSelection, ReviewedMetricSource,
    EvidenceRule, Snapshot, Term, fingerprint,
)
from .b2_rules import RuleContract, validate_rule
from .b2_validation import expression_references, validate_expression, validate_metric_slice, validate_metric_source
from .search_content import ContentSection, ProfessionalContent


_LIMIT = 32
_METRIC_DEPENDENCY_DEPTH = 8
_METRIC_DEPENDENCY_BUDGET = 32
_SECTIONS = {
    "TERM": (("aliases", "ALIAS"),),
    "METRIC": (("population", "POPULATION"), ("time_basis", "TIME_BASIS"), ("dimensions", "DIMENSION"),
               ("conditions", "CONDITION"), ("unit", "UNIT"), ("formula", "FORMULA")),
    "RULE": (("applicability", "APPLICABILITY"), ("decision", "CONDITION"), ("outcomes", "OUTCOME"),
             ("source_note", "SOURCE")),
}


def _key(key):
    if type(key) is not Key or key.kind not in DEFINITIONS or not token(key.object_id):
        raise AuthorizationDenied()
    return key.scope()


def _revision(number):
    return type(number) is int and 1 <= number < 2**63


class MetricSourceReader:
    """Trusted B2 composition. Callers supply neither an approval nor a coverage receipt.

    The store selects one binding per exact definition. The review authority must
    return its currently approved digest, independently of the stored payload.
    The coverage provider checks live C1/A5 versions, release generations and
    all contributors or source-owned collections for the current principals.
    """

    def __init__(self, *, identities, policy, store, effective, approved_digest=None, coverage=None):
        self.identities = identities
        self.access = AccessControl(identities, policy)
        self.store, self.effective = store, effective
        self.approved_digest, self.coverage = approved_digest, coverage

    def _authorize(self, evidence, reference, selection):
        context = self.identities.authenticate(evidence)
        if type(context) is not SecurityContext or context.mode is not CallMode.DELEGATED:
            raise AuthorizationDenied()
        root = f"{reference.key().scope()}/version/{reference.revision}"
        self.access.authorize(evidence, AccessRequest("b2.source.read", "b2.definition", frozenset((
            root, f"{root}/{reference.digest}/{selection.mode}/{selection.binding_id}",
        ))))
        if self.identities.authenticate(evidence) != context:
            raise AuthorizationDenied()
        return context

    def __call__(self, evidence, reference, selection, requested):
        context = self._authorize(evidence, reference, selection)
        stored = self.store(evidence, reference)
        if type(stored) is not MetricSourceBinding:
            return None
        binding = MetricSourceBinding.model_validate(stored)
        source = binding.reviewed
        if (source.reference != reference or source.selection != selection or binding.metric.reference != reference
                or self.effective(evidence, reference) != binding.metric):
            return None
        checksum = fingerprint(binding)
        if not self.approved_digest or self.approved_digest(evidence, source.review_ref) != checksum:
            return None
        facts = type(source.source) is MetricFactsSource
        if facts != (selection.mode == "FACTS"):
            return None
        resources = ([c.resource for c in source.source.collections] if facts else [source.source.resource])
        generations = dict(binding.generations)
        if (len(generations) != len(binding.generations) or generations.keys() != {r.mapping_id for r in resources}
                or len({(r.mapping_id, r.mapping_revision) for r in resources}) != len(generations)
                or not self.coverage):
            return None
        proof = self.coverage(evidence, context, binding, requested)
        if type(proof) is not MetricCoverage:
            return None
        proof = MetricCoverage.model_validate(proof)
        expected = {(item, generations[item.mapping_id]) for item in resources}
        if (len(proof.releases) != len(expected) or set(proof.releases) != expected
                or proof.binding_digest != checksum or proof.requested != requested
                or (proof.user, proof.client, proof.client_kind) !=
                (context.user.subject, context.client.subject, context.client.kind.value)):
            return None
        if facts:
            names = {c.name for c in source.source.collections}
            if (proof.contributions or len(proof.collections) != len(names)
                    or len({ref for _, ref in proof.collections}) != len(names)
                    or dict(proof.collections).keys() != names
                    or (source.source.requires_common_observation and not proof.observation)):
                return None
        elif not proof.contributions or proof.contributions != source.source.contribution_proof_ref or proof.collections:
            return None
        if (self.store(evidence, reference) != binding or self.effective(evidence, reference) != binding.metric
                or self.approved_digest(evidence, source.review_ref) != checksum
                or self._authorize(evidence, reference, selection) != context):
            raise AuthorizationDenied()
        return source.model_copy(update={"valid_until": min(source.valid_until, proof.valid_until)})


class B2Service:
    def __init__(self, repository, *, access, semantic=None, metric_source_reader=None, rule_identities=None,
                 clock=lambda: datetime.now(UTC)):
        self._repository, self._access, self._semantic = repository, access, semantic
        self._rule_identities = rule_identities
        # 仅供受信服务装配，不接受请求携带的来源证明。
        self._metric_source_reader, self._clock = metric_source_reader, clock

    def _allow(self, evidence, action, *scopes):
        self._access.authorize(evidence, AccessRequest(f"b2.{action}", "b2.definition", frozenset(scopes)))

    def _read(self, evidence, key, revision=None):
        scope = _key(key)
        scopes = (scope,)
        if revision is not None:
            if not _revision(revision):
                raise AuthorizationDenied()
            scopes += (f"{scope}/version/{revision}",)
        self._allow(evidence, "read", *scopes)

    def get(self, evidence, key, *, revision=None):
        self._read(evidence, key, revision)
        with self._repository.transaction(readonly=True) as store:
            snapshot = store.get(key, revision)
        if snapshot is None:
            raise AuthorizationDenied()
        self._allow(evidence, "read", f"b2/domain/{snapshot.definition.domain}")
        self._read(evidence, key, snapshot.revision)
        return snapshot

    def _metric_version(self, evidence, reference):
        if type(reference) is not B2Reference or reference.kind != "METRIC":
            raise AuthorizationDenied()
        try:
            reference = B2Reference.model_validate(reference)
        except ValueError:
            raise AuthorizationDenied() from None
        row = self.get(evidence, reference.key(), revision=reference.revision)
        if (row.key != reference.key() or row.revision != reference.revision or row.digest != reference.digest
                or type(row.definition) is not Metric or fingerprint(row.definition) != reference.digest):
            raise AuthorizationDenied()
        return row

    def _reviewed_metric_source(self, evidence, reference, selection, requested, now):
        if self._metric_source_reader is None:
            raise B2Error("REFERENCE_UNAVAILABLE")
        try:
            candidate = self._metric_source_reader(evidence, reference, selection, requested)
            if type(candidate) is not ReviewedMetricSource:
                raise ValueError
            candidate = ReviewedMetricSource.model_validate(candidate)
        except AuthorizationDenied:
            raise AuthorizationDenied() from None
        except Exception:
            # 不透出对端错误文本、配置或授权细节。
            raise B2Error("REFERENCE_UNAVAILABLE") from None
        if (candidate.reference != reference or candidate.selection != selection
                or not candidate.valid_from <= now < candidate.valid_until):
            raise B2Error("REFERENCE_UNAVAILABLE")
        return candidate

    def plan_metric_acquisition(self, evidence, reference, selection, requested):
        """读取同一精确指标版本并校验一条候选来源，返回受控需求而非实际结果。

        受信读取须同时核对指标生效、审核绑定及当前调用范围。此方法不接受调用方提交的证明。
        """
        row = self._metric_version(evidence, reference)
        try:
            if type(selection) is not MetricSourceSelection or type(requested) is not MetricSlice:
                raise ValueError
            selection = MetricSourceSelection.model_validate(selection)
            requested = MetricSlice.model_validate(requested)
        except ValueError:
            raise B2Error("INVALID_INPUT") from None

        reviewed = self._reviewed_metric_source(evidence, reference, selection, requested, self._clock())
        validate_metric_slice(row.definition, requested, reviewed.policy)
        validate_metric_source(requested, selection, reviewed.source)
        calculation = row.definition.calculation
        if calculation and type(reviewed.source) is MetricFactsSource:
            if (calculation.operation != "SUM_DIFFERENCE_PLUS_SUM"
                    or set(calculation.operands) != {item.name for item in reviewed.source.collections}
                    or any((item.unit, item.grain, item.time_role) != (requested.unit, requested.grain, requested.date_role)
                           for item in reviewed.source.collections)):
                raise B2Error("REFERENCE_UNAVAILABLE")
        dependencies = ()
        if type(reviewed.source) is MetricFactsSource:
            dependencies = self._metric_dependencies(evidence, row)
        if isinstance(self._metric_source_reader, MetricSourceReader):
            self._references(evidence, row.definition)
            try:
                for dependency in dependencies:
                    current = self._metric_source_reader.effective(evidence, dependency)
                    if type(current) is not EffectiveMetric or current.reference != dependency:
                        raise AuthorizationDenied()
            except Exception:
                raise B2Error("REFERENCE_UNAVAILABLE") from None
            if reviewed != self._reviewed_metric_source(evidence, reference, selection, requested, self._clock()):
                raise B2Error("REFERENCE_UNAVAILABLE")
        self._visible(evidence, row)
        if not reviewed.valid_from <= self._clock() < reviewed.valid_until:
            raise B2Error("REFERENCE_UNAVAILABLE")
        return MetricAcquisition(row, selection, requested, reviewed.source,
                                 reviewed.review_ref, reviewed.valid_until, dependencies)

    def _metric_dependencies(self, evidence, root):
        """只核对 v1 已声明的指标引用。无结构化同粒度依据时不推断转换关系。"""
        remaining = _METRIC_DEPENDENCY_BUDGET
        dependencies = {}

        def visit(row, active):
            nonlocal remaining
            for ref in row.definition.references:
                if type(ref) is not B2Reference or ref.kind != "METRIC":
                    continue
                if ref.key() in active or len(active) > _METRIC_DEPENDENCY_DEPTH or remaining == 0:
                    raise B2Error("INVALID_REFERENCE")
                remaining -= 1
                target = self._metric_version(evidence, ref)
                parent, child = row.definition, target.definition
                if (parent.expression is None or child.expression is None
                        or (parent.unit, parent.time_basis) != (child.unit, child.time_basis)
                        or (parent.expression.grain, parent.expression.period, parent.expression.group_by)
                        != (child.expression.grain, child.expression.period, child.expression.group_by)):
                    raise B2Error("REFERENCE_UNAVAILABLE")
                visit(target, active | {target.key})
                dependencies[ref] = None

        visit(root, {root.key})
        return tuple(dependencies)

    def list(self, evidence, kind, domains, *, text=None, after=None, limit=_LIMIT):
        if (type(kind) is not str or kind not in DEFINITIONS or type(domains) is not tuple or not 1 <= len(domains) <= _LIMIT
                or not all(token(domain) for domain in domains)
                or type(limit) is not int or not 1 <= limit <= _LIMIT
                or after is not None and not token(after)
                or text is not None and (kind != "TERM" or type(text) is not str or not 1 <= len(text.strip()) <= 160)):
            raise B2Error("INVALID_INPUT")
        domain_scopes = tuple(f"b2/domain/{domain}" for domain in domains)
        self._allow(evidence, "list", f"b2/list/{kind.lower()}", *domain_scopes)
        query = text.strip().casefold() if text is not None else None
        matches = []
        with self._repository.transaction(readonly=True) as store:
            for snapshot in store.current(kind, tuple(dict.fromkeys(domains)), after):
                try:
                    self._visible(evidence, snapshot)
                except AuthorizationDenied:
                    continue
                content = snapshot.definition
                if query is None or any(query in value.casefold() for value in (content.name, *content.aliases)):
                    matches.append(snapshot)
                    if len(matches) > limit:
                        break
        self._allow(evidence, "list", f"b2/list/{kind.lower()}", *domain_scopes)
        # If the final check drops a candidate, the page may shorten but never exposes its ID.
        visible = []
        for snapshot in matches:
            try:
                self._visible(evidence, snapshot)
            except AuthorizationDenied:
                continue
            visible.append(snapshot)
        page = tuple(visible[:limit])
        return page, page[-1].key.object_id if len(visible) > limit else None

    def search_terms(self, evidence, domains, *, text, after=None, limit=_LIMIT):
        if type(text) is not str:
            raise B2Error("INVALID_INPUT")
        snapshots, cursor = self.list(evidence, "TERM", domains, text=text, after=after, limit=limit)
        query = text.strip().casefold()
        items = []
        for row in snapshots:
            term = row.definition
            names = ("name",) if query in term.name.casefold() else ()
            aliases = ("aliases",) if any(query in value.casefold() for value in term.aliases) else ()
            items.append({"key": row.key, "version": row.revision, "name": term.name, "domain": term.domain,
                          "definition_excerpt": term.definition[:240], "matched_fields": names + aliases})
        return tuple(items), cursor

    def _visible(self, evidence, snapshot):
        self._read(evidence, snapshot.key, snapshot.revision)
        self._allow(evidence, "read", f"b2/domain/{snapshot.definition.domain}")

    def _conflicts(self, evidence, store, key, term):
        names = {value.casefold() for value in (term.name, *term.aliases)}
        for candidate in store.current("TERM", (), None):
            if candidate.key == key:
                continue
            other = candidate.definition
            if (other.name.casefold() == term.name.casefold()
                    or other.domain == term.domain
                    and not names.isdisjoint(value.casefold() for value in (other.name, *other.aliases))):
                try:
                    self._visible(evidence, candidate)
                except AuthorizationDenied:
                    continue
                yield candidate

    def term_conflicts(self, evidence, key, term):
        term = self._input(evidence, key, term, "check_conflicts")
        if type(term) is not Term:
            raise B2Error("INVALID_INPUT")
        with self._repository.transaction(readonly=True) as store:
            return tuple((item.key, item.definition.name, item.definition.domain)
                         for item in self._conflicts(evidence, store, key, term))

    def _input(self, evidence, key, definition, action):
        scope = _key(key)
        self._allow(evidence, action, scope)
        model = DEFINITIONS[key.kind]
        try:
            if type(definition) is not model:
                raise ValueError
            definition = model.model_validate(definition)
        except ValueError:
            raise B2Error("INVALID_DEFINITION") from None
        self._allow(evidence, action, scope, f"b2/domain/{definition.domain}")
        return definition

    def _references(self, evidence, definition):
        resolved = {}

        def semantic(ref):
            if ref not in resolved:
                try:
                    if self._semantic is None:
                        raise AuthorizationDenied()
                    resolved[ref] = self._semantic.unit(evidence, ref)
                except (AuthorizationDenied, B1Error):
                    raise B2Error("REFERENCE_UNAVAILABLE") from None
            return resolved[ref]

        if type(getattr(definition, "expression", None)) is EvidenceRule:
            targets = {}

            def read(ref):
                targets[ref] = self.get(evidence, ref.key(), revision=ref.revision)
                return targets[ref]

            validate_rule(definition, semantic, read)
            for target in targets.values():
                legacy = getattr(target.definition, "expression", None)
                if legacy is not None and type(legacy) is not EvidenceRule:
                    validate_expression(legacy, semantic)
            return targets

        for ref in definition.references:
            if type(ref) is B1Reference:
                semantic(ref)
            else:
                try:
                    target = self.get(evidence, ref.key(), revision=ref.revision)
                except AuthorizationDenied:
                    raise B2Error("REFERENCE_UNAVAILABLE") from None
                if target.digest != ref.digest:
                    raise B2Error("REFERENCE_UNAVAILABLE")
        expression = getattr(definition, "expression", None)
        if expression is not None:
            validate_expression(expression, semantic)

    def _rule_context(self, evidence):
        try:
            context = self._rule_identities.authenticate(evidence) if self._rule_identities else None
        except Exception:
            raise AuthorizationDenied() from None
        if type(context) is not SecurityContext or context.mode is not CallMode.DELEGATED:
            raise AuthorizationDenied()
        return context

    def rule_contract(self, evidence, reference):
        """Read the static v2 evidence requirements, including for a NOT_READY candidate."""
        context = self._rule_context(evidence)
        if type(reference) is not B2Reference or reference.kind != "RULE":
            raise AuthorizationDenied()
        row = self.get(evidence, reference.key(), revision=reference.revision)
        if (row.key != reference.key() or row.revision != reference.revision
                or row.digest != reference.digest or fingerprint(row.definition) != reference.digest):
            raise AuthorizationDenied()
        expression = row.definition.expression
        if type(expression) is not EvidenceRule:
            raise B2Error("RULE_NOT_READY")
        deps = self._references(evidence, row.definition)
        for target in deps.values():
            self._visible(evidence, target)
        self._visible(evidence, row)
        if self._rule_context(evidence) != context:
            raise AuthorizationDenied()
        return RuleContract(reference, expression, tuple(deps))

    def dependencies(self, evidence, key, revision):
        """Read stored dependency selectors. Consumers verify target permissions and effectivity."""
        definition = self.get(evidence, key, revision=revision).definition
        expression = getattr(definition, "expression", None)
        return tuple(dict.fromkeys((*definition.references, *expression_references(expression))))

    def create(self, evidence, key, definition, *, confirm_conflicts=False):
        return self._write(evidence, key, definition, None, confirm_conflicts)

    def edit(self, evidence, key, definition, *, expected_revision, confirm_conflicts=False):
        if not _revision(expected_revision) or expected_revision == 2**63 - 1:
            raise B2Error("INVALID_REVISION")
        return self._write(evidence, key, definition, expected_revision, confirm_conflicts)

    def _write(self, evidence, key, definition, expected, confirmed):
        action = "create" if expected is None else "edit"
        definition = self._input(evidence, key, definition, action)
        if type(confirmed) is not bool:
            raise B2Error("INVALID_INPUT")
        is_v2 = type(getattr(definition, "expression", None)) is EvidenceRule
        if any(type(ref) is not B1Reference and ref.key() == key
               and not (is_v2 and expected and ref.revision <= expected) for ref in definition.references):
            raise B2Error("INVALID_REFERENCE")
        context = self._rule_context(evidence) if is_v2 else None
        dependencies = self._references(evidence, definition)
        digest = fingerprint(definition)
        scope = key.scope()
        with self._repository.transaction() as store:
            if type(definition) is Term:
                store.lock_terms()
            current = store.get(key, lock=True)
            if current is not None:
                self._allow(evidence, action, scope, f"b2/domain/{current.definition.domain}")
            if is_v2:
                for target in dependencies.values():
                    self._visible(evidence, target)
                if self._rule_context(evidence) != context:
                    raise AuthorizationDenied()
            if expected is None and current is not None:
                first = store.get(key, 1)
                if first.digest == digest:
                    self._visible(evidence, first)
                    return first
                raise B2Error("WRITE_CONFLICT")
            if expected is not None and (current is None or current.revision != expected):
                raise B2Error("WRITE_CONFLICT")
            if type(definition) is Term and next(self._conflicts(evidence, store, key, definition), None) is not None:
                if not confirmed:
                    raise B2Error("TERM_CONFLICT")
                self._allow(evidence, "confirm_conflicts", scope, f"b2/domain/{definition.domain}")
            self._allow(evidence, action, scope, f"b2/domain/{definition.domain}")
            snapshot = Snapshot(key, (expected or 0) + 1, digest, definition)
            store.append(snapshot)
            return snapshot

    def content(self, evidence, key, revision):
        row = self.get(evidence, key, revision=revision)
        values = row.definition
        sections = [ContentSection("NAME", values.name, f"B2/{key.kind}.name"),
                    ContentSection("DEFINITION", values.definition, f"B2/{key.kind}.definition")]
        for field, kind in _SECTIONS[key.kind]:
            value = getattr(values, field)
            sections.extend(ContentSection(kind, item, f"B2/{key.kind}.{field}")
                            for item in (value if type(value) is tuple else (value,)) if item)
        return ProfessionalContent(f"B2.{key.kind}", key.object_id, str(row.revision), row.digest, values.domain,
                                   tuple(sections))

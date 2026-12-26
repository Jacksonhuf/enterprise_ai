"""Static rule diagnostics. No fact reads, implicit permission or predicate evaluation."""

from .b2_model import B1Reference, EvidenceRule, Parameter, RuleLiteral
from .b2_rules import program_bindings
from .rule_drafts import Attribute, Child, Combination, Exists, GroupRef, Logic, MetricValue, RuleIssue


_SYMBOLS = dict(EQ="=", NE="≠", LT="<", LE="≤", GT=">", GE="≥", CONTAINS="包含", IN="属于",
                IS_NULL="为空", NOT_NULL="不为空", ANY="任意一条", ALL="全部", NONE="没有匹配")


def signature(definition):
    """Only use precision and units declared by a professional metric."""
    if definition.program:
        return definition.program.output, definition.unit, definition.program.scale
    if definition.calculation:
        return "decimal", definition.unit, definition.calculation.scale
    if definition.expression:
        expr = definition.expression
        if expr.aggregation == "COUNT":
            return "integer", definition.unit, None
        return "decimal", definition.unit, expr.decimal_places


class RuleCheck:
    def __init__(self, form, semantic, resolve, label, result_type=None):
        self.result_type = result_type
        self.label = label
        self.form, self.semantic, self.resolve = form, semantic, resolve
        self.inputs = {item.name: item.signature() for item in form.inputs}
        self.issues, self.references, self.paths = [], [], []
        self.used = set()

    def issue(self, path, code):
        self.issues.append(dict(path=path, code=code))

    def route(self, path, subject, steps, *, many=False, field=None):
        if not subject:
            raise RuleIssue(path, "UNRESOLVED_REFERENCE")
        result = self.semantic(path, subject, steps, field, many)
        self.paths.append(dict(path=path, cardinality=result["cardinality"], bounds=result["bounds"],
                               datatype=result.get("datatype")))
        for code in result["issues"]:
            self.issue(path, code)
        return result.get("datatype")

    def dependency(self, node, path, subject, position):
        ref = node.reference
        child = isinstance(node, Child)
        if ref.kind != ("RULE" if child else "METRIC") or child and position != "decision":
            raise RuleIssue(path, "UNRESOLVED_REFERENCE")
        target = self.resolve(path, ref, position)
        self.references.append(dict(path=path, reference=ref.model_dump(), name=target.name))
        if node.steps:
            self.route(path, subject, node.steps)
            subject = node.steps[-1].target
        expr = target.expression
        if child:
            if not isinstance(expr, EvidenceRule):
                self.issue(path, "CHILD_CONTRACT_REQUIRED")
                return
            if self.form.constraint == "HARD" and expr.constraint != "HARD":
                self.issue(path, "SOFT_CHILD")
            subjects = [expr.subject]
        else:
            subjects = [expr.grain] if expr else [
                ref for ref in target.references if isinstance(ref, B1Reference) and ref.kind == "CLASS"]
        if subject not in subjects:
            self.issue(path, "SUBJECT_BINDING_REQUIRED")
        expected = {item.name: item.signature() if child else (item.datatype, None, None)
                    for item in expr.inputs} if expr else {}
        if not child and target.program:
            expected = program_bindings(target, node.bindings, self.inputs)
        if (expected.keys() != node.bindings.keys()
                or any(self.inputs.get(local) != expected[name] for name, local in node.bindings.items())):
            self.issue(path + ".bindings", "INVALID_BINDING")
        self.used.update(node.bindings.values())
        if not child:
            result = signature(target) or (self.result_type(ref, target) if self.result_type else None)
            if result is None:
                self.issue(path, "METRIC_TYPE_REQUIRED")
            return result

    def operand(self, item, path, subject, position):
        if isinstance(item, Attribute):
            if item.unresolved:
                self.issue(path, "UNRESOLVED_FIELD")
                return
            if not item.field:
                raise RuleIssue(path, "UNRESOLVED_REFERENCE")
            datatype = self.route(path, subject, item.steps, many=bool(item.quantifier), field=item.field)
            return (datatype, None, None) if datatype else None
        if isinstance(item, MetricValue):
            return self.dependency(item, path, subject, position)
        if isinstance(item, Parameter):
            self.used.add(item.name)
            if item.name not in self.inputs:
                self.issue(path, "INPUT_REQUIRED")
            return self.inputs.get(item.name)
        return item.signature()

    def condition(self, node, path, subject, position, depth=1):
        if depth > 8:
            raise RuleIssue(path)
        if isinstance(node, Logic):
            for index, child in enumerate(node.args):
                self.condition(child, f"{path}.args.{index}", subject, position, depth + 1)
        elif isinstance(node, Exists):
            self.route(path, subject, node.steps, many=True)
        elif isinstance(node, Child):
            self.dependency(node, path, subject, position)
        else:
            left = self.operand(node.left, path + ".left", subject, position)
            if isinstance(node.left, RuleLiteral):
                self.issue(path + ".left", "INVALID_OPERAND")
            if left and (node.op == "CONTAINS" and left[0] != "string"
                         or node.op in ("LT", "LE", "GT", "GE") and left[0] in ("string", "boolean")):
                self.issue(path, "INVALID_OPERATOR")
            if node.right is None:
                return
            if not isinstance(node.right, list) and isinstance(node.right, Attribute) and node.right.quantifier:
                self.issue(path + ".right", "INVALID_QUANTIFIER")
            for right in node.right if isinstance(node.right, list) else [node.right]:
                value = self.operand(right, path + ".right", subject, position)
                if left and value:
                    if left[:2] != value[:2]:
                        self.issue(path, "TYPE_OR_UNIT_MISMATCH")
                    elif None not in (left[2], value[2]) and left[2] != value[2]:
                        self.issue(path, "SCALE_MISMATCH")

    def summary(self):
        """Display-only preview generated from checked selections, never accepted back as a predicate."""
        names = {(r["reference"]["kind"], r["reference"]["object_id"]): r["name"] for r in self.references}
        roles = {p.name: p.purpose or p.name for p in self.form.inputs}

        def operand(item):
            if isinstance(item, list):
                return "、".join(map(operand, item))
            if isinstance(item, Parameter):
                return roles.get(item.name, item.name)
            if isinstance(item, MetricValue):
                return names["METRIC", item.reference.object_id]
            if isinstance(item, Attribute):
                return _SYMBOLS.get(item.quantifier, "") + (item.unresolved or self.label(item.field))
            return str(item.value) + (" " + item.unit if item.unit else "")

        def show(node):
            if not node:
                return "待补充"
            if isinstance(node, GroupRef):
                return node.id
            if isinstance(node, (Logic, Combination)):
                if node.op == "NOT":
                    return "NOT (" + show(node.args[0]) + ")"
                return "(" + (" " + node.op + " ").join(map(show, node.args)) + ")"
            if isinstance(node, Exists):
                return ("存在" if node.op == "EXISTS" else "不存在") + self.label(node.steps[-1].target)
            if isinstance(node, Child):
                return names["RULE", node.reference.object_id] + ("满足" if node.expected == "SATISFIED" else "不满足")
            return operand(node.left) + " " + _SYMBOLS[node.op] + (
                " " + operand(node.right) if node.right is not None else "")

        groups = []
        for g in self.form.groups:
            text = show(g.test)
            if g.mode == "COUNT":
                text = f"按对象去重计数（{text}）{_SYMBOLS.get(g.count_op, '？')}{g.count if g.count is not None else '？'}"
            groups.append(dict(id=g.id, name=g.name or g.id, applicability=show(g.applies) if g.applies else "沿用整条",
                               decision=_SYMBOLS.get(g.quantifier, "") + text))
        return dict(applicability=show(self.form.applies) if self.form.applies else "无额外限定",
                    groups=groups, decision=show(self.form.combination),
                    outcomes=["SATISFIED", "UNSATISFIED", "UNKNOWN", "NOT_APPLICABLE"])

    def inspect(self):
        form = self.form
        if len(self.inputs) != len(form.inputs):
            raise RuleIssue("inputs")
        if form.subject:
            self.route("subject", form.subject, [])
        else:
            self.issue("subject", "REQUIRED")
        if not form.constraint:
            self.issue("constraint", "REQUIRED")
        if form.applies:
            self.condition(form.applies, "applies", form.subject, "applies")
        if not form.groups:
            self.issue("groups", "REQUIRED")
        ids = set()
        for index, group in enumerate(form.groups):
            path = f"groups.{index}"
            if group.id in ids:
                raise RuleIssue(path + ".id")
            ids.add(group.id)
            subject = group.subject or form.subject
            count = group.mode == "COUNT"
            if group.steps:
                self.route(path + ".steps", form.subject, group.steps, many=count or bool(group.quantifier))
                if subject != group.steps[-1].target:
                    raise RuleIssue(path + ".subject", "UNRESOLVED_REFERENCE")
            elif group.subject and group.subject != form.subject:
                self.route(path + ".subject", subject, [])
                self.issue(path, "PATH_REQUIRED")
            if count:
                if group.count is None or not group.count_op:
                    self.issue(path, "COUNT_REQUIRED")
                if group.quantifier:
                    self.issue(path, "INVALID_QUANTIFIER")
            elif group.count_op or group.count is not None:
                self.issue(path, "UNEXPECTED_COUNT")
            if group.applies:
                self.condition(group.applies, path + ".applies", subject, "applies")
            if group.test:
                self.condition(group.test, path + ".test", subject, "decision")
            else:
                self.issue(path + ".test", "REQUIRED")

        def groups(node, depth=1):
            if depth > 8:
                raise RuleIssue("combination")
            if isinstance(node, GroupRef):
                return {node.id}
            return set().union(*(groups(item, depth + 1) for item in node.args))

        if not form.combination:
            self.issue("combination", "REQUIRED")
        elif groups(form.combination) != ids:
            self.issue("combination", "GROUP_MISMATCH")
        for index, item in enumerate(form.inputs):
            if item.name not in self.used:
                self.issue(f"inputs.{index}", "UNUSED_INPUT")
        return dict(check_status="INCOMPLETE" if self.issues else "STATIC_PASSED", issues=self.issues,
                    paths=self.paths, dependencies=self.references, summary=self.summary(), executable=False)

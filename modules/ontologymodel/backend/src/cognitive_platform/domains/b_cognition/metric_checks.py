"""Static metric checks. Never evaluate a formula or fetch business rows here."""

from datetime import date, datetime
from decimal import Decimal
import re

from .metric_drafts import Arithmetic, Constant, Facts, FieldPath, Logic, MetricIssue, Parameter, Result


_NUMBERS = {"decimal", "integer", "float", "double"}
_SQL_NUMBERS = {"decimal", "numeric", "float", "double", "tinyint", "smallint", "mediumint",
                "int", "integer", "bigint", "real"}


def compatible(value, datatype):
    if isinstance(value, Parameter):
        return value.datatype == datatype or datatype in _NUMBERS - {"integer"} and value.datatype in _NUMBERS
    if isinstance(value, list):
        return all(compatible(item, datatype) for item in value)
    if datatype == "boolean":
        return type(value) is bool
    if datatype in _NUMBERS:
        return type(value) in (str, int) and bool(re.fullmatch(
            r"-?\d{1,30}" if datatype == "integer" else r"-?\d{1,30}(\.\d{1,12})?", str(value)))
    if type(value) is not str:
        return False
    try:
        if datatype == "date":
            return date.fromisoformat(value).isoformat() == value
        if datatype == "dateTime":
            return "T" in value and datetime.fromisoformat(value).tzinfo is not None
    except ValueError:
        return False
    return datatype == "string"


class MetricCheck:
    def __init__(self, resolve):
        self.resolve = resolve
        self.issues = []
        self.parameters = {}
        self.terms = set()
        self.fields = []

    def issue(self, path, code):
        self.issues.append(dict(path=path, code=code))

    def field(self, item, path, role, *, many=False):
        if item.unresolved:
            self.issue(path, "BIND_FIELD")
            return None
        if not item.field and role != "dimension":
            raise MetricIssue(path, "UNRESOLVED_REFERENCE")
        result = self.resolve(item, role, many, path)
        for code in result["issues"]:
            self.issue(path, code)
        typ = result.get("datatype")
        self.fields.append(dict(path=path, datatype=typ, cardinality=result["cardinality"],
                                mapping_candidates=result.get("mapping_candidates", [])))
        if role == "time" and typ == "time":
            self.issue(path, "DATE_REQUIRED")
        return typ

    def condition(self, node, path, term=None):
        if isinstance(node, Logic):
            for i, arg in enumerate(node.args):
                self.condition(arg, f"{path}.args.{i}", term)
            return
        same_rows = term and term.steps and term.steps == node.field.steps
        typ = self.field(node.field, path + ".field", "condition", many=bool(same_rows or node.quantifier))
        if term and node.field.steps and not same_rows and not node.quantifier:
            self.issue(path, "FILTER_SCOPE")
        if isinstance(node.value, FieldPath):
            other = self.field(node.value, path + ".value", "condition",
                               many=bool(same_rows and node.value.steps == term.steps))
            if (node.field.steps != node.value.steps or node.op == "CONTAINS" and typ != "string"
                    or typ and other and typ != other and not {typ, other} <= _NUMBERS
                    or typ == "boolean" and node.op not in ("EQ", "NE")):
                self.issue(path + ".value", "INCOMPATIBLE_FIELDS")
            return
        if isinstance(node.value, Parameter):
            param = node.value
            if self.parameters.setdefault(param.parameter, param.datatype) != param.datatype:
                self.issue(path, "PARAMETER_CONFLICT")
        if typ and node.value is not None:
            if (not compatible(node.value, typ) or node.op == "CONTAINS" and typ != "string"
                    or node.op in ("LT", "LE", "GT", "GE") and typ not in _NUMBERS | {"date", "dateTime"}):
                self.issue(path + ".value", "TYPE_MISMATCH")

    def expression(self, node, path):
        if isinstance(node, Constant):
            return "1"
        if isinstance(node, Arithmetic):
            a = self.expression(node.left, path + ".left")
            b = self.expression(node.right, path + ".right")
            if node.op == "DIV" and isinstance(node.right, Constant) and not Decimal(node.right.value):
                self.issue(path + ".right", "ZERO_DIVISOR")
            if node.op in ("ADD", "SUB"):
                if a and b and a != b:
                    self.issue(path, "UNIT_MISMATCH")
                return a or b
            if node.op == "DIV" and a == b and a:
                return "1"
            if b == "1":
                return a
            return b if node.op == "MUL" and a == "1" else None

        if node.id in self.terms:
            self.issue(path + ".id", "DUPLICATE_TERM")
        self.terms.add(node.id)
        count = node.op in ("COUNT", "COUNT_DISTINCT")
        self.field(node.field, path + ".field", "dimension" if count else "measure",
                   many=bool(node.collection))
        if bool(node.keys) != (node.collection == "DEDUPLICATE"):
            self.issue(path + ".keys", "DEDUPLICATION_KEY")
        for i, key in enumerate(node.keys):
            if key.steps != node.field.steps:
                self.issue(f"{path}.keys.{i}", "KEY_SCOPE")
            self.field(key, f"{path}.keys.{i}", "dimension", many=True)
        if node.where:
            self.condition(node.where, path + ".where", node.field)
        return node.unit

    def facts(self, source):
        if source.expression:
            unit = self.expression(source.expression, "source.expression")
            if not self.terms:
                self.issue("source.expression", "MEASURE_REQUIRED")
            if unit and unit != "1" and self.form.unit and self.form.unit != unit:
                self.issue("unit", "UNIT_MISMATCH")
        else:
            self.issue("source.expression", "REQUIRED")
        if source.where:
            self.condition(source.where, "source.where")
        if source.date_field:
            self.field(source.date_field, "source.date_field", "time")
        for i, dim in enumerate(source.dimensions):
            if dim in source.dimensions[:i]:
                self.issue(f"source.dimensions.{i}", "DUPLICATE_DIMENSION")
            self.field(dim, f"source.dimensions.{i}", "dimension")

    def result(self, source, columns):
        if not source.resource:
            self.issue("source.resource", "REQUIRED")
        for key in ("measure", "row_key", "grain", "batch"):
            if not getattr(source, key):
                self.issue("source." + key, "REQUIRED")
        if source.dimensions is None:
            self.issue("source.dimensions", "CONFIRM_DIMENSIONS")
        if source.time_role and not source.date_column:
            self.issue("source.date_column", "REQUIRED")
        if source.date_column and not source.time_role:
            self.issue("source.time_role", "REQUIRED")
        if source.merge in ("RATIO", "WEIGHTED_AVG"):
            if (not source.numerator or not source.denominator or source.numerator == source.denominator
                    or source.measure in (source.numerator, source.denominator)):
                self.issue("source.merge", "CONTRIBUTIONS_REQUIRED")
        elif source.numerator or source.denominator:
            self.issue("source.merge", "UNEXPECTED_CONTRIBUTIONS")
        for key in ("dimensions", "row_key", "grain", "fixed"):
            values = getattr(source, key) or []
            if len(set(values)) != len(values) or source.measure in values:
                self.issue("source." + key, "INVALID_COLUMNS")
            if any(v not in columns for v in values):
                raise MetricIssue("source." + key, "UNRESOLVED_REFERENCE")
        for key in ("measure", "numerator", "denominator", "date_column"):
            col = getattr(source, key)
            if not col:
                continue
            if col not in columns:
                raise MetricIssue("source." + key, "UNRESOLVED_REFERENCE")
            allowed = {"date", "datetime", "timestamp"} if key == "date_column" else _SQL_NUMBERS
            if columns[col] not in allowed:
                self.issue("source." + key, "TYPE_MISMATCH")

    def inspect(self, form, columns):
        self.form = form
        for key in ("subject", "unit", "source"):
            if not getattr(form, key):
                self.issue(key, "REQUIRED")
        if form.output == "integer" and form.scale:
            self.issue("scale", "INTEGER_SCALE")
        source = form.source
        has_date = False
        if isinstance(source, Facts):
            self.facts(source)
            has_date = bool(source.date_field)
        if isinstance(source, Result):
            self.result(source, columns)
            has_date = bool(source.date_column)
        if form.date_policy == "UNSET" or has_date != (form.date_policy == "FIELD"):
            self.issue("date_policy", "CONFIRM_DATE")
        return dict(issues=self.issues, fields=self.fields, parameters=self.parameters,
                    check_status="INCOMPLETE" if self.issues else "CHECKED", executable=False)

"""Validate references and static types without invoking an execution provider."""

from pydantic import BaseModel, TypeAdapter, ValidationError

from .b2_model import (
    B1Reference, B2Error, EvidenceRule, FieldReference, MetricExpression, MetricFactsSource, MetricResultSource,
    Parameter, Value, literal_valid,
)
from .b2_rules import references
from .metric_drafts import Facts, Result


_XSD = "http://www.w3.org/2001/XMLSchema#"
_SOURCE = TypeAdapter(Facts | Result)


def program_references(definition):
    """Only typed semantic fields in an approved V3 source are dependencies."""
    program = getattr(definition, "program", None)
    if program is None:
        return ()
    try:
        source = _SOURCE.validate_json(program.source_json)
    except ValidationError:
        raise B2Error("INVALID_EXPRESSION") from None

    def walk(value):
        if isinstance(value, B1Reference):
            yield value
        elif isinstance(value, list):
            for item in value:
                yield from walk(item)
        elif isinstance(value, BaseModel):
            for field in type(value).model_fields:
                yield from walk(getattr(value, field))

    return tuple(dict.fromkeys(walk(source)))


def expression_references(expression):
    if expression is None:
        return ()
    if type(expression) is EvidenceRule:
        return tuple(dict.fromkeys(references(expression)))
    refs = list(expression.joins)
    conditions = expression.filters
    if isinstance(expression, MetricExpression):
        refs.append(expression.grain)
        refs.extend(item.field for item in expression.group_by)
        if expression.period is not None:
            refs.append(expression.period.field)
        if expression.select_latest is not None:
            refs.extend((expression.select_latest.version_order.field, expression.select_latest.tie_break.field))
        conditions += (expression.numerator,)
    else:
        conditions += (*expression.applies, expression.abnormal_when)
    for condition in conditions:
        refs.append(condition.left.field)
        if type(condition.right) is FieldReference:
            refs.append(condition.right.field)
    return tuple(dict.fromkeys(refs))


def validate_expression(expression, resolve):
    if type(expression) is EvidenceRule:
        raise B2Error("RULE_DEPENDENCIES_REQUIRED")
    parameters = {item.name: item.datatype for item in expression.inputs}
    if len(parameters) != len(expression.inputs):
        raise B2Error("INVALID_EXPRESSION")

    def field(value):
        unit = resolve(value.field)
        if value.field.kind != "DATATYPE_PROPERTY" or unit.ranges != (_XSD + value.datatype,):
            raise B2Error("INVALID_FIELD_TYPE")
        if not unit.domains or not set(unit.domains) <= subjects:
            raise B2Error("UNBOUND_EXPRESSION_FIELD")
        return value.datatype

    def datatype(value):
        if type(value) is FieldReference:
            return field(value)
        if type(value) is Parameter:
            return parameters.get(value.name)
        if type(value) is Value and literal_valid(value):
            return value.datatype
        return None

    def condition(item):
        left = field(item.left)
        if left != datatype(item.right) or (left == "string" and item.operator != "EQ"):
            raise B2Error("INVALID_OPERAND")

    joins = []
    for join in expression.joins:
        unit = resolve(join)
        if join.kind != "OBJECT_PROPERTY" or len(unit.domains) != 1 or len(unit.ranges) != 1:
            raise B2Error("INVALID_JOIN")
        joins.append((unit.domains[0], unit.ranges[0]))

    if isinstance(expression, MetricExpression):
        resolve(expression.grain)
        if expression.grain.kind != "CLASS":
            raise B2Error("INVALID_GRAIN")
        subjects = {expression.grain.iri}
    else:
        subjects = set(resolve(expression.abnormal_when.left.field).domains)
    for source, target in joins:
        if source not in subjects:
            raise B2Error("UNBOUND_JOIN")
        subjects.add(target)

    for item in expression.filters:
        condition(item)
    if isinstance(expression, MetricExpression):
        if expression.select_latest is not None:
            selection = expression.select_latest
            if (field(selection.version_order) != "integer" or field(selection.tie_break) != "string"
                    or resolve(selection.version_order.field).domains != resolve(selection.tie_break.field).domains):
                raise B2Error("INVALID_SELECTION")
        if expression.period is not None and field(expression.period) != "date":
            raise B2Error("INVALID_PERIOD")
        for item in expression.group_by:
            field(item)
        condition(expression.numerator)
    else:
        for item in expression.applies:
            condition(item)
        condition(expression.abnormal_when)


def _metric_arguments(arguments):
    by_name = {argument.name: argument for argument in arguments}
    if len(by_name) != len(arguments) or not all(literal_valid(argument) for argument in arguments):
        raise B2Error("INVALID_INPUT")
    return by_name


def validate_metric_slice(definition, requested, policy):
    """确认调用参数与专业口径相符。定义中的固定过滤条件始终由版本摘要绑定。"""
    inputs = {item.name: item.datatype for item in policy.inputs}
    if len(inputs) != len(policy.inputs) or policy.unit != definition.unit:
        raise B2Error("REFERENCE_UNAVAILABLE")
    expression = definition.expression
    if expression is not None:
        period_field = expression.period.field if expression.period is not None else None
        if (policy.period_field != period_field
                or any(inputs.get(item.name) != item.datatype for item in expression.inputs)):
            raise B2Error("REFERENCE_UNAVAILABLE")

    if ((requested.date_role, requested.grain, requested.unit) != (policy.date_role, policy.grain, policy.unit)
            or not policy.start <= requested.start < requested.end <= policy.end):
        raise B2Error("INVALID_INPUT")
    observed_at = requested.observed_at
    if ((policy.requires_observation and observed_at is None)
            or (observed_at is not None and not requested.start <= observed_at.date() < requested.end)):
        raise B2Error("INVALID_INPUT")

    arguments = _metric_arguments(requested.arguments)
    if {name: argument.datatype for name, argument in arguments.items()} != inputs:
        raise B2Error("INVALID_INPUT")

    # v1 的时间参数是原表达式的一部分，不能以另一组值绕过统一切片。
    if expression is not None and expression.period is not None:
        bounds = {"GE": requested.start.isoformat(), "LT": requested.end.isoformat()}
        for condition in expression.filters:
            if condition.left == expression.period and type(condition.right) is Parameter:
                if condition.operator not in bounds:
                    raise B2Error("REFERENCE_UNAVAILABLE")
                if arguments[condition.right.name].value != bounds[condition.operator]:
                    raise B2Error("INVALID_INPUT")


def validate_metric_source(requested, selection, source, calculation=None):
    """校验单条显式路径的结构。真实范围与来源证明由拥有方签发并在消费时重验。"""
    if selection.mode == "RESULT":
        if type(source) is not MetricResultSource or source.contribution_proof_ref is None:
            raise B2Error("REFERENCE_UNAVAILABLE")
        bound = source.result_slice
        if (requested.model_dump(exclude={"arguments"}) != bound.model_dump(exclude={"arguments"})
                or _metric_arguments(requested.arguments) != _metric_arguments(bound.arguments)):
            raise B2Error("REFERENCE_UNAVAILABLE")
        return

    if type(source) is not MetricFactsSource:
        raise B2Error("REFERENCE_UNAVAILABLE")
    if source.requires_common_observation and requested.observed_at is None:
        raise B2Error("INVALID_INPUT")
    dimensions = {argument.name for argument in requested.arguments}
    collections = source.collections
    sources = {(item.resource.source_id, item.resource.source_revision) for item in collections}
    if len(sources) != 1 or len({item.name for item in collections}) != len(collections):
        raise B2Error("REFERENCE_UNAVAILABLE")
    factor = calculation.operands[1] if calculation and calculation.operation == "CONVERT_NET" else None
    for item in collections:
        if (len(set(item.keys)) != len(item.keys) or len(set(item.dimensions)) != len(item.dimensions)
                or not set(item.dimensions) <= dimensions
                or (source.requires_common_observation and item.unit != ("1" if item.name == factor else requested.unit))):
            raise B2Error("REFERENCE_UNAVAILABLE")

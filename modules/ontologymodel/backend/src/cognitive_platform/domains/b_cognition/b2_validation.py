"""Validate references and static types without invoking an execution provider."""

from .b2_model import (
    B2Error, FieldReference, MetricExpression, Parameter, Value, literal_valid,
)


_XSD = "http://www.w3.org/2001/XMLSchema#"


def expression_references(expression):
    if expression is None:
        return ()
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

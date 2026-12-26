"""Compare the indexed TTL declarations of two exact B1 versions."""

from collections import Counter

_FIELDS = ("kinds", "labels", "comments", "domains", "ranges", "superclasses",
           "restrictions", "modeling_status", "external_placeholder", "functional", "inverse_functional")
_PAGE_SIZE = 30
_EXPORT_BATCH_SIZE = 250
_PREVIEW_ITEMS = 12
_PREVIEW_CHARS = 512


def changed_fields(before, after):
    return [field for field in _FIELDS if before.get(field) != after.get(field)
            and (field not in ("functional", "inverse_functional") or field in before and field in after)]


def _values(value):
    return value if isinstance(value, list) else [] if value is None else [value]


def _preview(values):
    lines = []
    shortened = len(values) > _PREVIEW_ITEMS
    for item in values[:_PREVIEW_ITEMS]:
        if isinstance(item, (list, tuple)):
            line = " · ".join(str(part) for part in item if part is not None and part != "")
        elif isinstance(item, bool):
            line = "true" if item else "false"
        else:
            line = str(item)
        if len(line) > _PREVIEW_CHARS:
            shortened = True
            line = line[:_PREVIEW_CHARS] + "…"
        lines.append(line)
    return {"values": lines, "total": len(values), "truncated": shortened}


def _value_key(value):
    return tuple(value) if isinstance(value, (list, tuple)) else value


def _changed_indices(values, other):
    remaining = Counter(map(_value_key, other))
    result = []
    for index, value in enumerate(values):
        key = _value_key(value)
        if remaining[key]:
            remaining[key] -= 1
        else:
            result.append(index)
    return result


def compare_entity_values(before, after):
    result = []
    for field in changed_fields(before, after):
        old_values, new_values = _values(before.get(field)), _values(after.get(field))
        old, new = _preview(old_values), _preview(new_values)
        if not old["truncated"] and not new["truncated"]:
            old["changed_indices"] = _changed_indices(old_values, new_values)
            new["changed_indices"] = _changed_indices(new_values, old_values)
        result.append({"field": field, "before": old, "after": new})
    return result


def compare_structure(before, after, *, offset, action="", query="", change_type="", export_batch=False):
    old_entities = {row["iri"]: row for row in before["entities"]}
    new_entities = {row["iri"]: row for row in after["entities"]}
    changes = []
    for iri in sorted(old_entities.keys() | new_entities.keys()):
        old, new = old_entities.get(iri), new_entities.get(iri)
        fields = []
        if old is None:
            change_action = "ADDED"
        elif new is None:
            change_action = "REMOVED"
        else:
            fields = changed_fields(old, new)
            if not fields:
                continue
            change_action = "CHANGED"
        changes.append({"type": "ENTITY", "action": change_action, "iri": iri, "fields": fields})

    old_relations = {tuple(row) for row in before["relations"]}
    new_relations = {tuple(row) for row in after["relations"]}
    for change_action, relations in (("REMOVED", old_relations - new_relations), ("ADDED", new_relations - old_relations)):
        changes.extend({"type": "RELATION", "action": change_action, "source": source,
                        "predicate": predicate, "target": target}
                       for source, predicate, target in sorted(relations))

    totals = {"ADDED": 0, "REMOVED": 0, "CHANGED": 0}
    for change in changes:
        totals[change["action"]] += 1
    needle = query.casefold()
    matched = [change for change in changes
               if (not action or change["action"] == action)
               and (not change_type or change["type"] == change_type)
               and (not needle or any(needle in change.get(field, "").casefold()
                                      for field in ("iri", "source", "predicate", "target")))]
    end = offset + (_EXPORT_BATCH_SIZE if export_batch else _PAGE_SIZE)
    return {"totals": totals, "matched_count": len(matched), "items": matched[offset:end],
            "next_offset": end if end < len(matched) else None}

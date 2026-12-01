"""Compare the indexed TTL declarations of two exact B1 versions."""

_FIELDS = ("kinds", "labels", "comments", "domains", "ranges", "superclasses",
           "restrictions", "modeling_status", "external_placeholder")
_PAGE_SIZE = 30


def compare_structure(before, after, *, offset):
    old_entities = {row["iri"]: row for row in before["entities"]}
    new_entities = {row["iri"]: row for row in after["entities"]}
    changes = []
    for iri in sorted(old_entities.keys() | new_entities.keys()):
        old, new = old_entities.get(iri), new_entities.get(iri)
        fields = []
        if old is None:
            action = "ADDED"
        elif new is None:
            action = "REMOVED"
        else:
            fields = [field for field in _FIELDS if old.get(field) != new.get(field)]
            if not fields:
                continue
            action = "CHANGED"
        changes.append({"type": "ENTITY", "action": action, "iri": iri, "fields": fields})

    old_relations = {tuple(row) for row in before["relations"]}
    new_relations = {tuple(row) for row in after["relations"]}
    for action, relations in (("REMOVED", old_relations - new_relations), ("ADDED", new_relations - old_relations)):
        changes.extend({"type": "RELATION", "action": action, "source": source,
                        "predicate": predicate, "target": target}
                       for source, predicate, target in sorted(relations))

    totals = {"ADDED": 0, "REMOVED": 0, "CHANGED": 0}
    for change in changes:
        totals[change["action"]] += 1
    end = offset + _PAGE_SIZE
    return {"totals": totals, "items": changes[offset:end], "next_offset": end if end < len(changes) else None}

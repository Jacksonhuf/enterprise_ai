"""Deterministic ranking over caller-authorized projection documents."""

from collections import defaultdict
import re
from unicodedata import normalize

from .a123_model import B3_TYPES


def _words(value):
    value = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", normalize("NFKC", value))
    return re.findall(r"[^\W_]+", value.casefold())


def _normal(value):
    return " ".join(_words(value))


def _near(left, right):
    if len(left) < 5 or len(right) < 5 or abs(len(left) - len(right)) > 1:
        return False
    if len(left) > len(right):
        left, right = right, left
    if len(left) == len(right):
        differences = [index for index, pair in enumerate(zip(left, right)) if pair[0] != pair[1]]
        return len(differences) == 1 or (len(differences) == 2 and differences[1] == differences[0] + 1
                                         and left[differences[0]] == right[differences[1]]
                                         and left[differences[1]] == right[differences[0]])
    return any(left == right[:index] + right[index + 1:] for index in range(len(right)))


def _strength(term, value, kind):
    if kind == "ID":
        return (130, "EXACT") if term == value else (0, "")
    needle, haystack = _normal(term), _normal(value)
    if not needle or not haystack:
        return 0, ""
    title = kind in ("NAME", "ALIAS", "LOCAL_NAME")
    if needle == haystack:
        return (112 if kind == "LOCAL_NAME" else 110 if kind == "NAME" else 104 if title else 72), "EXACT"
    if len(needle) <= 4 and needle.isascii() and needle.isalnum():
        return (65, "TOKEN") if needle in haystack.split() else (0, "")
    if len(needle) >= 2 and needle in haystack:
        return (82 if title else 62), "PARTIAL"
    if title and len(needle) <= 80 and _near(needle, haystack):
        return 58, "NEAR"
    return 0, ""


def _fields(document, entry):
    asset = document["asset"]
    if entry is None:
        yield "ID", asset["asset_id"], "A1/asset_id"
        yield "NAME", asset["name"], "A2/name"
        if asset["description"]:
            yield "DESCRIPTION", asset["description"], "A2/description"
        for tag in asset["tags"]:
            yield "TAG", tag, "A2/tag"
        return
    unit = entry["unit"]
    if unit is not None:
        iri = unit["iri"]
        yield "ID", iri, "B1/TTL.iri"
        yield "LOCAL_NAME", re.split(r"[/#:]", iri)[-1], "B1/TTL.iri"
    else:
        yield "ID", entry["object_id"], "professional/object_id"
    for section in entry["sections"]:
        yield section["kind"], section["text"], section["source"]


def _match(document, entry, terms):
    found = []
    for term, origin in terms:
        best = (0, "", "", "")
        for field, value, source in _fields(document, entry):
            strength, method = _strength(term, value, field)
            if strength:
                best = max(best, (strength, field, source, method))
        strength, field, source, method = best
        if strength:
            found.append((strength if origin != "EXPANDED" else strength * 3 // 5,
                          {"clue": term, "origin": origin, "field": field, "source": source, "match": method}))
    if not found:
        return 0, []
    score = max(strength for strength, _ in found) + min(9, (len(found) - 1) * 3)
    return score, [reason for _, reason in found]


def reference(document, entry=None, kind=None):
    if "resource_reference" in document:
        return document["resource_reference"]
    asset = document["asset"]
    result = {
        "version": asset["version"].get("package_version", asset["version"].get("professional_version")),
        "digest": document["digest"],
        "activation_revision": asset["version"]["activation_revision"],
    }
    if entry is not None and entry["unit"] is not None:
        unit = entry["unit"]
        result.update(iri=unit["iri"], semantic_kind=kind or unit["kinds"][0],
                      annotation_revision=entry["annotation_revision"])
    return result


def validated_endpoint(documents, value):
    asset_id, iri = value["asset_id"], value.get("iri")
    document = documents.get(asset_id)
    if document is None or not document["units"]:
        return None
    expected = reference(document)
    if (expected["version"], expected["digest"]) != (value["version"], value["digest"]):
        return None
    if iri is not None:
        for entry in document["units"]:
            unit = entry["unit"]
            if unit is not None and unit["iri"] == iri and value.get("semantic_kind") in unit["kinds"]:
                return asset_id, iri
        return None
    return asset_id, None


def _semantic_edges(document, by_iri):
    asset_id = document["asset"]["asset_id"]
    base = {"asset_id": asset_id, "version": reference(document)["version"], "digest": document["digest"]}
    for iri, entry in by_iri.items():
        unit = entry["unit"]
        for field in ("domains", "ranges", "superclasses"):
            for target in unit[field]:
                if target in by_iri and iri != target:
                    yield {"authority": "B1/TTL", "kind": field.upper(),
                           "source": dict(base, iri=iri, semantic_kind=unit["kinds"][0]),
                           "target": dict(base, iri=target, semantic_kind=by_iri[target]["unit"]["kinds"][0])}


def rank(documents, edges, query, *, semantic_assets=()):
    terms = {}
    for origin, values in (("QUERY", (query.query,) if query.query else ()), ("ORIGINAL", query.clues),
                           ("EXPANDED", query.expanded)):
        for term in values:
            key = term if re.match(r"[A-Za-z][A-Za-z0-9+.-]*:", term) else _normal(term)
            terms.setdefault(key, (term, origin))
    entries, hits, seeds, related = {}, {}, {}, defaultdict(list)
    semantic_edges = []
    for asset_id, document in documents.items():
        units = {entry["unit"]["iri"]: entry for entry in document["units"] if entry["unit"] is not None}
        entries.update({(asset_id, iri): entry for iri, entry in units.items()})
        if terms and query.include_related and asset_id in semantic_assets:
            semantic_edges.extend(_semantic_edges(document, units))
        asset_entry = next((entry for entry in document["units"] if entry["unit"] is None), None)
        for iri, entry in [(None, asset_entry), *units.items()]:
            if not terms and not query.unit_kind and iri is not None:
                continue
            if query.unit_kind and (iri is None or query.unit_kind not in entry["unit"]["kinds"]):
                continue
            score, reasons = _match(document, entry, terms.values())
            if iri is None and entry is not None:
                general_score, general_reasons = _match(document, None, terms.values())
                score = max(score, general_score)
                reasons += general_reasons
            if score or not terms:
                hits[(asset_id, iri)] = (score, reasons)
            if score >= 75 and any(reason["origin"] != "EXPANDED" for reason in reasons):
                seeds[(asset_id, iri)] = score
    for edge in (*edges, *semantic_edges) if seeds else ():
        endpoints = {(edge[side]["asset_id"], edge[side].get("iri")) for side in ("source", "target")}
        if endpoints.isdisjoint(seeds):
            continue
        source, target = (validated_endpoint(documents, edge[side]) for side in ("source", "target"))
        if source is None or target is None or source == target:
            continue
        for anchor, candidate, direction in ((source, target, "OUTGOING"), (target, source, "INCOMING")):
            if anchor not in seeds:
                continue
            unit = entries.get(candidate)
            if query.unit_kind and (unit is None or query.unit_kind not in unit["unit"]["kinds"]):
                continue
            evidence = dict(edge, direction=direction)
            if evidence not in related[candidate]:
                related[candidate].append(evidence)
    grouped = defaultdict(list)
    for key in hits.keys() | related.keys():
        asset_id, iri = key
        score, reasons = hits.get(key, (0, []))
        grouped[asset_id].append((iri, score, reasons, related.get(key, [])))
    ranked = []
    for asset_id, records in grouped.items():
        document = documents[asset_id]
        records.sort(key=lambda row: (-row[1], row[0] or ""))
        relations = []
        for _, _, _, links in records:
            for evidence in links:
                if evidence not in relations:
                    relations.append(evidence)
        asset = document["asset"]
        preferred = asset["kind"] in query.prefer_kinds or document.get("professional_type") in query.prefer_kinds or {
            "B2_TERM": "B2.1", "B2_METRIC": "B2.2", "B2_RULE": "B2.3",
            **{kind.name: category for kind, category in B3_TYPES.items()},
        }.get(asset["kind"]) in query.prefer_kinds
        score = records[0][1]
        matches = [
            {"reference": reference(document, entries.get((asset_id, iri)), query.unit_kind),
             "score": strength, "evidence": reasons[:8]}
            for iri, strength, reasons, _ in records if reasons or iri is not None
        ]
        ranked.append({
            **asset, "professional_name": document["professional_name"],
            "professional_domain": document["professional_domain"],
            "exact_reference": reference(document) if document["units"] else None,
            "score": score + (4 if preferred else 0), "type_preferred": preferred,
            "matches": matches[:8], "associations": relations[:8],
            "matches_truncated": len(matches) > 8 or len(relations) > 8,
            "match_kind": "DIRECT" if score else "RELATED" if relations else "FILTERED",
        })
    ranked.sort(key=lambda item: (item["match_kind"] == "RELATED", -item["score"], item["asset_id"]))
    return ranked


def ambiguous(results):
    candidates = defaultdict(set)
    for item in results:
        for match in item["matches"]:
            for evidence in match["evidence"]:
                if (evidence["origin"] != "EXPANDED" and evidence["match"] == "EXACT"
                        and evidence["field"] in {"ID", "NAME", "ALIAS", "LOCAL_NAME"}):
                    candidates[_normal(evidence["clue"])].add((item["asset_id"], match["reference"].get("iri")))
    return any(len(ids) > 1 for ids in candidates.values())

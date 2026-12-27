from base64 import b64decode
import codecs
from datetime import UTC, datetime
import json
import sys

import rdflib
from rdflib import BNode, Graph, Literal, OWL, RDF, RDFS, SH, URIRef
from rdflib.plugins.parsers.notation3 import BadSyntax


MODEL_STATUS = URIRef("urn:enterprise-cognitive-platform:supply-chain#modelingStatus")
PROFILE = ((OWL.Class, "CLASS"), (RDFS.Class, "CLASS"), (OWL.ObjectProperty, "OBJECT_PROPERTY"),
           (OWL.DatatypeProperty, "DATATYPE_PROPERTY"), (OWL.AnnotationProperty, "ANNOTATION_PROPERTY"),
           (RDF.Property, "PROPERTY"))


class LimitExceeded(ValueError):
    pass


class BoundedGraph(Graph):
    def __init__(self, ceiling):
        super().__init__()
        self.remaining = ceiling
        self.remaining_bytes = 8_388_608

    def add(self, triple):
        if not self.remaining:
            raise LimitExceeded("TRIPLE_LIMIT")
        self.remaining_bytes -= sum(len(term.encode("utf-8")) for term in triple)
        if self.remaining_bytes < 0:
            raise LimitExceeded("EXPANDED_TERM_BYTES_LIMIT")
        self.remaining -= 1
        return super().add(triple)

    def addN(self, quads):
        for subject, predicate, obj, context in quads:
            if context == self:
                self.add((subject, predicate, obj))
        return self


def guard(event, args):
    if (event == "open" or event.startswith(("socket.", "subprocess.", "ctypes."))
            or event in {"os.system", "os.spawn", "os.exec", "os.posix_spawn", "os.fork", "os.startfile"}):
        raise PermissionError("B1_WORKER_IO_DENIED")


def level(stage, status, validator, started, *diagnostics):
    return {"stage": stage, "status": status, "applicable": True, "validator": validator,
            "started": started, "diagnostics": diagnostics}


def now():
    return datetime.now(UTC).isoformat()


def iri_values(graph, subject, predicate):
    return sorted({str(value) for value in graph.objects(subject, predicate) if isinstance(value, URIRef)})


def literals(graph, subject, predicate):
    return sorted({(str(value), value.language or "", str(value.datatype or ""))
                   for value in graph.objects(subject, predicate) if isinstance(value, Literal)})


def restrictions(graph, subject):
    predicates = (OWL.someValuesFrom, OWL.allValuesFrom, OWL.hasValue, OWL.cardinality,
                  OWL.minCardinality, OWL.maxCardinality, OWL.onClass, OWL.onDataRange,
                  OWL.qualifiedCardinality, OWL.minQualifiedCardinality, OWL.maxQualifiedCardinality)
    results = set()
    for relation in (RDFS.subClassOf, OWL.equivalentClass):
        for node in graph.objects(subject, relation):
            if not isinstance(node, BNode) or (node, RDF.type, OWL.Restriction) not in graph:
                continue
            for prop in iri_values(graph, node, OWL.onProperty):
                for predicate in predicates:
                    for value in graph.objects(node, predicate):
                        if isinstance(value, (URIRef, Literal)):
                            results.add((str(relation), prop, str(predicate), value.n3()))
    return sorted(results)


def extract(graph, version):
    kinds = {}
    for rdf_type, kind in PROFILE:
        for subject in graph.subjects(RDF.type, rdf_type):
            if isinstance(subject, URIRef):
                kinds.setdefault(subject, set()).add(kind)
    entities, edges, problems = [], [], set()
    for subject, types in sorted(kinds.items()):
        if "OBJECT_PROPERTY" in types and "DATATYPE_PROPERTY" in types:
            raise ValueError("CONFLICTING_PROPERTY_TYPES")
        domains = iri_values(graph, subject, RDFS.domain)
        ranges = iri_values(graph, subject, RDFS.range)
        if types != {"CLASS"} and any(isinstance(value, Literal) for predicate in (RDFS.domain, RDFS.range)
                                      for value in graph.objects(subject, predicate)):
            raise ValueError("LITERAL_PROPERTY_ENDPOINT")
        tags = [value[0] for value in literals(graph, subject, MODEL_STATUS)]
        entities.append({"iri": str(subject), "kinds": sorted(types), "labels": literals(graph, subject, RDFS.label),
                         "comments": literals(graph, subject, RDFS.comment), "domains": domains, "ranges": ranges,
                         "superclasses": iri_values(graph, subject, RDFS.subClassOf),
                         "restrictions": restrictions(graph, subject) if "CLASS" in types else [], "modeling_status": tags,
                         "external_placeholder": "OPEN_EXTERNAL_ENTITY" in tags})
        if types.intersection({"OBJECT_PROPERTY", "DATATYPE_PROPERTY"}):
            entities[-1]["functional"] = (subject, RDF.type, OWL.FunctionalProperty) in graph
        if "OBJECT_PROPERTY" in types:
            entities[-1]["inverse_functional"] = (subject, RDF.type, OWL.InverseFunctionalProperty) in graph
            for source in domains:
                if ("CLASS" not in kinds.get(URIRef(source), ()) or
                        any(value[0] == "OPEN_EXTERNAL_ENTITY" for value in literals(graph, URIRef(source), MODEL_STATUS))):
                    problems.add(("SOURCE_CLASS_NOT_DECLARED", str(subject), source))
                    continue
                for target in ranges:
                    if len(edges) >= 20_000:
                        raise ValueError("RELATION_LIMIT")
                    edges.append([source, str(subject), target])
    class_iris = {item["iri"] for item in entities if "CLASS" in item["kinds"] and not item["external_placeholder"]}
    edge_index = sorted(edges)
    for iri in {item["iri"] for item in entities} | {item for edge in edges for item in edge}:
        if len(iri.encode("utf-8")) > 1024:
            raise ValueError("INDEX_IRI_LIMIT")
    for subject, value in graph.subject_objects(MODEL_STATUS):
        if isinstance(subject, URIRef) and isinstance(value, Literal) and "OPEN" in str(value):
            problems.add(("MODELING_OPEN", str(subject), str(value)))
    for subject in graph.subjects(RDF.type, OWL.Ontology):
        for value in graph.objects(subject, OWL.versionInfo):
            if str(value) != version:
                problems.add(("VERSION_INFO_OPEN", str(subject) if isinstance(subject, URIRef) else "", str(value)))
    imports = sorted({str(value) for value in graph.objects(None, OWL.imports) if isinstance(value, URIRef)})
    if any(not isinstance(value, URIRef) for value in graph.objects(None, OWL.imports)):
        raise ValueError("INVALID_IMPORT_IRI")
    return {"entities": entities, "relations": edge_index, "external": [edge for edge in edge_index if edge[2] not in class_iris],
            "imports": imports, "professional_open": sorted(problems), "triples": len(graph)}


def shacl(graph, raw, validator):
    started = now()
    if validator is None:
        return level(4, "BLOCKED", "PySHACL/unavailable", started, "SHACL_ENGINE_UNAVAILABLE")
    name = f"PySHACL/{getattr(validator, '__version__', 'unknown')}"
    shapes = BoundedGraph(20_000)
    try:
        shapes.parse(data=raw.decode("utf-8-sig"), publicID="https://b1.invalid/approved-shapes/", format="turtle")
        forbidden = {OWL.imports, SH.sparql, SH.select, SH.construct, SH.ask, SH.js, SH.jsLibrary, SH.jsLibraryURL}
        if forbidden.intersection(shapes.predicates()):
            return level(4, "BLOCKED", name, started, "SHACL_FEATURE_NOT_PERMITTED")
        conforms, _, _ = validator.validate(graph, shacl_graph=shapes, inference="none", do_owl_imports=False,
                                            advanced=False, js=False, inplace=True)
    except Exception:
        return level(4, "BLOCKED", name, started, "SHACL_EXECUTION_ERROR")
    return level(4, "PASSED" if conforms else "FAILED", name, started,
                 *(() if conforms else ("SHACL_NONCONFORMANCE",)))


def inspect(payload):
    validator = None
    if payload["shape"] is not None:
        try:
            import pyshacl as validator
        except ImportError:
            pass
    rdflib.NORMALIZE_LITERALS = False
    Graph().parse(data="@prefix b1: <urn:b1:warmup:> . b1:s b1:p b1:o .", format="turtle",
                  publicID="https://b1.invalid/")
    codecs.lookup("utf-8-sig")
    sys.addaudithook(guard)
    started = now()
    rdf_validator = f"RDFLib/{rdflib.__version__}"
    graph = BoundedGraph(payload["triples"])
    for member, encoded in payload["members"]:
        try:
            graph.parse(data=b64decode(encoded).decode("utf-8-sig"), format="turtle", publicID=payload["base"] + member)
        except LimitExceeded as error:
            return {"levels": [level(2, "FAILED", rdf_validator, started, (str(error), member))]}
        except BadSyntax as error:
            return {"levels": [level(2, "FAILED", rdf_validator, started, ("TURTLE_SYNTAX", member, error.lines + 1))]}
        except PermissionError:
            return {"levels": [level(2, "BLOCKED", rdf_validator, started, ("IO_DENIED", member))]}
        except (ValueError, SyntaxError, RecursionError):
            return {"levels": [level(2, "FAILED", rdf_validator, started, ("TURTLE_INVALID", member))]}
    levels = [level(2, "PASSED", rdf_validator, started)]
    started = now()
    try:
        index = extract(graph, payload["version"])
    except ValueError as error:
        levels.append(level(3, "FAILED", "B1-OWL-profile/1", started, str(error)))
        return {"levels": levels}
    levels.append(level(3, "PASSED", "B1-OWL-profile/1", started))
    if payload["shape"] is not None:
        levels.append(shacl(graph, b64decode(payload["shape"]), validator))
    return {"levels": levels, "index": index}


if __name__ == "__main__":
    result = inspect(json.load(sys.stdin.buffer))
    sys.stdout.buffer.write(json.dumps(result, ensure_ascii=True).encode("ascii"))

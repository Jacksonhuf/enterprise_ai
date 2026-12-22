"""Register isolated B1/A1 candidates for local planning facts; never authorize or activate."""

import argparse
import json

from rdflib import Graph, OWL, RDF, RDFS, URIRef, XSD

from cognitive_platform.domains.a_assets.a123_model import AssetKind, ProfessionalRef, Responsibility
from cognitive_platform.domains.a_assets.a5_model import Anchor, Resource
from cognitive_platform.domains.b_cognition.b1_model import Member, Model, Version
from prepare_inbound_mapping_draft import DB, local_connect
from scripts.poc.abc_val import commitment_history_mapping, supplier_performance_mapping
from scripts.seeds import c2_minimum as seed


def extract(source, mapping):
    selected = Graph()
    terms = {row.item_id: URIRef(row.iri) for row in mapping.items}
    for row in mapping.items:
        term = terms[row.item_id]
        kind = {"CLASS": OWL.Class, "OBJECT_PROPERTY": OWL.ObjectProperty,
                "DATA_PROPERTY": OWL.DatatypeProperty}[row.kind]
        if (term, RDF.type, kind) not in source:
            raise ValueError(f"Missing reviewed model term: {row.item_id}")
        predicates = [RDF.type, RDFS.label, RDFS.comment]
        if row.kind != "CLASS":
            target = terms[row.object] if row.kind == "OBJECT_PROPERTY" else XSD[row.datatype]
            if set(source.objects(term, RDFS.domain)) != {terms[row.subject]} or set(source.objects(term, RDFS.range)) != {target}:
                raise ValueError(f"Mismatched reviewed model term: {row.item_id}")
            predicates += [RDFS.domain, RDFS.range]
        for predicate in predicates:
            for triple in source.triples((term, predicate, None)):
                selected.add(triple)
    return ("\n".join(sorted(selected.serialize(format="nt").splitlines())) + "\n").encode()


def prepare(kind, apply):
    seed.connect = local_connect
    asset, domain_object, domain, version, digest, *_ = seed.prepared_inputs(seed.VERSION.model)
    if (str(domain_object), str(domain)) != (seed.VERSION.model.model, seed.VERSION.model.domain):
        raise ValueError("Unexpected effective base model")
    base = Version(seed.VERSION.model, version)
    model = Model(f"abc-val-{kind}", kind)
    candidate_version = Version(model, "1.0.0")
    ref = ProfessionalRef(AssetKind.B1_MODEL, model.model, model.domain)

    class Authority(seed.SeedSecurity):
        ACTIONS = frozenset({"b1.read", "b1.register", "b1.import", "a1.read", "a1.register", "a3.assign"})

        def eligible(self, evidence, subject):
            return evidence is self.operator and subject == seed.OWNER

    auth = Authority(asset, DB, model_version=base)
    auth.scopes.update((model.scope(), candidate_version.scope(), ref.scope()))
    providers = dict(identity_provider=auth, policy_provider=auth)
    b1 = seed.B1Service(seed.b1_mysql.MySQLRepository(local_connect), **providers)
    docs = b1.read_package(auth.operator, base)
    if docs["digest"] != digest:
        raise ValueError("Effective B1 version changed")
    graph = Graph()
    for name, data, _ in docs["members"]:
        if name.endswith(".ttl"):
            graph.parse(data=data, format="turtle")
    anchor = Anchor(domain=base.model.domain, model=base.model.model, version=base.version, digest=digest)
    def stub(name):
        return Resource(resource_id=name, source_id="draft-only", revision=1, source_revision=1)

    if kind == "supplier-performance":
        mapping = supplier_performance_mapping.candidate(anchor, stub("supplier"))
    else:
        mapping = commitment_history_mapping.candidate(anchor, stub("history"), stub("order"))
    member = Member(f"{kind}.ttl", extract(graph, mapping))
    result = {"model": f"{model.domain}/{model.model}@{candidate_version.version}", "applied": apply}
    if apply:
        if not b1.catalog(auth.operator, (model,)):
            b1.register(auth.operator, model, mapping.name)
        stored = b1.import_package(auth.operator, candidate_version, (member,))
        package = b1.read_package(auth.operator, candidate_version)
        if package["reviews"] or package["digest"] != stored["digest"] or package["members"][0][:2] != (member.name, member.content):
            raise ValueError("Unexpected candidate package state")
        assets = seed.AssetService(seed.a123_mysql.MySQLRepository(local_connect),
                                   seed.ProfessionalSources(b1=b1, c1=None, a5=None), directory=auth, **providers)
        candidate_asset = assets.register_asset(auth.operator, ref, responsibility=Responsibility(seed.OWNER))
        if assets.find_by_professional_ref(auth.operator, ref) != candidate_asset:
            raise ValueError("Candidate readback mismatch")
        result.update(asset_id=candidate_asset, digest=stored["digest"], reviewed=False, activated=False)
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("kind", choices=("supplier-performance", "commitment-history"))
    cli.add_argument("--register-draft", action="store_true")
    args = cli.parse_args()
    print(json.dumps(prepare(args.kind, args.register_draft)))

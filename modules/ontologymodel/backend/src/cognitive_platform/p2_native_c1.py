"""Restricted #479 metadata registration of the tested MySQL source groups.

This operator uses real C1 APIs and G1 authorization. It never connects to a
shared graph administrator or supplies synthetic delegated physical access.
"""
import hashlib
import json
from pathlib import Path
from dataclasses import asdict

from cognitive_platform.domains.c_resources.c1_model import C1Error, DataSource, DataResource, Relational, Origin
from cognitive_platform.domains.g_governance.access_control import Grant
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import PrincipalKind

PLAN_DIGEST = "6bd7492bf6c7d0c503a6212d31d0c0d3c811cebe12421f4787e5b9037869f2f8"
RESOURCE_DIGEST = "08706c442bfc769f5a81d8c966a91c6f989c2cc367be931a4adf4826ca036000"
MANIFEST_DIGEST = "040d25e464918cb155bf852d2fb87bd6857a84da90711479c0343964b8e641ce"
GROUPS = {
    "c1-erp": ("erp", "t04-p2-erp", "供应链业务源", "P2.ERP_RO", "ontology_demo_database", 16),
    "c1-lineage": ("erp_graph_inputs", "t04-erp-graph-inputs", "供应链图投影来源", "P2.ERP_GRAPH_INPUTS_RO", "ontology_demo_database", 17),
    "c1-facts": ("facts", "t04-p2-facts", "供应链平台事实", "P2.FACTS_RO", "cognitive_platform_data", 16),
}


def _load(path, expected):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("P2 C1 input digest mismatch")
    return json.loads(raw)


def _id(key):
    return "t04-" + key.replace(".", "-").replace("_", "-")


def load_inputs(folder):
    folder = Path(folder)
    plan = _load(folder/"plan.json", PLAN_DIGEST)
    records = _load(folder/"resources.json", RESOURCE_DIGEST)["resources"]
    manifest = _load(folder/"manifest.json", MANIFEST_DIGEST)
    if plan["mode"] != "basic" or len(plan["base"]) != 32 or len(records) != 50:
        raise ValueError("Unexpected P2 basic scope")
    by_key = {r["key"]: r for r in records}
    if len(by_key) != 50 or manifest["batch"] != "t04-sc-p2-mixed-v2":
        raise ValueError("Unexpected P2 batch or duplicate keys")
    result = {}
    all_ids = set()
    for operation, (group, source_id, title, ref, db, count) in GROUPS.items():
        selected = plan["sources"][group]
        keys = selected["resources"]
        if selected["credential_ref"] != ref or len(set(keys)) != count or len(keys) != count:
            raise ValueError("P2 source group mismatch")
        source = DataSource(source_id, "MYSQL", title, "127.0.0.1", 3306, ref)
        source.validate()
        resources=[]
        for key in keys:
            record = by_key[key]
            if record["type"]!="RELATIONAL" or record["schema"]!=db or record["source"]!=("facts" if group=="facts" else "erp"):
                raise ValueError("P2 resource bound to wrong source")
            location = Relational(db, record["table"], "TABLE", record["supply_mode"])
            obj = DataResource(_id(key),source_id,record["table"],location,
                               origins=tuple(Origin(_id(origin),manifest["batch"]) for origin in record["origins"]))
            obj.validate()
            if obj.resource_id in all_ids:
                raise ValueError("P2 resource collision")
            all_ids.add(obj.resource_id)
            resources.append(obj)
        result[operation] = source,tuple(resources)
    if len(all_ids)!=49 or any(o.resource_id not in all_ids for _,resources in result.values() for r in resources for o in r.origins):
        raise ValueError("Unexpected C1 resource set")
    return result


class ExactC1Policy:
    """Only grants the named authenticated user exact metadata write or read scopes."""
    def __init__(self, subject, inputs):
        self.subject = subject
        self.scopes = set()
        for source, resources in inputs.values():
            source_scope = "c1/source/"+source.source_id
            self.scopes.add(frozenset((source_scope,)))
            for resource in resources:
                self.scopes.add(frozenset((source_scope, "c1/resource/"+resource.resource_id,
                    *("c1/resource/"+origin.resource_id for origin in resource.origins))))

    def grant(self, principal, request):
        if (principal.kind is PrincipalKind.USER and principal.subject == self.subject
                and request.resource == "c1.metadata" and request.action in ("c1.register", "c1.read")
                and request.scope in self.scopes):
            return Grant(principal,request.action,request.resource,request.scope)
        return None


def _existing(read):
    try:return read()
    except C1Error as exc:
        if exc.code!="NOT_FOUND":raise
        return None


def _check_source(row, source):
    if (row is None or not row.get("enabled") or row.get("revision")!=1
            or any(row.get(k)!=getattr(source,k) for k in ("source_id","kind","title","host","port","credential_ref"))):
        raise ValueError("C1 source readback mismatch")


def _check_resource(row, obj):
    expected = {(o.resource_id,o.batch_id) for o in obj.origins}
    if (row is None or row.get("revision")!=1 or row.get("source_id")!=obj.source_id
            or row.get("resource_id")!=obj.resource_id or row.get("kind")!="RELATIONAL"
            or row.get("title")!=obj.title or row.get("supply_mode")!=obj.location.supply_mode
            or any(row.get("location",{}).get(k)!=getattr(obj.location,k) for k in ("database","object_name","object_type"))
            or {(o["resource_id"],o["batch_id"]) for o in row.get("origins",[])}!=expected):
        raise ValueError("C1 resource readback mismatch")


def register_group(service,evidence,operation,inputs):
    """Idempotent exact registration; a conflict stops rather than overwrites."""
    source,resources=inputs[operation]
    read_source=lambda: service.get_source(evidence,source.source_id)
    old=_existing(read_source)
    if old is None:
        service.register_source(evidence,source,require_enabled=True)
    else:
        _check_source(old,source)
    _check_source(read_source(),source)
    created=0
    for obj in resources:
        def read():
            return service.get_resource(evidence,obj.resource_id,source_ids=(source.source_id,),
                                        related_ids=tuple(o.resource_id for o in obj.origins))
        old=_existing(read)
        if old is None:
            service.register_resource(evidence,obj,source_revision=1)
            created+=1
        else:
            _check_resource(old,obj)
        _check_resource(read(),obj)
    return {"source_id":source.source_id,"source_enabled":True,"source_revision":1,
            "resources_verified":len(resources),"resources_created":created,
            "status":"REGISTERED","physical_access":"VERIFIED_SEPARATELY_NOT_DELEGATED"}

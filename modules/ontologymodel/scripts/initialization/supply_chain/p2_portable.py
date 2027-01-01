"""P2 portable inputs and clean-room smoke. Python 3.11+, no project imports."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
PIN = "040d25e464918cb155bf852d2fb87bd6857a84da90711479c0343964b8e641ce"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def encoded(data):
    return (json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)+"\n").encode()


def inputs(mode):
    files = {}
    def take(name, source=None, digest=None):
        path = source or HERE/name
        data = path.read_text(encoding="utf-8").encode()
        if digest:
            require(sha256(data).hexdigest() == digest, "Source drift: "+name)
        files[name] = data
        return data

    manifest = json.loads(take("package_v2/manifest.json",digest=PIN))
    for name,digest in manifest["files"].items():
        take("package_v2/"+name,digest=digest)
    def read(name):
        return json.loads(files["package_v2/"+name+".json"])
    schema = read("metadata/empty-schema-plan")
    for row in schema["changes"]:
        take(row["file"], HERE.parents[2]/row["file"], row["sha256"])
    for name in ("p2_isolated.py","p2_portable.py","P2-PORTABLE.md"):
        take(name)

    resources = read("metadata/resources")
    sources = {"erp":[],"erp_graph_inputs":[],"facts":[],"graph":[]}
    for r in resources["resources"]:
        source = r["source"]
        if source == "erp" and r["table"] in manifest["graph_sources"]:
            source = "erp_graph_inputs"
        sources[source].append(r["key"])
    require(resources["status"]=="CANDIDATE" and list(map(len,sources.values()))==[16,17,16,1],
            "C1 candidates differ")
    catalog = read("mappings/catalog")
    slots = [k for k,m in catalog.items() if m["kind"]=="RELATIONAL"]
    relationships = [{"group":k, **r} for k,m in catalog.items() for r in m.get("relationships",[])]
    require(len(slots)==3 and len({encoded(r) for r in relationships})==28 and
            all(m["approval"]=="PENDING" for m in catalog.values()), "A5 candidates differ")
    metrics, rules = read("knowledge/metrics"), read("knowledge/rules")
    codes = [manifest["ontology"]["model"],*read("knowledge/workbench"),*metrics,*rules]
    require(len(set(codes))==len(codes)==32,"Base assets differ")
    plan = dict(mode=mode, state="INPUTS_ONLY", base=codes,
                sources={k:dict(resources=v,credential_ref="P2."+k.upper()+"_RO") for k,v in sources.items()},
                mappings=dict(relational=slots,graph=relationships), c2_required=slots)
    if mode=="full":
        extensions = json.loads(take("handbook_extensions.json"))
        require(set(extensions)=={"term","quantity","rule","experience"} and
                len(set(codes)|set(extensions))==36,"Extension keys differ")
        metric = extensions["quantity"]
        fields = {f["column"]:f["iri"] for f in catalog[metric["mapping"]]["tables"][metric["table"]]["fields"]}
        require(set(metric["axes"])<=set(fields) and fields[metric["field"]].endswith("#"+extensions["term"]["property"])
                and extensions["rule"]["metric"]=="quantity" and extensions["experience"]["references"]==
                ["PurchaseOrder","quantity","rule"],"Check extension references")
        fg = HERE.parents[4]/"scripts/fg/initialization/supply-chain-p2"
        for name in ("assistant.json","model.json","capabilities.json","system.md","tools.md","validation-inputs.json","resolve_app.py"):
            take("fg/"+name, fg/name)
        profile = json.loads(files["fg/assistant.json"])
        model = json.loads(files["fg/model.json"])
        require(set(model)=={"model_id","model","base_url","temperature","stream","enable_thinking"}
                and model["base_url"]=="https://api.siliconflow.cn/v1"
                and model["model"]=="deepseek-ai/DeepSeek-V4-Flash"
                and model["model_id"]==profile["model_id"],"Check model preset")
        caps = json.loads(files["fg/capabilities.json"])
        refs = profile["assets"]
        execute = sorted(set(refs)&(set(metrics)|set(rules)|{"quantity","rule"}))
        require(len(refs)==len(set(refs))==35 and set(refs)<=set(codes)|set(extensions)
                and set(caps["scoped_metrics"])==set(execute)-set(rules)-{"rule"}
                and set(caps["scoped_metrics"].values())<=set(profile["plants"])
                and set(extensions)<=set(refs) and len(execute)==16 and
                len(set(caps["tool_names"]))==5,"Check application references")
        plan.update(extensions=["term","quantity","rule","experience"],application=dict(read=refs,invoke=execute,
                    plants=profile["plants"],tool_names=caps["tool_names"]))
    files["plan.json"] = encoded(plan)
    files["checksums.json"] = encoded({k:sha256(v).hexdigest() for k,v in files.items()})
    return files


def verify(root):
    require(not root.is_symlink(),"Use a real directory")
    require(not (root/"checksums.json").is_symlink(),"Use a regular checksum file")
    sums = json.loads((root/"checksums.json").read_bytes())
    paths = list(root.rglob("*"))
    require(not any(p.is_symlink() for p in paths) and
            {p.relative_to(root).as_posix() for p in paths if p.is_file()} == set(sums)|{"checksums.json"},
            "Unexpected or missing files")
    for name,digest in sums.items():
        require(sha256((root/name).read_bytes()).hexdigest()==digest,"Local change: "+name)
    package = root/"package_v2"
    require(sums["package_v2/manifest.json"]==PIN,"Different P2 baseline")
    manifest = json.loads((package/"manifest.json").read_bytes())
    for name,digest in manifest["files"].items():
        require(sums["package_v2/"+name]==digest,"Package changed: "+name)
    for row in json.loads((package/"metadata/empty-schema-plan.json").read_bytes())["changes"]:
        require(sums[row["file"]]==row["sha256"],"Migration changed")
    plan = json.loads((root/"plan.json").read_bytes())
    mode = plan["mode"]
    require(mode in ("basic","full") and (root/"fg").exists()==(mode=="full")
            and (root/"handbook_extensions.json").exists()==(mode=="full"),"Mode mismatch")
    print(mode, "verified inputs",len(sums),"base",len(plan["base"]),"extra",len(plan.get("extensions",[])))
    return manifest


def prepare(mode, root):
    files = inputs(mode)
    if root.exists():
        verify(root)
        require((root/"checksums.json").read_bytes()==files["checksums.json"],"Different kit, use a new directory")
        print("unchanged")
        return
    root.mkdir(parents=True,exist_ok=False)
    for name,data in files.items():
        dest = root/name
        dest.parent.mkdir(exist_ok=True,parents=True)
        with dest.open("xb") as out:
            out.write(data)
    verify(root)


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    actions = cli.add_subparsers(dest="action",required=True)
    for action in ("preflight","prepare"):
        sub = actions.add_parser(action)
        sub.add_argument("mode",choices=("basic","full"))
        if action=="prepare":
            sub.add_argument("directory",type=Path)
    actions.add_parser("verify")
    actions.add_parser("smoke").add_argument("engine",choices=("mysql","neo4j","both"))
    args = cli.parse_args()
    if args.action=="preflight":
        print("checked source files",len(inputs(args.mode)))
    elif args.action=="prepare":
        prepare(args.mode,args.directory)
    else:
        manifest = verify(HERE)
        if args.action=="smoke":
            import p2_isolated
            if args.engine in ("mysql","both"):
                p2_isolated.mysql(HERE,manifest)
            if args.engine in ("neo4j","both"):
                p2_isolated.graph(HERE,manifest)

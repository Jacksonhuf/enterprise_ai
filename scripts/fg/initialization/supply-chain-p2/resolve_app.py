"""Build the expected F configuration from target-authorized logical bindings only."""
import json
from pathlib import Path


def resolve(folder, bindings):
    folder = Path(folder)
    app = json.loads((folder/"assistant.json").read_bytes())
    caps = json.loads((folder/"capabilities.json").read_bytes())
    selected = [bindings[k] for k in app["assets"]]
    if (not selected or any(not isinstance(v,str) or not v or v.strip()!=v for v in selected)
            or len(set(selected)) != len(selected)):
        raise ValueError("Missing or ambiguous target bindings")
    prompt = (folder/app["prompt"]).read_text(encoding="utf-8")+"\n"+(folder/"tools.md").read_text(encoding="utf-8")
    return dict(basic={k:app[k] for k in ("name","description")},
                model_prompt=dict(model_id=app["model_id"],prompt=prompt),
                conversation_defaults=app["conversation_defaults"],
                capability_refs=dict(asset_refs=[dict(asset_id=uid) for uid in selected],
                                     service_refs=caps["service_refs"],tool_names=caps["tool_names"]))


if __name__ == "__main__":
    import argparse
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("bindings",type=Path)
    cli.add_argument("snapshot",type=Path,help="F release export to compare, or a new draft with --prepare")
    cli.add_argument("--prepare",action="store_true",help="Write a new local draft only, never publish")
    args = cli.parse_args()
    expected = resolve(Path(__file__).resolve().parent,json.loads(args.bindings.read_bytes()))
    if args.prepare:
        data = (json.dumps(expected,ensure_ascii=False,indent=2)+"\n").encode()
        with args.snapshot.open("xb") as stream:
            stream.write(data)
        print("F draft prepared. No publication or grants performed.")
    elif expected != json.loads(args.snapshot.read_bytes()):
        raise ValueError("Target release differs from expected application")
    else:
        print("F snapshot matches logical bindings, prompts, tools and model alias")

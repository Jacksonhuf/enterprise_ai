"""Portable package checks do not use Docker, databases or user credentials."""
import json
import runpy
import subprocess
import sys

import pytest

from scripts.initialization.supply_chain import p2_portable as kit
from scripts.initialization.supply_chain import p2_isolated


@pytest.mark.parametrize("local_mysql", [False, True])
def test_disposable_boundary(monkeypatch, local_mysql):
    calls = []
    cid = "a" * 64

    def fake(*args):
        calls.append(args)
        if args[0] == "run" or (args[0] == "ps" and ("stop", "--time", "15", cid) not in calls):
            return cid
        return ""

    monkeypatch.setattr(p2_isolated, "docker", fake)
    monkeypatch.setenv("DOCKER_HOST", "tcp://remote.invalid")
    with pytest.raises(ValueError):
        with p2_isolated.instance("mysql:8.4.13", "", local_mysql=local_mysql):
            pytest.fail("remote daemon accepted")
    assert not calls
    monkeypatch.setenv("DOCKER_HOST", "unix:///var/run/docker.sock")
    with pytest.raises(RuntimeError, match="callback failed"):
        with p2_isolated.instance("mysql:8.4.13", "", local_mysql=local_mysql):
            raise RuntimeError("callback failed")
    args = calls[0]
    assert "--pull=never" in args and "--rm" in args
    if local_mysql:
        assert args[args.index("--publish")+1] == "127.0.0.1::3306"
    else:
        assert "--network=none" in args and "--publish" not in args
    assert [a for a in calls if a[0] == "stop"] == [("stop", "--time", "15", cid)]


@pytest.mark.parametrize("mode",["basic","full"])
def test_inputs(tmp_path,mode):
    root = tmp_path/"P2 inputs"/mode
    kit.prepare(mode,root)
    original = (root/"checksums.json").read_bytes()
    kit.prepare(mode,root)
    assert original == (root/"checksums.json").read_bytes()
    plan = json.loads((root/"plan.json").read_bytes())
    assert len(plan["base"]) == 32
    assert len(set(sum((s["resources"] for s in plan["sources"].values()),[]))) == 50
    assert len(plan["c2_required"]) == 3 and len(plan["mappings"]["graph"]) == 28
    assert (root/"fg").exists() == (mode=="full")
    assert (root/"handbook_extensions.json").exists() == (mode=="full")
    assert not list(root.rglob("*.dpapi"))
    if mode=="basic":
        assert "extensions" not in plan and "application" not in plan
        with pytest.raises(ValueError):
            kit.prepare("full",root)
    else:
        assert len(plan["extensions"]) == 4
        fg = root/"fg"
        resolve = runpy.run_path(str(fg/"resolve_app.py"))["resolve"]
        ids = {k:str(i) for i,k in enumerate(plan["application"]["read"])}
        result = resolve(fg,ids)
        assert len(result["capability_refs"]["asset_refs"]) == 35
        assert len(result["capability_refs"]["tool_names"]) == 5
        assert len(plan["application"]["invoke"]) == 16
        assert result["model_prompt"]["prompt"] == (fg/"system.md").read_text(encoding="utf-8")+"\n"+(fg/"tools.md").read_text(encoding="utf-8")
        with pytest.raises(ValueError):
            resolve(fg,dict(ids,quantity=ids["term"]))
        with pytest.raises(KeyError):
            resolve(fg,{})
        with pytest.raises(ValueError):
            resolve(fg,dict(ids,quantity=" " + ids["term"]))
        bindings = tmp_path/"bindings.json"
        bindings.write_text(json.dumps(ids), encoding="utf-8")
        draft = tmp_path/"draft.json"
        args = [sys.executable,"-I","-B",str(fg/"resolve_app.py"),str(bindings),str(draft)]
        subprocess.run(args+["--prepare"], check=True)
        assert json.loads(draft.read_bytes()) == result
        subprocess.run(args, check=True)
        draft.write_bytes(b"{}")
        assert subprocess.run(args+["--prepare"], capture_output=True).returncode != 0
        assert draft.read_bytes() == b"{}"
        assert subprocess.run(args, capture_output=True).returncode != 0
    plan_path = root/"plan.json"
    plan_path.write_bytes(b"edited")
    with pytest.raises(ValueError,match="Local change"):
        kit.prepare(mode,root)
    assert plan_path.read_bytes()==b"edited"


def test_unexpected_file(tmp_path):
    root = tmp_path/"basic"
    kit.prepare("basic",root)
    (root/"extra.txt").write_text("unexpected",encoding="utf-8")
    with pytest.raises(ValueError,match="Unexpected"):
        kit.verify(root)

"""Launch a read-only loopback candidate for the authorized four-manifest demo."""

import json
import os
from pathlib import Path
import subprocess
import sys
import time

import httpx

from prepare_planning_fact_mappings import CANDIDATES
from prepare_planning_fact_runtime import ROOT, write_exact


APP = "42/app_9fdb954ba1f799914d0ec004"
USER = "42/demo-user"
PORT = 18086


def stage():
    if os.geteuid():
        raise ValueError("Local operator only")
    pid = int((ROOT / "a4-e2e.pid").read_text())
    proc = Path("/proc") / str(pid)
    cwd = proc.joinpath("cwd").resolve()
    if cwd.name != "ontologymodel" or subprocess.check_output(["ss", "-ltnH", f"sport = :{PORT}"], text=True).strip():
        raise ValueError("Expected the existing host and a free loopback candidate port")
    env = dict(x.split("=", 1) for x in proc.joinpath("environ").read_bytes().decode().split("\0") if "=" in x)
    manifests = env["ABC_C2_MANIFEST_FILES"].split(",")
    approvals = env["ABC_PREPROD_EXTRA_APPROVAL_FILES"].split(",")
    if manifests != [str(ROOT / "manifest.json"), str(ROOT / "purchase-inbound-preview/manifest.json")]:
        raise ValueError("Existing local C2 configuration changed")
    policy = json.loads(Path(env["ABC_PREPROD_POLICY_FILE"]).read_bytes())
    if len(policy["additional_c2"]) != 1:
        raise ValueError("Expected baseline and previously reviewed inbound binding")
    for kind, (asset, _, resource) in CANDIDATES.items():
        manifest = ROOT / f"{kind}-preview/manifest.json"
        binding = json.loads(manifest.read_bytes())
        if (binding["asset_id"] != asset or binding["scope"]["applications"] != [APP]
                or binding["scope"]["users"] != [USER] or binding["config"]["revision"] != 1):
            raise ValueError("Unexpected C2 consumer scope")
        # History includes the reviewed order reference target; it does not
        # gain another query root (the history scope lists only ATP commitments).
        resource_ids = [resource[0]] + (["abc-customer-orders"] if kind == "commitment-history" else [])
        policy["additional_c2"].append({k: binding[k] for k in ("asset_id", "mapping_id", "query_id", "dependency_revision")}
                                       | {"source_id": binding["connection"]["source_id"], "resource_ids": resource_ids})
        for principal in (APP, USER):
            entry = policy["principals"][principal]
            if asset in entry["assets"]:
                raise ValueError("Unexpected previously approved asset")
            entry["assets"].append(asset)
            entry.setdefault("models", []).append({"domain": f"abc-val-{kind}", "model": kind, "version": "1.0.0"})
        manifests.append(str(manifest))
        approvals.append(str(ROOT / f"{kind}-approval.json"))
    output = ROOT / "planning-facts-candidate"
    output.mkdir(mode=0o700, exist_ok=True)
    policy_path = output / "policy.json"
    write_exact(policy_path, json.dumps(policy, sort_keys=True).encode())
    env.update(ABC_C2_MANIFEST_FILES=",".join(manifests), ABC_PREPROD_EXTRA_APPROVAL_FILES=",".join(approvals),
               ABC_PREPROD_POLICY_FILE=str(policy_path))
    args = [sys.executable, "-c", 'import uvicorn; from cognitive_platform.domains.a_assets import a4_service; '
            'a4_service.OBSERVATION_SECONDS=15.0; uvicorn.run("cognitive_platform.trusted_host:app_from_env",'
            f'factory=True,host="127.0.0.1",port={PORT})']
    with (output / "abc.log").open("ab") as log:
        child = subprocess.Popen(args, cwd=cwd, env=env, stdout=log, stderr=log, stdin=subprocess.DEVNULL, start_new_session=True)
    try:
        with httpx.Client(timeout=2, trust_env=False) as client:
            for _ in range(40):
                if child.poll() is not None:
                    raise RuntimeError("Candidate exited; inspect private logs")
                try:
                    if client.get(f"http://127.0.0.1:{PORT}/readyz").status_code == 200:
                        (output / "abc.pid").write_text(str(child.pid))
                        print(f"Four-manifest candidate ready on loopback {PORT}; active ABC unchanged")
                        return
                except httpx.TransportError:
                    pass
                time.sleep(.3)
            raise RuntimeError("Candidate did not pass readiness")
    except BaseException:
        if child.poll() is None:
            child.terminate()
            child.wait(8)
        raise


if __name__ == "__main__":
    stage()

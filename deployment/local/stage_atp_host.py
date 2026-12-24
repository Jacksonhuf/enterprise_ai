"""Launch a loopback ABC candidate with the synthetic ATP plan manifest added."""

import json
import os
from pathlib import Path
import subprocess
import sys
import time

import httpx

from prepare_qualification_mapping import ASSET as QUAL_ASSET
from prepare_atp_mapping import ASSET, MAPPING, RESOURCE
from prepare_atp_model_package import MODEL, VERSION
from prepare_atp_runtime import APP, ROOT


PORT = 18086
USER = "42/demo-user"
MANIFEST = ROOT / "atp-plan-acceptance-preview/manifest.json"
APPROVAL = ROOT / "atp-plan-acceptance-approval.json"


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
    expected_map = ["manifest.json", "purchase-inbound-preview/manifest.json", "supplier-performance-preview/manifest.json",
                    "commitment-history-preview/manifest.json", "substitution-qualification-preview/manifest.json", "work-center-acceptance-preview/manifest.json"]
    if manifests != [str(ROOT / n) for n in expected_map]:
        raise ValueError("Existing local C2 configuration changed")
    policy = json.loads(Path(env["ABC_PREPROD_POLICY_FILE"]).read_bytes())
    if len(policy["additional_c2"]) != 5:
        raise ValueError("Expected the six reviewed manifests before adding ATP plans")
    binding = json.loads(MANIFEST.read_bytes())
    if (binding["asset_id"] != ASSET or binding["mapping_id"] != MAPPING
            or binding["scope"]["applications"] != [APP] or binding["scope"]["users"] != [USER]
            or binding["config"]["revision"] != 1):
        raise ValueError("Unexpected ATP plan C2 consumer scope")
    if any(row["asset_id"] == ASSET for row in policy["additional_c2"]):
        raise ValueError("ATP plan asset already in policy")
    policy["additional_c2"].append({
        "asset_id": ASSET, "mapping_id": MAPPING, "query_id": binding["query_id"],
        "dependency_revision": binding["dependency_revision"],
        "source_id": binding["connection"]["source_id"], "resource_ids": [RESOURCE],
    })
    for principal in (APP, USER):
        entry = policy["principals"][principal]
        if ASSET in entry["assets"]:
            raise ValueError("Unexpected previously approved asset")
        entry["assets"].append(ASSET)
        entry.setdefault("models", []).append({"domain": MODEL.domain, "model": MODEL.model, "version": VERSION.version})
    manifests.append(str(MANIFEST))
    approvals.append(str(APPROVAL))
    output = ROOT / "atp-plan-host"
    output.mkdir(mode=0o700, exist_ok=True)
    policy_path = output / "policy.json"
    raw = json.dumps(policy, sort_keys=True).encode()
    if policy_path.exists() and policy_path.read_bytes() != raw:
        raise ValueError("Existing candidate policy differs")
    if not policy_path.exists():
        with os.fdopen(os.open(policy_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
            f.write(raw)
    env.update(ABC_C2_MANIFEST_FILES=",".join(manifests), ABC_PREPROD_EXTRA_APPROVAL_FILES=",".join(approvals),
               ABC_PREPROD_POLICY_FILE=str(policy_path))
    args = [sys.executable, "-c", 'import uvicorn; from cognitive_platform.domains.a_assets import a4_service; '
            'a4_service.OBSERVATION_SECONDS=15.0; uvicorn.run("cognitive_platform.trusted_host:app_from_env",'
            f'factory=True,host="127.0.0.1",port={PORT})']
    with (output / "abc.log").open("ab") as log:
        child = subprocess.Popen(args, cwd=cwd, env=env, stdout=log, stderr=log, stdin=subprocess.DEVNULL, start_new_session=True)
    try:
        with httpx.Client(timeout=2, trust_env=False) as client:
            for _ in range(45):
                if child.poll() is not None:
                    raise RuntimeError("Candidate exited; inspect private logs")
                try:
                    if client.get(f"http://127.0.0.1:{PORT}/readyz").status_code == 200:
                        (output / "abc.pid").write_text(str(child.pid))
                        print(f"Seven-manifest candidate ready on loopback {PORT}; active ABC unchanged")
                        return
                except httpx.TransportError:
                    pass
                time.sleep(0.3)
            raise RuntimeError("Candidate did not pass readiness")
    except BaseException:
        if child.poll() is None:
            child.terminate()
            child.wait(8)
        raise


if __name__ == "__main__":
    stage()

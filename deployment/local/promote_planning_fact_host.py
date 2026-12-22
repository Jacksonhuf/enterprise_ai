"""Promote a verified local candidate on the existing port, restoring the old host on failure."""

import os
from pathlib import Path
import signal
import subprocess
import time

import httpx

from prepare_planning_fact_runtime import ROOT
from stage_planning_fact_host import PORT


def observe(path, port):
    pid = int(path.read_text())
    proc = Path("/proc") / str(pid)
    args = [os.fsdecode(x) for x in proc.joinpath("cmdline").read_bytes().split(b"\0") if x]
    cwd = proc.joinpath("cwd").resolve()
    if cwd.name != "ontologymodel" or "uvicorn.run" not in args[-1] or f'host="127.0.0.1",port={port}' not in args[-1]:
        raise ValueError("Expected exact local ABC process and port")
    env = dict(x.split("=", 1) for x in proc.joinpath("environ").read_bytes().decode().split("\0") if "=" in x)
    return pid, args, env, cwd


def main():
    if os.geteuid():
        raise ValueError("Local operator only")
    path = ROOT / "a4-e2e.pid"
    baseline = observe(path, 18082)
    candidate_path = ROOT / "planning-facts-candidate"
    candidate = observe(candidate_path / "abc.pid", PORT)
    if candidate[0] == baseline[0] or candidate[2].get("ABC_PREPROD_POLICY_FILE") != str(candidate_path / "policy.json"):
        raise ValueError("Unexpected candidate")
    candidate[1][-1] = candidate[1][-1].replace(f'host="127.0.0.1",port={PORT}', 'host="127.0.0.1",port=18082')

    def launch(observation):
        _, args, env, cwd = observation
        with (ROOT / "a4-e2e-restart.log").open("ab") as log:
            p = subprocess.Popen(args, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
        path.write_text(str(p.pid))
        return p

    def ready(process):
        with httpx.Client(timeout=1, trust_env=False) as client:
            for _ in range(55):
                if process.poll() is not None:
                    break
                try:
                    if client.get("http://127.0.0.1:18082/readyz").status_code == 200:
                        return True
                except httpx.HTTPError:
                    pass
                time.sleep(.2)
        return False

    os.kill(baseline[0], signal.SIGTERM)
    for _ in range(100):
        if not subprocess.check_output(["ss", "-ltnH", "sport = :18082"], text=True).strip():
            break
        time.sleep(.1)
    else:
        raise RuntimeError("Previous listener still occupies port 18082")
    promoted = launch(candidate)
    if not ready(promoted):
        if promoted.poll() is None:
            promoted.terminate()
            promoted.wait(timeout=8)
        if not ready(launch(baseline)):
            raise RuntimeError("Original host recovery failed; see private log")
        raise RuntimeError("Promoted host failed; original host restored")
    os.kill(candidate[0], signal.SIGTERM)
    print("Local ABC ready on its original port with the four approved manifests")


if __name__ == "__main__":
    main()

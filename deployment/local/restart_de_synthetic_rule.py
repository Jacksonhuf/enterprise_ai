"""Restart local D/E with the opt-in synthetic net-gap rule, restoring on failure."""

import os
from pathlib import Path
import re
import signal
import subprocess
import time

import httpx


LOG = Path("/var/lib/abc-470/de-synthetic-restart.log")
PID_FILE = Path("/var/lib/abc-470/de-synthetic.pid")
ADDED = {
    "DE_ENABLE_SYNTHETIC_NETTED_RULE": "1",
    "DE_SYNTHETIC_QUALIFICATION_MANIFEST": "/var/lib/abc-470/substitution-qualification-preview/manifest.json",
    "DE_ENABLE_SYNTHETIC_WORKCENTER_LOAD": "1",
    "DE_SYNTHETIC_WORKCENTER_MANIFEST": "/var/lib/abc-470/work-center-acceptance-preview/manifest.json",
    "DE_ENABLE_SYNTHETIC_ATP": "1",
    "DE_SYNTHETIC_ATP_MANIFEST": "/var/lib/abc-470/atp-plan-acceptance-preview/manifest.json",
}


def listener():
    text = subprocess.check_output(["ss", "-ltnpH", "sport = :8034"], text=True)
    matches = re.findall(r"pid=(\d+)", text)
    if len(set(matches)) != 1:
        raise ValueError("Expected one local D/E listener")
    pid = int(matches[0])
    proc = Path("/proc") / str(pid)
    args = [os.fsdecode(x) for x in proc.joinpath("cmdline").read_bytes().split(b"\0") if x]
    cwd = proc.joinpath("cwd").resolve()
    env = dict(x.split("=", 1) for x in proc.joinpath("environ").read_bytes().decode().split("\0") if "=" in x)
    if (cwd.name != "ontoexec" or "app.compat_api:app" not in args
            or args[args.index("--port") + 1] != "8034"):
        raise ValueError("Unexpected process listening on local D/E port")
    return pid, args, cwd, env


def launch(args, cwd, env):
    fd = os.open(LOG, os.O_CREAT | os.O_APPEND | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "ab") as log:
        return subprocess.Popen(args, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                                stdout=log, stderr=log, start_new_session=True)


def ready(process):
    with httpx.Client(timeout=1.5, trust_env=False) as client:
        for _ in range(80):
            if process.poll() is not None:
                return False
            try:
                if client.get("http://127.0.0.1:8034/healthz").status_code == 200:
                    return True
            except httpx.HTTPError:
                pass
            time.sleep(0.25)
    return False


def main():
    if os.geteuid():
        raise ValueError("Run as the local operator")
    pid, args, cwd, old_env = listener()
    new_env = {**old_env, **ADDED}
    os.kill(pid, signal.SIGTERM)
    for _ in range(80):
        if not subprocess.check_output(["ss", "-ltnH", "sport = :8034"], text=True).strip():
            break
        time.sleep(0.1)
    else:
        raise RuntimeError("D/E listener did not stop")
    process = launch(args, cwd, new_env)
    if not ready(process):
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=10)
        recovered = launch(args, cwd, old_env)
        if not ready(recovered):
            raise RuntimeError("D/E recovery failed; inspect private log")
        raise RuntimeError("Opt-in D/E process failed; previous environment restored")
    PID_FILE.write_text(str(process.pid))
    print(f"D/E ready on its original port with opt-in synthetic rule; pid {process.pid}")


if __name__ == "__main__":
    main()

from base64 import b64encode
from hashlib import sha256
from importlib.metadata import PackageNotFoundError, version
import json
import os
from pathlib import Path
import subprocess
import sys
from threading import Event, Timer

from .b1_model import B1Error, level, now


def installed(name):
    try:
        return version(name)
    except PackageNotFoundError:
        return None


def run_worker(command, payload, timeout):
    environment = {key: os.environ[key] for key in ("SystemRoot", "WINDIR") if key in os.environ}
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          env=environment, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as process:
        expired = Event()

        def terminate():
            if process.poll() is None:
                expired.set()
                process.kill()

        watchdog = Timer(timeout, terminate)
        watchdog.start()
        try:
            output, _ = process.communicate(payload)
        finally:
            watchdog.cancel()
            watchdog.join()
        if expired.is_set():
            raise TimeoutError
        if process.returncode != 0:
            raise ValueError("RDF_WORKER_EXIT")
        return output


def validation_levels(package_level, rdf_levels=(), shape=None):
    by_stage = {item["stage"]: item for item in (package_level, *rdf_levels)}
    for stage, validator in ((2, f"RDFLib/{installed('rdflib') or 'unavailable'}"), (3, "B1-OWL-profile/1"),
                             (4, f"PySHACL/{installed('pyshacl') or 'unavailable'}")):
        by_stage.setdefault(stage, level(stage, "NOT_APPLICABLE" if stage == 4 and shape is None else "NOT_RUN", validator))
    if shape is not None:
        by_stage[4] = {**by_stage[4], "shape_digest": sha256(shape).hexdigest()}
    return tuple(by_stage[stage] for stage in range(1, 5))


def inspect_version(key, members, package_level, limits, shape=None):
    started = now()
    payload = json.dumps({"base": f"https://b1.invalid/{key.model.domain}/{key.model.model}/",
                          "version": key.version, "triples": limits.triples,
                          "members": [(member.name, b64encode(member.content).decode("ascii")) for member in members],
                          "shape": None if shape is None else b64encode(shape).decode("ascii")}).encode("ascii")
    failure = None
    try:
        response = json.loads(run_worker([sys.executable, "-I", "-B", str(Path(__file__).with_name("b1_worker.py"))],
                                         payload, limits.timeout))
    except TimeoutError:
        failure = "HARD_TIMEOUT"
    except (OSError, ValueError):
        failure = "RDF_WORKER_UNAVAILABLE"
    if failure:
        blocked = level(2, "BLOCKED", f"RDFLib/{installed('rdflib') or 'unavailable'}", started, failure)
        raise B1Error("VALIDATION_BLOCKED", validation_levels(package_level, (blocked,), shape))
    levels = validation_levels(package_level, response["levels"], shape)
    statuses = {item["status"] for item in levels}
    if "FAILED" in statuses:
        raise B1Error("VALIDATION_FAILED", levels)
    if statuses - {"PASSED", "NOT_APPLICABLE"}:
        raise B1Error("VALIDATION_BLOCKED", levels)
    return levels, response["index"]

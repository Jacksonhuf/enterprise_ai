"""Private Ontop process binding for this validation, using real HTTP and JDBC."""

from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import socket
import subprocess
from threading import Thread
from time import monotonic, sleep

from cognitive_platform.domains.c_resources.c2_model import Binding, C2Error, digest
from cognitive_platform.domains.c_resources.c2_ontop import Deployment, OntopAdapter
from cognitive_platform.domains.c_resources.c2_query import compile_query
from scripts.poc.abc_val.real_database import FACTS, HOST, PORT, account, require
from scripts.poc.be10.isolated_run import ONTOP, _read_log, java_command, safe_java_env


PORTS = (18720, 18721, 18722, 18723)
PACKAGES = {
    "lib/ontop-cli-5.5.0.jar": "8cbcc390fca315be7ce3c74cde997aa4d476d87e51a57560af5f73e82ac58181",
    "jdbc/mysql-connector-j-26.10.0.jar": "cef70caf532833c9ab8f41f74773ce22c08bf503fad215c9c2ee1e9db87e759e",
}
SETTINGS = f"""jdbc.url=jdbc:mysql://{HOST}:{PORT}/{FACTS}?allowLoadLocalInfile=false
jdbc.driver=com.mysql.cj.jdbc.Driver
jdbc.user={account("ontop")}
ontop.applicationName=abc-val-isolated
ontop.queryLogging=true
ontop.queryLogging.includeSparqlQuery=true
ontop.queryLogging.includeReformulatedQuery=true
"""


def check_components():
    found = {name: sha256((ONTOP / name).read_bytes()).hexdigest() for name in PACKAGES}
    require(found == PACKAGES, "ONTOP_PACKAGE_DIGEST_MISMATCH")
    java = shutil.which("java.exe")
    require(java is not None, "JAVA_NOT_AVAILABLE")
    jdk = subprocess.run([java, "-version"], capture_output=True, timeout=15, env=safe_java_env())
    release = subprocess.run(java_command(java) + ["--version"], capture_output=True, timeout=15, env=safe_java_env())
    require(jdk.returncode == 0 and b'17.0.20.1' in jdk.stderr + jdk.stdout
            and release.returncode == 0 and b'ontop version 5.5.0' in release.stdout + release.stderr,
            "COMPONENT_VERSION_MISMATCH")
    with ExitStack() as stack:
        for port in PORTS:
            check_port(port, stack)
    return java, {"ontop": "5.5.0", "java": "17.0.20.1", "connector_j": "26.10.0",
                  "jar_sha256": found, "preflight_ports": PORTS}


def check_port(port, stack):
    guard = stack.enter_context(socket.socket())
    if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
        guard.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    guard.bind((HOST, port))


def listener(pid, port):
    output = subprocess.run(["netstat.exe", "-ano", "-p", "tcp"], capture_output=True, text=True,
                            errors="replace", timeout=8)
    require(output.returncode == 0, "LISTENER_INSPECTION_FAILED")
    addresses = [fields[1] for line in output.stdout.splitlines() if len(fields := line.split()) == 5
                 and fields[0] == "TCP" and fields[1].endswith(f":{port}")
                 and fields[2] in ("0.0.0.0:0", "[::]:0")]
    owned = [fields[1] for line in output.stdout.splitlines() if len(fields := line.split()) == 5
             and fields[0] == "TCP" and fields[-1] == str(pid) and fields[1].endswith(f":{port}")
             and fields[2] in ("0.0.0.0:0", "[::]:0")]
    if addresses:
        require(addresses == owned == [f"{HOST}:{port}"], "ONTOP_LISTENER_NOT_ISOLATED")
    return bool(owned)


def sanitized_sql(text):
    # Persist only reformulated SQL for fixed synthetic requests, without surrounding transport logs.
    pieces = re.split(r"\bSELECT\b", text, maxsplit=1, flags=re.IGNORECASE)
    if len(pieces) != 2:
        return None
    sql = ("SELECT" + pieces[1]).strip()
    if len(sql) > 16_384 or re.search(r"(?i)\b(?:jdbc:|password|credential|token|https?://)", sql):
        return None
    return sql


class RealEndpoint:
    def __init__(self, java, directory, read_password, record):
        self.java, self.directory, self.password = java, Path(directory), read_password
        self.record, self.c2 = record, None
        self.deployments, self.configs, self.logs, self.processes = {}, {}, {}, []
        self.fail_next = False
        self.before_load = None
        self.prove_scope = None

    def load(self, evidence, ref):
        config = self.c2.export_candidate(evidence, ref)
        if self.before_load is not None:
            self.before_load(ref)
        require(sha256(config.obda.encode()).hexdigest() == config.obda_digest
                and sha256(config.ontology).hexdigest() == config.ontology_digest, "BUNDLE_DIGEST_MISMATCH")
        entry = {"ref": ref.model_dump(mode="json"), "obda_digest": config.obda_digest,
                 "ontology_digest": config.ontology_digest}
        self.record.append(entry)
        folder = self.directory / f"{ref.digest}-r{ref.revision}"
        folder.mkdir()
        obda = config.obda
        if self.fail_next:
            self.fail_next = False
            obda = "ABC-VAL deliberately invalid candidate, never deployed\n"
            entry["fault"] = "invalid_derived_copy"
        (folder / "mapping.obda").write_bytes(obda.encode())
        (folder / "ontology.ttl").write_bytes(config.ontology)
        (folder / "ontop.properties").write_bytes(SETTINGS.encode())
        command = java_command(self.java)
        options = ["-m", "mapping.obda", "-t", "ontology.ttl", "-p", "ontop.properties"]
        env = safe_java_env(self.password)
        validation = subprocess.run(command + ["validate"] + options, cwd=folder, env=env,
                                    capture_output=True, timeout=50)
        output = validation.stdout + validation.stderr
        entry["validate_exit"] = validation.returncode
        if validation.returncode != 0 or b"Validation completed" not in output:
            entry["validation_error_classes"] = sorted(set(re.findall(
                r"\b[A-Z][a-zA-Z]+(?:Exception|Error)\b", output.decode(errors="replace"),
            )))[:16]
            raise C2Error("ONTOP_VALIDATION_FAILED")
        if obda != config.obda:
            raise C2Error("ABC_VAL_BAD_CANDIDATE_UNEXPECTED_PASS")
        port = PORTS[len(self.processes)]
        with ExitStack() as stack:
            check_port(port, stack)
        process = subprocess.Popen(command + ["endpoint", "--port", str(port), "--disable-portal-page"] + options,
                                   cwd=folder, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   text=True, encoding="utf-8", errors="replace")
        entry["pid"] = process.pid
        reformulations, errors, ready = {}, [], [False]
        worker = Thread(target=_read_log, args=(process.stdout, reformulations, errors, ready), daemon=True)
        self.processes.append((process, worker, entry))
        worker.start()
        end = monotonic() + 30
        while not ready[0] or not listener(process.pid, port):
            require(process.poll() is None, "ONTOP_ENDPOINT_EXITED")
            require(monotonic() < end, "ONTOP_START_TIMEOUT")
            sleep(0.25)
        entry.update(port=port, verified_listener=f"{HOST}:{port}")
        url = f"http://{HOST}:{port}/sparql"
        self.configs[ref] = config
        self.logs[ref] = reformulations
        require(self.prove_scope is not None, "CANDIDATE_SCOPE_PROOF_REQUIRED")
        proof = self.prove_scope(config, url)
        entry["scope_proof"] = proof
        binding = Binding(config=ref, validation_ref="abcval-validate." + ref.digest,
                          instance_ref=f"abcval-{port}-{process.pid}", ontop_version="5.5.0",
                          readonly_identity_ref=account("ontop"),
                          scope_proof_ref="abcval-sql-proof." + digest(proof))
        self.deployments[ref] = (process, Deployment(binding, url, config.obda_digest,
                                                     config.ontology_digest, config.dependencies.connection_digest))

    def resolve(self, config, connection):
        row = self.deployments.get(config.ref)
        if row is None:
            return None
        process, deployment = row
        if (process.poll() is not None or (connection.host, connection.port, connection.credential_ref)
                != (HOST, PORT, "ABCVAL_ONTOP")):
            return None
        return deployment

    def query_sql(self, request, scope, limits):
        config = self.configs[request.config]
        sparql = compile_query(config, request.query, scope, limits).sparql.strip()
        entries = self.logs.get(config.ref, {})
        end = monotonic() + 3
        while sparql not in entries and monotonic() < end:
            sleep(0.1)
        return sanitized_sql(entries[sparql]) if sparql in entries else None

    def close(self):
        for managed in reversed(self.processes):
            self._stop(managed)

    def retire(self, ref):
        process, _ = self.deployments.pop(ref)
        managed = next(item for item in self.processes if item[0] is process)
        self._stop(managed)

    @staticmethod
    def _stop(managed):
        process, worker, entry = managed
        if process.poll() is None:
            process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
        worker.join(timeout=3)
        process.stdout.close()
        entry["stopped"] = process.poll() is not None


class FailureProbe(OntopAdapter):
    """Call the real endpoint, then inject one trusted scope change for S3."""

    after_query = None

    def execute(self, config, connection, binding, query, *, timeout):
        result = super().execute(config, connection, binding, query, timeout=timeout)
        if self.after_query is not None:
            self.after_query()
        return result

"""Private AP-04 Ontop child. Retain only approved artifacts and bounded reformulation evidence."""

from hashlib import sha256
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import subprocess
from threading import Thread
from time import monotonic, sleep
from uuid import uuid4

import httpx

from cognitive_platform.domains.c_resources.c2_model import Binding, C2Error, digest
from cognitive_platform.domains.c_resources.c2_ontop import Deployment, OntopAdapter
from scripts.poc.abc_val.real_ontop import PACKAGES, listener
from scripts.poc.be10.isolated_run import ONTOP, java_command, safe_java_env

from .local_02_accounts import DOMAINS, HOST, PORT, STORE, account
from .local_02_activation import fingerprint, now, persist, read_record, sealed_bytes
from .validation.checks import require


SESSION = STORE / "05e-session.dpapi"
PROOF = STORE / "05e-scope.dpapi"
STOP = STORE / "05e-stop"
OPTIONS = ["-m", "mapping.obda", "-t", "ontology.ttl", "-p", "ontop.properties"]
SETTINGS = (f"jdbc.url=jdbc:mysql://{HOST}:{PORT}/{DOMAINS['facts_ro'][0]}?allowLoadLocalInfile=false\n"
            f"jdbc.driver=com.mysql.cj.jdbc.Driver\njdbc.user={account('facts_ro')}\n"
            "ontop.applicationName=t04-ap04\nontop.queryLogging=true\n"
            "ontop.queryLogging.includeSparqlQuery=true\nontop.queryLogging.includeReformulatedQuery=true\n")


def check_components():
    require(all(sha256((ONTOP / name).read_bytes()).hexdigest() == expected for name, expected in PACKAGES.items()),
            "Unexpected Ontop/JDBC package")
    java = shutil.which("java.exe")
    require(java is not None, "Missing Java")
    cmd = java_command(java)
    for call, version in (([java, "-version"], b"17.0.20.1"), (cmd + ["--version"], b"ontop version 5.5.0")):
        result = subprocess.run(call, capture_output=True, env=safe_java_env(), timeout=15, check=True)
        require(version in result.stdout + result.stderr, "Unexpected component version")
    return cmd


def reader(config):
    from .local_02_mapping import RESULT_TARGET, STOCK_TARGET, TARGET

    if config.ref.key.mapping_id in ("t04-p2-fulfilment", "t04-p2-stock-and-purchasing",
                                     "t04-p2-production-and-capacity"):
        require(config.dependencies.source_id == "t04-p2-facts", "Different P2 runtime source")
        return "p2_facts_ro"

    expected = {TARGET: ("t04-facts-mysql", "facts_ro"),
                STOCK_TARGET: ("t04-facts-stock-source", "facts_stock_ro"),
                RESULT_TARGET: ("t04-facts-result-source", "facts_result_ro")}
    source, domain = expected[config.ref.key.mapping_id]
    require(config.dependencies.source_id == source, "Different runtime source")
    return domain


def settings(config):
    return SETTINGS.replace("jdbc.user=" + account("facts_ro"), "jdbc.user=" + account(reader(config)))


def bundle(config, *, create=False):
    folder = STORE / ("05e-" + config.ref.digest)
    require(folder.resolve() == folder and not folder.is_junction(), "Unexpected bundle location")
    if create:
        folder.mkdir(exist_ok=True)
    for name, content, checksum in (("mapping.obda", config.obda.encode(), config.obda_digest),
                                    ("ontology.ttl", config.ontology, config.ontology_digest),
                                    ("ontop.properties", settings(config).encode(), fingerprint(settings(config)))):
        path = folder / name
        if create and not path.exists():
            with path.open("xb") as stream:
                stream.write(content)
        require(sha256(sealed_bytes(path)).hexdigest() == checksum == sha256(content).hexdigest(), "Bundle drift")
    return folder


def receipts(session, submitted):
    return list(STORE.glob("05e-sql-" + fingerprint(session + submitted) + "-*.dpapi"))


def _capture(process, session, ready):
    # Never retain raw startup messages, private context paths, credentials or HTTP logs.
    for line in process.stdout:
        if "Started OntopEndpointApplication" in line:
            ready.append(True)
        if "query:all" not in line or '"payload"' not in line:
            continue
        try:
            payload = json.loads(line[line.index("{"):])["payload"]
            query = payload["sparqlQuery"].strip()
            sql = payload["reformulatedQuery"].strip()
            if (not query.startswith("SELECT ") or len(sql) > 16384
                    or re.search(r"(?i)jdbc:|password|credential|token", sql)):
                continue
            entry = dict(session=session, submitted=fingerprint(query), sql=sql)
            key = fingerprint(session + entry["submitted"])
            persist(STORE / f"05e-sql-{key}-{uuid4().hex}.dpapi", entry)
        except (ValueError, KeyError, TypeError):
            continue


def artifact(path, config):
    from .local_02_mapping import TARGET

    if config.ref.key.mapping_id != TARGET:
        return path.with_name("05i-" + config.ref.digest + "-" + path.name.removeprefix("05e-"))
    if config.ref.revision == 1:
        return path
    return path.with_name(f"05f-r{config.ref.revision}-" + path.name.removeprefix("05e-"))


def enabled(config):
    """Use the same global and per-deployment controls in supervisor and caller."""
    revoked = STORE / "05e-activation.revoked"
    return not any(p.exists() for p in (revoked, artifact(revoked, config), artifact(STOP, config)))


def serve(config, active, *, connections=None):
    session_path = artifact(SESSION, config)
    require(not session_path.exists() and enabled(config), "Inspect existing Ontop session")
    command = check_components()
    folder = bundle(config, create=True)
    env = safe_java_env((connections or active.read).config["passwords"][reader(config)]["password"])
    checked = subprocess.run(command + ["validate"] + OPTIONS, cwd=folder, env=env, capture_output=True, timeout=60)
    output = checked.stdout + checked.stderr
    if checked.returncode or b"Validation completed" not in output:
        print("validation error classes", sorted(set(re.findall(rb"\b[A-Z][a-zA-Z]+(?:Exception|Error)\b", output))))
        raise C2Error("ONTOP_VALIDATION_FAILED")
    with socket.socket() as guard:
        guard.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        guard.bind((HOST, 0))
        port = guard.getsockname()[1]
    session = uuid4().hex
    prefix = "/" + secrets.token_hex(32)
    env["SERVER_SERVLET_CONTEXT_PATH"] = prefix
    process = subprocess.Popen(command + ["endpoint", "--port", str(port), "--disable-portal-page"] + OPTIONS,
                               cwd=folder, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               text=True, encoding="utf-8", errors="replace", creationflags=subprocess.CREATE_NO_WINDOW)
    ready = []
    worker = Thread(target=_capture, args=(process, session, ready), daemon=True)
    worker.start()
    try:
        end = monotonic() + 60
        while not ready or not listener(process.pid, port):
            require(process.poll() is None and monotonic() < end, "Endpoint not ready")
            sleep(.25)
        url = f"http://{HOST}:{port}/sparql"
        with httpx.Client(trust_env=False, timeout=8) as client:
            require(client.get(url).status_code == 404, "Unprotected endpoint")
            require(client.get(url.replace("/sparql", prefix + "/sparql")).status_code != 404, "Private path absent")
        bundle(config)
        persist(session_path, dict(session=session, pid=process.pid, port=port, prefix=prefix, supervisor=os.getpid(),
                              config=config.ref.model_dump(), started=now().isoformat(), properties=fingerprint(settings(config))))
        print("Validated, serving", process.pid, flush=True)
        while process.poll() is None and enabled(config) and now() < active.authority.expiry:
            if active.authority.revoked():
                break
            sleep(2)
    finally:
        if process.poll() is None:
            process.terminate()
        process.wait(timeout=15)
        worker.join(timeout=4)
        process.stdout.close()


class PrivateTransport(httpx.AsyncHTTPTransport):
    """Send only the adapter's loopback POST to the protected application context."""

    def __init__(self, config):
        super().__init__(trust_env=False)
        self._config = config

    async def handle_async_request(self, request):
        session = session_for(self._config)
        require(str(request.url) == f"http://{HOST}:{session['port']}/sparql" and request.method == "POST"
                and listener(session["pid"], session["port"]), "Deployment not bound")
        request.url = request.url.copy_with(path=session["prefix"] + "/sparql")
        return await super().handle_async_request(request)


def session_for(config):
    row = read_record(artifact(SESSION, config))
    require(row["config"] == config.ref.model_dump() and row["properties"] == fingerprint(settings(config))
            and enabled(config) and listener(row["pid"], row["port"]), "Wrong deployment")
    bundle(config)
    return row


def endpoint(row):
    return f"http://{HOST}:{row['port']}/sparql"


def reformulation(row, submitted, before):
    end = monotonic() + 6
    while not (paths := set(receipts(row["session"], submitted)) - before) and monotonic() < end:
        sleep(.1)
    require(len(paths) == 1, "No unique new SQL receipt")
    record = read_record(paths.pop())
    require(record["session"] == row["session"] and record["submitted"] == submitted, "Unbound SQL")
    return record["sql"]


class LocalDeployment:
    def __init__(self, config):
        self.config = config
        self.row = session_for(config)
        self.proof = read_record(artifact(PROOF, config))
        require(self.proof["session"] == self.row["session"] and self.proof["config"] == config.ref.model_dump()
                and len(self.proof["probes"]) == (4 if reader(config) == "facts_ro" else 1), "Unbound candidate proof")

    def resolve(self, configuration, connection):
        config, row = self.config, self.row
        if (configuration != config or session_for(config) != row or read_record(artifact(PROOF, config)) != self.proof
                or (connection.host, connection.port, connection.credential_ref) != (HOST, PORT, "T04R1." + reader(config).upper())
                or (connection.source_id, connection.revision) != (config.dependencies.source_id,
                                                                  config.dependencies.source_revision)):
            return None
        binding = Binding(config=config.ref, validation_ref="local.validate." + config.ref.digest,
                          instance_ref="local.ontop." + row["session"], ontop_version="5.5.0",
                          readonly_identity_ref=account(reader(config)), scope_proof_ref="local.sql." + digest(self.proof))
        return Deployment(binding, endpoint(row), config.obda_digest, config.ontology_digest,
                          config.dependencies.connection_digest)


def adapter(deployment, limits, config=None):
    return OntopAdapter(deployment, limits, transport=PrivateTransport(config or deployment.config))

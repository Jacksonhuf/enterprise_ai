"""Opt-in Windows test host for p42_mapping_mysql. No process or credentials on import."""

from contextlib import contextmanager
import json
from pathlib import Path
from secrets import token_hex
import socket
import subprocess
from tempfile import TemporaryDirectory
import threading
import time

import httpx

from cognitive_platform.domains.c_resources.c2_model import Binding, Query, QueryRequest, Scope, digest
from cognitive_platform.domains.c_resources.c2_ontop import Deployment
from cognitive_platform.domains.c_resources.c2_query import compile_query, normalize
from scripts.initialization.supply_chain import local_02_ontop as host, local_02_runtime as rt


@contextmanager
def private_ontop(auth, environment_for):
    """The enrolled host supplies a fresh restricted Java environment for the selected read role."""
    if not __debug__:
        raise RuntimeError("Assertions required")
    with TemporaryDirectory(dir=host.STORE) as folder:
        engine = _Engine(host.check_components(), Path(folder), auth, environment_for)
        try:
            yield engine
        finally:
            engine.close()


class _LocalTransport(httpx.AsyncHTTPTransport):
    def __init__(self, engine):
        super().__init__(trust_env=False)
        self.engine = engine

    async def handle_async_request(self, request):
        assert self.engine.alive() and str(request.url) == self.engine.endpoint and request.method == "POST"
        request.url = request.url.copy_with(path=self.engine.prefix + "/sparql")
        return await super().handle_async_request(request)


class _Engine:
    def __init__(self, cmd, folder, auth, environment_for):
        self.cmd, self.folder, self.auth, self.environment_for = cmd, folder, auth, environment_for
        self.proc = self.worker = self.deployment = None
        self.transport = _LocalTransport(self)

    def receipt(self, ref, event):
        path = host.STORE / (ref + ".dpapi")
        record = event.model_dump(mode="json")
        if not path.exists():
            host.persist(path, record)
        assert host.read_record(path) == record

    def alive(self):
        return self.proc is not None and self.proc.poll() is None and host.listener(self.proc.pid, self.port)

    def resolve(self, cfg, connection):
        if (not self.alive() or cfg != self.cfg or connection.credential_ref != "T04R1." + self.role.upper()
                or connection.host != "127.0.0.1" or connection.port != 3306):
            return None
        self.connection = connection
        return self.deployment

    def close(self):
        if self.proc is None:
            return
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=12)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=10)
        if self.worker is not None:
            self.worker.join(timeout=2)
        self.proc.stdout.close()

    def load(self, evidence, cfg):
        assert self.auth.authenticate(evidence) and self.proc is None
        assert self.role in ("facts_ro", "facts_stock_ro", "facts_result_ro") and self.targets
        self.cfg, self.prefix = cfg, "/" + token_hex(24)
        dbuser = host.account(self.role)
        settings = host.SETTINGS.replace("jdbc.user=" + host.account("facts_ro"), "jdbc.user=" + dbuser)
        for filename, body in (("mapping.obda", cfg.obda.encode()), ("ontology.ttl", cfg.ontology),
                               ("ontop.properties", settings.encode())):
            (self.folder / filename).write_bytes(body)
        env = self.environment_for(self.role)
        env["SERVER_SERVLET_CONTEXT_PATH"] = self.prefix
        valid = subprocess.run(self.cmd + ["validate"] + host.OPTIONS, cwd=self.folder, env=env, capture_output=True,
                               timeout=75, creationflags=subprocess.CREATE_NO_WINDOW)
        assert not valid.returncode and b"Validation completed" in valid.stdout + valid.stderr
        with socket.socket() as guard:
            guard.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            guard.bind(("127.0.0.1", 0))
            self.port = guard.getsockname()[1]
        self.endpoint = f"http://127.0.0.1:{self.port}/sparql"
        self.proc = subprocess.Popen(
            self.cmd + ["endpoint", "--port", str(self.port), "--disable-portal-page"] + host.OPTIONS,
            cwd=self.folder, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            encoding="utf-8", errors="replace", creationflags=subprocess.CREATE_NO_WINDOW)
        ready, plans = threading.Event(), {}

        def capture():
            for line in self.proc.stdout:
                if "Started OntopEndpointApplication" in line:
                    ready.set()
                if "query:all" in line and '"payload"' in line:
                    try:
                        payload = json.loads(line[line.index("{"):])["payload"]
                        plans[payload["sparqlQuery"].strip()] = payload["reformulatedQuery"].strip()
                    except (KeyError, ValueError, TypeError):
                        continue

        self.worker = threading.Thread(target=capture, daemon=True)
        self.worker.start()
        assert ready.wait(60) and self.alive()
        proof = self._preflight(evidence, cfg, plans)
        binding = Binding(config=cfg.ref, validation_ref="p42.validate." + cfg.ref.digest,
                          instance_ref="p42.ontop." + token_hex(12), ontop_version="5.5.0",
                          readonly_identity_ref=dbuser, scope_proof_ref="p42.scope." + digest(proof))
        host.persist(host.STORE / (binding.scope_proof_ref + ".dpapi"), proof)
        self.deployment = Deployment(binding, self.endpoint, cfg.obda_digest, cfg.ontology_digest,
                                     cfg.dependencies.connection_digest)

    def _preflight(self, evidence, cfg, plans):
        proof = {}
        with httpx.Client(trust_env=False, timeout=12) as client:
            assert client.get(self.endpoint).status_code == 404
            for subject, field, iri, value, table in self.targets:
                request = QueryRequest(config=cfg.ref, call_id="preflight", query=Query(object_item=subject,
                                                                                       field_item=field))
                scope = Scope(request, self.auth.authenticate(evidence), "preflight", self.auth.expiry, (iri,))
                compiled = compile_query(cfg, request.query, scope, rt.LIMITS)
                response = client.post(self.endpoint.replace("/sparql", self.prefix + "/sparql"),
                                       content=compiled.sparql.encode(), headers={"Content-Type": "application/sparql-query",
                                                                                  "Accept": "application/sparql-results+json"})
                assert response.status_code == 200
                rows = normalize(response.json(), compiled, edge=False)
                assert len(rows) == 1 and rows[0]["subject"].value == iri
                for _ in range(100):
                    if compiled.sparql in plans:
                        break
                    time.sleep(.04)
                sql = plans[compiled.sparql]
                assert table in sql and "'" + value + "'" in sql and "WHERE" in sql and "LIMIT" in sql
                proof[field] = digest([cfg.ref.digest, compiled.sparql, sql])
        return proof

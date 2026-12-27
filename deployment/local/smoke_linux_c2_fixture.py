"""Run the synthetic BE-10 cases on disposable Linux MySQL and loopback Ontop."""

import argparse
from contextlib import ExitStack
from dataclasses import replace
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from time import sleep, time

import httpx

from cognitive_platform.domains.c_resources.c2_model import digest
from cognitive_platform.domains.c_resources.c2_obda import compile_config
from scripts.poc.be10 import run as poc

READER = "ecp_be10_ontop_ro"  # Same identity reference as poc.probe's binding.

def stop(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(12)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(5)


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def check(condition, name):
    if not condition:
        raise RuntimeError(name)


def wait(process, probe, stage):
    for _ in range(100):
        check(process.poll() is None, stage + " exited")
        if probe():
            return
        sleep(.25)
    raise RuntimeError(stage + " did not become ready")


def check_mcp_query(endpoint, db_port, expected):
    """Use actual provider and HTTP adapter; identity and metadata are fixtures."""
    from types import SimpleNamespace

    from fastapi import FastAPI
    import uvicorn

    from backend.tests.fixtures.int02_provider import OfflineScene
    from cognitive_platform.c2_http import mount_c2_http

    root = Path(__file__).resolve().parents[2] / "business-mcp"
    sys.path[:0] = [str(root), str(root / "tools")]
    from business_mcp.mcp_broker import Broker, serve
    from smoke_shared_demo import envelopes

    scene = OfflineScene(live_ontop=endpoint, mysql_port=db_port)
    providers = scene.build()
    token, delegation, client = (secrets.token_urlsafe(32) for _ in range(3))

    def evidence(request):
        if (request.headers.get("Authorization") == "Bearer " + token
                and request.headers.get("X-Delegation-Token") == delegation
                and request.headers.get("X-Invocation-Purpose") == "application_turn"):
            return scene.security.first
        return None

    app = FastAPI()
    mount_c2_http(app, providers, SimpleNamespace(a4_evidence=evidence))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        port = sock.getsockname()[1]
        url = f"http://127.0.0.1:{port}"
        server = uvicorn.Server(uvicorn.Config(app, log_level="critical", access_log=False))
        worker = Thread(target=server.run, kwargs={"sockets": [sock]})
        worker.start()
        try:
            for _ in range(40):
                if server.started:
                    break
                sleep(.05)
            check(server.started, "Fixture C2 HTTP startup failed")
            broker = Broker(dict(de_url=url, abc_url=url, service_token=token, client_token=client,
                                 expires_at=int(time()) + 60, delegations={"application_turn": delegation},
                                 tools=["query_relational_facts"]))
            with serve(broker, 0) as http:
                thread = Thread(target=http.serve_forever, kwargs={"poll_interval": .025})
                thread.start()
                try:
                    env = {**os.environ, "COGNARA_MCP_CLIENT_TOKEN": client, "COGNARA_MCP_CLIENT_TOKEN_FILE": "",
                           "COGNARA_MCP_BROKER_URL": f"http://127.0.0.1:{http.server_port}"}
                    with subprocess.Popen([sys.executable, "-m", "business_mcp.mcp_server"], cwd=root, env=env,
                                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as proc:
                        try:
                            call = envelopes(proc)
                            query = {"object_item": "order", "field_item": "flag", "operation": "LIST",
                                     "subject": poc.S1}
                            ref = scene.status.ref.model_dump(mode="json")
                            result = call("query_relational_facts", {"config": ref, "query": query})
                            meta = result["meta"]
                            check(result["rows"] == [{"subject": poc.S1, "value": expected}]
                                  and meta["has_more"] is False and meta["config"] == ref
                                  and meta["mapping_revision"] == scene.status.dependencies.mapping_revision
                                  and re.fullmatch(r"mcp_[0-9a-f]{32}", meta["call_id"])
                                  and re.fullmatch(r"[0-9a-f]{64}", meta["generated"]["submitted_sparql_digest"]),
                                  "MCP fact or same-query receipt mismatch")
                            call("query_relational_facts", {"config": ref, "query": {**query, "subject": poc.S3}},
                                 error_code="SCOPE_DENIED")
                            event = scene.audit.record.call_args.args[1]
                            check(event.kind == "QUERY_REJECTED" and event.call_id != meta["call_id"],
                                  "Missing rejection audit")
                        finally:
                            proc.stdin.close()
                finally:
                    http.shutdown()
                    thread.join(5)
        finally:
            server.should_exit = True
            worker.join(6)
    print("PASS: MCP stdio → broker → real C2 provider → Ontop → MySQL, SQL match, C2 receipt and audited scope denial. Synthetic only.")


def smoke(ontop_home, mcp=False):
    check((ontop_home / "lib/ontop-cli-5.5.0.jar").is_file(), "Expected Ontop 5.5.0")
    with TemporaryDirectory(prefix="c2-fixture-") as tmp, ExitStack() as stack:
        root = Path(tmp)
        root.chmod(0o711)
        data = root / "db"
        data.mkdir(mode=0o700)
        shutil.chown(data, "mysql", "mysql")
        sock = data / "fixture.sock"
        db_port = free_port()
        common = ["mysqld", "--no-defaults", f"--datadir={data}", "--user=mysql"]
        init = subprocess.run(common + ["--initialize-insecure"], capture_output=True, timeout=60)
        check(init.returncode == 0, "Disposable MySQL initialization failed")
        db = subprocess.Popen(common + [f"--port={db_port}", "--bind-address=127.0.0.1", "--mysqlx=OFF",
                              f"--socket={sock}", f"--pid-file={data}/fixture.pid", f"--log-error={data}/error.log",
                              "--innodb-buffer-pool-size=64M", "--performance-schema=OFF", "--skip-log-bin"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        stack.callback(stop, db)

        def sql(command, *, reader=False, password=""):
            args = ["mysql", "--no-defaults", "-NB", "--connect-timeout=2"]
            if reader:
                args += ["--protocol=TCP", "-h127.0.0.1", f"-P{db_port}", f"-u{READER}"]
            else:
                args += ["--protocol=SOCKET", f"--socket={sock}", "-uroot"]
            env = {"PATH": os.environ["PATH"], "MYSQL_PWD": password}
            return subprocess.run(args, input=command, env=env, capture_output=True, text=True, timeout=6)

        wait(db, lambda: sql("SELECT 1;").returncode == 0, "Disposable MySQL")
        password = secrets.token_hex(32)
        fixture = Path(poc.__file__).with_name("fixture.sql").read_text(encoding="utf-8")
        seeded = sql("CREATE DATABASE ecp_be10_facts;\n" + fixture +
                     f"\nCREATE USER '{READER}'@'127.0.0.1' IDENTIFIED BY '{password}';"
                     f"GRANT SELECT ON ecp_be10_facts.orders TO '{READER}'@'127.0.0.1';")
        check(seeded.returncode == 0, "Synthetic seed failed")
        rows = sql("SELECT id,parent_id,flag,status FROM ecp_be10_facts.orders ORDER BY id;",
                   reader=True, password=password)
        check(rows.returncode == 0 and rows.stdout.splitlines() == ["1\t2\t1\tOPEN", "2\t3\t0\tOPEN",
                                                                  "3\t1\t1\tCLOSED", "4\tNULL\t9\tOPEN"],
              "Independent SQL readback did not match")
        denied = sql("UPDATE ecp_be10_facts.orders SET flag=flag WHERE 1=0;", reader=True, password=password)
        check(denied.returncode != 0 and "1142" in denied.stderr, "Write denial not confirmed")

        observation = poc.specimen()
        connection = replace(observation.connection, port=db_port)
        dependencies = observation.dependencies.model_copy(update={
            "connection_digest": digest((connection.host, db_port, connection.credential_ref))})
        config = compile_config(replace(observation, connection=connection, dependencies=dependencies), 1)
        bundle = root / "bundle"
        poc.prepare(bundle, config)
        props = bundle / "ontop.properties"
        fd = os.open(props, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            file.write(f"jdbc.url=jdbc:mysql://127.0.0.1:{db_port}/ecp_be10_facts\n"
                       f"jdbc.driver=com.mysql.cj.jdbc.Driver\njdbc.user={READER}\n"
                       f"jdbc.password={password}\n")
        ontop_port = free_port()
        cmd = ["java", "-Xmx320m", "-Djava.net.preferIPv4Stack=true", "-Dserver.address=127.0.0.1", "-cp", f"{ontop_home}/lib/*:{ontop_home}/jdbc/*",
               "it.unibz.inf.ontop.cli.Ontop", "endpoint", "--port", str(ontop_port),
               "-m", str(bundle / "mapping.obda"), "-t", str(bundle / "ontology.ttl"), "-p", str(props),
               "--disable-portal-page"]
        process = subprocess.Popen(cmd, cwd=bundle, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        stack.callback(stop, process)
        endpoint = f"http://127.0.0.1:{ontop_port}/sparql"
        with httpx.Client(trust_env=False, timeout=2) as client:
            def reachable():
                try:
                    return client.post(endpoint, content="ASK { ?s a ?o }",
                                       headers={"Content-Type": "application/sparql-query",
                                                "Accept": "application/sparql-results+json"}).json().get("boolean") is True
                except (httpx.HTTPError, ValueError):
                    return False
            wait(process, reachable, "Disposable Ontop")
        for name, candidate_port in (("MySQL", db_port), ("Ontop", ontop_port)):
            listener = subprocess.check_output(["ss", "-ltnH", f"sport = :{candidate_port}"], text=True)
            check(listener and all(row.split()[3] == f"127.0.0.1:{candidate_port}" for row in listener.splitlines()),
                  name + " endpoint is not isolated")
        old = poc.ENDPOINT
        try:
            poc.ENDPOINT = endpoint
            poc.probe(bundle, config, connection, config.ref.digest, "5.5.0", "isolated-linux-fixture")
        finally:
            poc.ENDPOINT = old
        print("PASS: independent SQL readback, read-only writer denial and five real Ontop query cases. Synthetic only.")
        if mcp:
            expected = sql("SELECT CASE WHEN status='OPEN' THEN 'true' ELSE 'false' END "
                           "FROM ecp_be10_facts.orders WHERE id=1;", reader=True, password=password)
            check(expected.returncode == 0 and expected.stdout.strip() in ("true", "false"), "SQL comparison unavailable")
            check_mcp_query(endpoint, db_port, expected.stdout.strip())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--ontop-home", type=Path, default=Path("/opt/ontop"))
    cli.add_argument("--run-disposable-fixture", action="store_true", required=True)
    cli.add_argument("--mcp", action="store_true", help="Also exercise a real MCP query and C2 audit receipt")
    opts = cli.parse_args()
    smoke(opts.ontop_home.resolve(), mcp=opts.mcp)

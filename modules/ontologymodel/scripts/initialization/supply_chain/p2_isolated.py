"""Disposable Docker smoke. Only the explicit platform callback needs a loopback MySQL port."""
from contextlib import contextmanager
import json
import os
import re
import subprocess
import time
from uuid import uuid4


def docker(*args, data="", timeout=180):
    result = subprocess.run(["docker", *args], input=data, capture_output=True,
                            encoding="utf-8", errors="replace", timeout=timeout)
    if result.returncode:
        # Never print container logs, credentials or business rows.
        codes = re.findall(r"ERROR \d+|Neo\.[.\w]+", result.stderr)
        raise RuntimeError(f"Docker {args[0]} failed: {codes[:2]}")
    return result.stdout.strip()


@contextmanager
def instance(image, start, *, local_mysql=False):
    endpoint = os.environ.get("DOCKER_HOST") or docker(
        "context","inspect","--format",'{{(index .Endpoints "docker").Host}}')
    if not endpoint.startswith(("unix:///", "npipe:////./pipe/")):
        raise ValueError("Use a local Docker socket or Windows named pipe")
    name = "p2-486-" + uuid4().hex
    network = ("--publish","127.0.0.1::3306",) if local_mysql else ("--network=none",)
    cid = docker("run", "--pull=never", "--rm", *network, "--hostname", "localhost", "--name", name,
                 "--detach", "--interactive", "--entrypoint", "sh", image, "-ec", start)
    if not re.fullmatch("[0-9a-f]{64}", cid):
        raise RuntimeError("Unknown container ID")
    try:
        print("isolated", name, docker("inspect","--format","{{.Image}}",cid), flush=True)
        yield cid
    finally:
        if docker("ps","-aq","--no-trunc","--filter","id="+cid) == cid:
            docker("stop","--time","15",cid)
        if docker("ps","-aq","--no-trunc","--filter","id="+cid):
            raise RuntimeError("Check temporary container " + name)
        print("removed", name, flush=True)


def ready(cid, shell):
    for _ in range(60):
        if docker("ps","-q","--no-trunc","--filter","id="+cid) != cid:
            raise RuntimeError("Test container exited during startup")
        try:
            docker("exec",cid,"sh","-ec",shell,timeout=20)
            return
        except RuntimeError:
            time.sleep(2)
    raise RuntimeError("Container failed readiness")


def mysql(root, manifest, *, platform_check=None):
    start = """umask 077
cat /proc/sys/kernel/random/uuid > /dev/shm/pw
export MYSQL_ROOT_PASSWORD_FILE=/dev/shm/pw
printf '[client]\\nuser=root\\npassword=%s\\n' "$(cat /dev/shm/pw)" > /dev/shm/client
exec docker-entrypoint.sh mysqld"""
    package = root/"package_v2"
    plan = json.loads((package/"metadata/empty-schema-plan.json").read_bytes())
    schemas = manifest["schemas"]
    with instance("mysql:8.4.13",start,local_mysql=platform_check is not None) as cid:
        command = "mysql --defaults-extra-file=/dev/shm/client --default-character-set=utf8mb4 -N -B"
        ready(cid, 'test "$(cat /proc/1/comm)" = mysqld && '+command+' -e "SELECT 1"')
        def query(sql):
            return docker("exec","-i",cid,"sh","-ec",command,data=sql+"\n")

        def install():
            if set(query("SHOW DATABASES;").splitlines()) & set(schemas.values()):
                raise FileExistsError("Target already contains a P2 schema")
            query("".join(f"CREATE DATABASE `{s}` CHARACTER SET utf8mb4;\n" for s in schemas.values()))
            query("USE `"+schemas["metadata"]+"`;\n"+"\n".join(
                (root/change["file"]).read_text(encoding="utf-8") for change in plan["changes"]))
            for domain in ("source","facts"):
                for stage in ("schema","seed"):
                    query((package/"business_data"/f"{domain}-{stage}.sql").read_text(encoding="utf-8"))

        install()
        try:
            install()
        except FileExistsError:
            print("second install refused",flush=True)
        else:
            raise RuntimeError("Expected non-empty target refusal")
        for role, names in (("source",manifest["source_rows"]),("facts",manifest["facts"])):
            db = schemas[role]
            if set(query(f"SHOW TABLES FROM `{db}`;").splitlines()) != set(names):
                raise ValueError("Table set differs: "+role)
            counts = query("".join(f"SELECT COUNT(*) FROM `{db}`.`{t}`;\n" for t in names))
            expected = [manifest["source_rows"][t] for t in names]
            if list(map(int,counts.splitlines())) != expected:
                raise ValueError("Row counts differ: "+role)
            print(role, len(names),sum(expected),flush=True)
        tables = set(query("SHOW TABLES FROM `"+schemas["metadata"]+"`;").splitlines())
        if tables != {t for m in plan["changes"] for t in m["creates"]}:
            raise ValueError("Metadata table set differs")
        print("metadata",len(tables),flush=True)
        if platform_check is not None:
            address = docker("port",cid,"3306/tcp")
            if not re.fullmatch(r"127\.0\.0\.1:\d+",address):
                raise RuntimeError("Expected a single local listener")
            platform_check(int(address.split(":")[1]),query)


def literal(value):
    if isinstance(value,dict):
        if not all(re.fullmatch("[a-zA-Z_][a-zA-Z_0-9]*",k) for k in value):
            raise ValueError("Invalid graph key")
        return "{"+",".join("`"+k+"`:"+literal(v) for k,v in value.items())+"}"
    if isinstance(value,list):
        return "["+",".join(map(literal,value))+"]"
    return json.dumps(value,ensure_ascii=False)


def graph(root, manifest):
    start = """(umask 077; cat /proc/sys/kernel/random/uuid > /dev/shm/pw)
export NEO4J_AUTH="neo4j/$(cat /dev/shm/pw)"
export NEO4J_server_memory_heap_initial__size=256m NEO4J_server_memory_heap_max__size=512m
export NEO4J_server_memory_pagecache_size=128m
export NEO4J_dbms_usage__report_enabled=false
exec tini -g -- /startup/docker-entrypoint.sh neo4j"""
    commands = json.loads((root/"package_v2/graph_data/neo4j-parameters.json").read_bytes())
    with instance("neo4j:5",start) as cid:
        cli = ('export NEO4J_USERNAME=neo4j NEO4J_PASSWORD="$(cat /dev/shm/pw)"; '
               'exec cypher-shell -a bolt://127.0.0.1:7687 -d neo4j --history in-memory --format plain ')
        ready(cid,cli+"'RETURN 1;'")
        def run(lines, mode):
            return docker("exec","-i",cid,"sh","-ec",cli+"--access-mode "+mode,
                          data="\n".join(lines)+"\n").splitlines()
        run([c["query"]+";" for c in commands["schema"]],"write")
        statements = [re.sub(r"\$(\w+)", lambda m:literal(c["parameters"][m[1]]), c["query"])+";"
                      for c in commands["transaction"]]
        applied = run([":begin", *statements, ":commit"],"write")
        if [int(x) for x in applied if x.isdigit()] != [c["expected"] for c in commands["transaction"]]:
            raise ValueError("Graph import counts differ")
        digest = literal(manifest["projection_sha256"])
        check = [f"MATCH {pattern} WHERE {v}.projection_sha256={digest} RETURN count({v}) AS total;"
                 for pattern,v in (("(n:T04SupplyChain)","n"),("(:T04SupplyChain)-[r]->(:T04SupplyChain)","r"))]
        counts = [int(x) for x in run(check,"read") if x.isdigit()]
        if counts != [199,311]:
            raise ValueError("Graph projection counts differ")
        print("graph",*counts,flush=True)

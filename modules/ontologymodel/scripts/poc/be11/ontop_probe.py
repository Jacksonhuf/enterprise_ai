"""Probe the existing C2 query compiler and local Ontop against DEMO facts."""

import csv
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from cognitive_platform.domains.c_resources.c2_model import Limits, Query, QueryTerm
from cognitive_platform.domains.c_resources.c2_query import compile_query
from scripts.poc.abc_val.scenario import ROOT, SC
from scripts.poc.be10.isolated_run import ONTOP, java_command, safe_java_env


MAPPING = """[PrefixDeclaration]
sc:     urn:enterprise-cognitive-platform:supply-chain#

[MappingDeclaration] @collection [[
mappingId       order
target          <urn:be11:order/{order_id}> a sc:CustomerOrder ; sc:customer_ref <urn:be11:customer/{customer_id}> .
source          SELECT order_id, customer_id FROM customer_orders

mappingId       customer
target          <urn:be11:customer/{customer_id}> a sc:Customer .
source          SELECT customer_id FROM customers
]]
"""


def probe(schema, user, password):
    java = shutil.which("java")
    if java is None or not (ONTOP / "lib/ontop-cli-5.5.0.jar").is_file():
        return {"status": "BLOCKED", "reason": "LOCAL_ONTOP_NOT_INSTALLED"}
    work_root = ROOT / ".tmp"
    work_root.mkdir(exist_ok=True)
    command = java_command(java)
    env = safe_java_env(password)
    env.update(ONTOP_DB_USER=user, ONTOP_DB_URL=f"jdbc:mysql://127.0.0.1:3306/{schema}",
               ONTOP_DB_DRIVER="com.mysql.cj.jdbc.Driver")
    with TemporaryDirectory(prefix="be11-ontop-", dir=work_root) as directory:
        work = Path(directory)
        config = SimpleNamespace(terms=(
            QueryTerm(item="order", iri=SC + "CustomerOrder", subject="order", predicate_kind="CLASS"),
            QueryTerm(item="customer", iri=SC + "Customer", subject="customer", predicate_kind="CLASS"),
            QueryTerm(item="order-customer", iri=SC + "customer_ref", subject="order",
                      predicate_kind="OBJECT_PROPERTY", target="customer"),
        ))
        query = Query(object_item="order", field_item="order-customer")
        allowed = SimpleNamespace(subjects=("urn:be11:order/SO1002", "urn:be11:order/SO1003"),
                                  objects=("urn:be11:customer/CUST_KEY_01",))
        compiled = compile_query(config, query, allowed, Limits(5, 32, 16_384, 64, 32))
        (work / "mapping.obda").write_text(MAPPING, encoding="utf-8")
        (work / "bound.rq").write_text(compiled.sparql, encoding="utf-8")

        def run(*args):
            return subprocess.run([*command, *args], cwd=work, env=env, capture_output=True, timeout=35, check=False)

        version = run("--version")
        if version.returncode != 0 or b"5.5.0" not in version.stdout + version.stderr:
            return {"status": "FAILED", "reason": "ONTOP_VERSION", "exit_code": version.returncode}
        component = run("query", "-m", "mapping.obda", "-q", "bound.rq", "-o", "result.csv")
        if component.returncode != 0 or not (work / "result.csv").is_file():
            return {"status": "FAILED", "reason": "ONTOP_QUERY", "exit_code": component.returncode}
        with (work / "result.csv").open(encoding="utf-8", newline="") as result:
            rows = list(csv.DictReader(result))
        expected = [{"subject": "urn:be11:order/SO1002", "value": "urn:be11:customer/CUST_KEY_01"}]
        if rows != expected:
            return {"status": "FAILED", "reason": "ONTOP_ROW_MISMATCH", "row_count": len(rows)}
        return {"status": "PASSED", "ontop": "5.5.0", "exit_code": 0, "rows": len(rows),
                "probe": "C2 bounded subject/object edge"}

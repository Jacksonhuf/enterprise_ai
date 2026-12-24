"""Start loopback Ontop for one approved local planning asset, with column-only access."""

import argparse
import os
from pathlib import Path
import secrets
import subprocess
import time

import httpx

from prepare_planning_fact_runtime import PORTS, ROOT


PROFILES = {
    "supplier-performance": ("Supplier", ("suppliers", "supplier_id,supplier_name,on_time_rate")),
    "commitment-history": ("ATPCommitment", ("atp_commitments", "commitment_id,order_id,commitment_version,committed_date,confidence_score,commitment_type,cost_impact"),
                           ("mcp_atp_commitment_history", "commitment_id,order_id,commitment_version,committed_date,confidence_score,commitment_type,cost_impact"),
                           ("customer_orders", "order_id")),
    "substitution-qualification": ("urn:abc-val:substitution-qualification-model:Qualification",
        ("mcp_substitution_qualification", "qualification_id,bom_line_id,bom_version,primary_item_id,alternate_item_id,"
         "plant_id,effective_from,effective_to,primary_unit,alternate_unit,primary_units_per_alternate_unit,"
         "decision,source_ref,source_revision")),
    "work-center-acceptance": ("urn:abc-val:work-center-load-model:WorkCenterDayLoad",
        ("mcp_work_center_load_acceptance", "allocation_id,operation_id,work_center_id,plant_id,business_date,"
         "business_timezone,observed_at_utc,allocation_kind,resource_hours,capacity_available_hours,"
         "capacity_maintenance_hours,capacity_overtime_hours,source_ref,source_revision")),
    "atp-plan-acceptance": ("urn:abc-val:atp-plan-model:AtpPlan",
        ("mcp_atp_plan_acceptance", "plan_id,receipt_id,order_id,available_on,quantity,incremental_cost,"
         "currency,evidence_ref,source_ref,source_revision")),
}


def sql(statement):
    subprocess.run(["mysql", "--protocol=socket"], input=statement, text=True, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def start(kind):
    port = PORTS[kind]
    expected_class, *grants = PROFILES[kind]
    bundle = ROOT / f"{kind}-preview"
    if os.geteuid() != 0 or not all((bundle / n).is_file() for n in ("prepared.json", "mapping.obda", "ontology.ttl")):
        raise ValueError("Expected a local operator and prepared bundle")
    properties = Path(f"/run/cognara-ontop-{kind}.properties")
    unit = f"cognara-ontop-{kind}.service"
    if properties.exists() or subprocess.check_output(["ss", "-Hltn", f"sport = :{port}"], text=True).strip():
        raise ValueError("Already provisioned; inspect existing unit instead of replacing it")
    user, password = "ontop_plan_" + secrets.token_hex(5), secrets.token_hex(32)
    account = f"'{user}'@'127.0.0.1'"
    sql(f"CREATE USER {account} IDENTIFIED BY '{password}';")
    created_file = started = False
    try:
        for table, columns in grants:
            sql(f"GRANT SELECT ({columns}) ON Ontology_Demo_Database.{table} TO {account};")
        fd = os.open(properties, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        created_file = True
        with os.fdopen(fd, "w", encoding="ascii") as stream:
            stream.write("jdbc.url=jdbc:mysql://127.0.0.1:3306/Ontology_Demo_Database?allowLoadLocalInfile=false\n"
                         f"jdbc.driver=com.mysql.cj.jdbc.Driver\njdbc.user={user}\njdbc.password={password}\n")
        subprocess.run(["systemd-run", "--unit=" + unit, "--collect",
                        '--setenv=SPRING_APPLICATION_JSON={"server":{"address":"127.0.0.1"}}',
                        f"--property=ExecStopPost=/usr/bin/rm -f {properties}", "/opt/ontop", "endpoint",
                        "--port", str(port), "-m", str(bundle / "mapping.obda"), "-t", str(bundle / "ontology.ttl"),
                        "-p", str(properties), "--disable-portal-page"], check=True)
        started = True
        with httpx.Client(timeout=2, trust_env=False) as client:
            for _ in range(45):
                try:
                    class_iri = expected_class if ":" in expected_class else "urn:enterprise-cognitive-platform:supply-chain#" + expected_class
                    r = client.post(f"http://127.0.0.1:{port}/sparql",
                                    content=f"ASK {{ ?s a <{class_iri}> }}".encode(),
                                    headers={"Content-Type": "application/sparql-query", "Accept": "application/sparql-results+json"})
                    if r.is_success and r.json().get("boolean"):
                        print(f"{kind}: loopback read-only Ontop responded with mapped facts")
                        break
                except (httpx.HTTPError, ValueError):
                    pass
                if subprocess.run(["systemctl", "is-active", "--quiet", unit]).returncode:
                    raise RuntimeError("Ontop exited before readiness")
                time.sleep(.4)
            else:
                raise RuntimeError("Ontop did not pass readiness")
    except BaseException:
        if started:
            subprocess.run(["systemctl", "stop", unit], capture_output=True)
        if created_file:
            properties.unlink(missing_ok=True)
        sql(f"DROP USER {account};")
        raise


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("kind", choices=PROFILES)
    start(cli.parse_args().kind)

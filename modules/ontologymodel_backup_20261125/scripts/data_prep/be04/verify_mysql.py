"""Verify BE-04 source vs target using read-only connections and independent fingerprints."""

import argparse
from pathlib import Path

from . import mysql_plan as plan


def run(evidence, *, allow_shared_account=False):
    tables = plan.load_plan()
    with plan.connect("SOURCE") as source, plan.connect("TARGET_READ") as target:
        source_account, source_version, instance, source_data = plan.inspect_source(source, tables)
        target.start_transaction(isolation_level="REPEATABLE READ", consistent_snapshot=True, readonly=True)
        target_account, target_version, target_instance = plan.connection_facts(target, plan.TARGET)
        evidence.update(source_version=source_version, target_version=target_version)
        shared_account = source_account == target_account
        evidence["shared_account"] = shared_account
        if instance != target_instance or (shared_account and not allow_shared_account):
            raise plan.PlanError("TARGET_CONNECTION_NOT_ISOLATED")
        plan.confirm_schema(target, plan.TARGET, tables)
        target_data = plan.snapshot(target, plan.TARGET, tables)
        plan.add_statistics(evidence, tables, source_data, target_data)
        if plan.compare(source_data, target_data) != "identical":
            raise plan.PlanError("VERIFICATION_DATA_DIFFERS")
        evidence["status"] = "verified"
        return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-shared-account", action="store_true",
                        help="Allow the same approved local account for both read-only connections")
    parser.add_argument("--env-file", type=Path, help="Optional path to supply source and target reader settings")
    args = parser.parse_args(argv)
    return plan.emit_report(args, "mysql-verify", lambda evidence: run(
        evidence, allow_shared_account=args.allow_shared_account,
    ))


if __name__ == "__main__":
    raise SystemExit(main())

"""Plan or copy the selected BE-04 tables without importing platform code."""

import argparse
from contextlib import suppress
from pathlib import Path

from mysql.connector import Error

from . import mysql_plan as plan


def run(evidence, *, execute=False, allow_shared_account=False):
    tables = plan.load_plan()
    with plan.connect("SOURCE") as source:
        source_account, version, instance, source_data = plan.inspect_source(source, tables)
        evidence["source_version"] = version
        plan.add_statistics(evidence, tables, source_data)
        if not execute and not plan.target_reader_configured():
            evidence["status"] = "target_not_checked"
            return 0
        role = "TARGET_WRITE" if execute else "TARGET_READ"
        with plan.connect(role) as target:
            target.start_transaction(isolation_level="REPEATABLE READ", readonly=not execute)
            try:
                target_account, version, target_instance = plan.connection_facts(target, plan.TARGET)
                evidence["target_version"] = version
                shared_account = source_account == target_account
                evidence["shared_account"] = shared_account
                if instance != target_instance or (shared_account and not allow_shared_account):
                    raise plan.PlanError("TARGET_CONNECTION_NOT_ISOLATED")
                if execute:
                    plan.lock_target(target)
                plan.confirm_schema(target, plan.TARGET, tables)
                prior = plan.snapshot(target, plan.TARGET, tables, lock=execute)
                plan.add_statistics(evidence, tables, source_data, prior)
                state = plan.compare(source_data, prior)
                evidence["initial_target_state"] = state
                if state == "conflict":
                    raise plan.PlanError("TARGET_DATA_DIFFERS")
                if not execute or state == "identical":
                    target.rollback()
                    evidence["status"] = state
                    return 0
                plan.transfer(source, target, tables)
                verified = plan.snapshot(target, plan.TARGET, tables, lock=True)
                plan.add_statistics(evidence, tables, source_data, verified)
                if plan.compare(source_data, verified) != "identical":
                    raise plan.PlanError("POST_COPY_DATA_DIFFERS")
                target.commit()
                evidence["status"] = "copied"
                return 0
            except BaseException:
                with suppress(Error):
                    target.rollback()
                raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--dry-run", action="store_true", help="Inspect without data or schema writes (default)")
    modes.add_argument("--execute", action="store_true", help="Copy rows after separate G-MYSQL-LOAD authorization")
    parser.add_argument("--allow-shared-account", action="store_true",
                        help="Allow the same approved local account for both connections")
    parser.add_argument("--env-file", type=Path, help="Optional path to supply connection settings")
    args = parser.parse_args(argv)
    operation = "mysql-copy" if args.execute else "mysql-dry-run"
    return plan.emit_report(args, operation, lambda evidence: run(
        evidence, execute=args.execute, allow_shared_account=args.allow_shared_account,
    ))


if __name__ == "__main__":
    raise SystemExit(main())

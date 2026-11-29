#!/usr/bin/env python3
"""Rehearse full backup plus binlog point-in-time recovery on isolated MySQL."""

from __future__ import annotations

import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import time
import uuid

IMAGE = "mysql:8.4"
SOURCE_DB = "cognara_pitr_source"


class RehearsalError(RuntimeError):
    pass


def run(
    command: list[str],
    *,
    input_text: str | None = None,
    timeout: int = 60,
) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        command,
        input=input_text,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if result.returncode != 0:
        safe_command = [
            "MYSQL_PWD=REDACTED"
            if item.startswith("MYSQL_PWD=")
            else item
            for item in command
        ]
        stderr = result.stderr.strip()[:1000]
        raise RehearsalError(
            f"command failed ({result.returncode}): {safe_command!r}: {stderr}"
        )
    return result


def mysql(
    container: str,
    password: str,
    sql: str,
    *,
    database: str | None = None,
) -> str:
    command = [
        "docker",
        "exec",
        "-i",
        "-e",
        f"MYSQL_PWD={password}",
        container,
        "mysql",
        "--batch",
        "--skip-column-names",
        "-uroot",
    ]
    if database:
        command.append(database)
    try:
        result = run(command, input_text=sql)
    except RehearsalError as exc:
        raise RehearsalError(f"mysql step failed: {exc}; sql={sql[:160]!r}") from exc
    return result.stdout.strip()


def container_image(container: str) -> str:
    result = run(
        ["docker", "inspect", "-f", "{{.Config.Image}}", container],
        timeout=15,
    )
    return result.stdout.strip()


def wait_ready(container: str, password: str) -> None:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        result = subprocess.run(
            [
                "docker",
                "exec",
                "-e",
                f"MYSQL_PWD={password}",
                container,
                "mysql",
                "-uroot",
                "--batch",
                "--skip-column-names",
                "-e",
                "SELECT 1",
            ],
            capture_output=True,
            text=True,
        )
        if result.returncode == 0:
            return
        time.sleep(1)
    raise RehearsalError("isolated MySQL did not become ready")


def parse_source_coordinates(dump_header: str) -> tuple[str, int]:
    file_match = re.search(
        r"(?:SOURCE|MASTER)_LOG_FILE='([^']+)'", dump_header
    )
    pos_match = re.search(r"(?:SOURCE|MASTER)_LOG_POS=(\d+)", dump_header)
    if not file_match or not pos_match:
        raise RehearsalError("mysqldump did not emit source binlog coordinates")
    return file_match.group(1), int(pos_match.group(1))


def parse_status(status: str) -> tuple[str, int]:
    columns = status.split()
    if len(columns) < 2 or not columns[1].isdigit():
        raise RehearsalError("MySQL did not return binary log coordinates")
    return columns[0], int(columns[1])


def main() -> int:
    marker = uuid.uuid4().hex[:10]
    container = f"cognara-pitr-{marker}"
    password = secrets.token_hex(24)
    dump_path = "/tmp/cognara-pitr.sql"
    started = time.monotonic()
    started_container = False
    try:
        run(
            [
                "docker",
                "run",
                "--rm",
                "-d",
                "--name",
                container,
                "-e",
                f"MYSQL_ROOT_PASSWORD={password}",
                IMAGE,
                "--server-id=8420",
                "--log-bin=mysql-bin",
                "--binlog-format=ROW",
            ],
            timeout=60,
        )
        started_container = True
        wait_ready(container, password)

        mysql(
            container,
            password,
            f"""
CREATE DATABASE {SOURCE_DB};
CREATE TABLE {SOURCE_DB}.items (
  id INT PRIMARY KEY,
  label VARCHAR(64) NOT NULL
);
INSERT INTO {SOURCE_DB}.items(id,label) VALUES(1,'before_backup');
FLUSH BINARY LOGS;
""",
        )
        run(
            [
                "docker",
                "exec",
                "-e",
                f"MYSQL_PWD={password}",
                container,
                "sh",
                "-lc",
                "exec mysqldump -uroot --single-transaction --skip-lock-tables "
                "--set-gtid-purged=OFF --source-data=2 "
                f"{SOURCE_DB} > {dump_path}",
            ],
        )
        dump_header = run(
            [
                "docker",
                "exec",
                container,
                "sh",
                "-lc",
                f"sed -n '1,40p' {dump_path}",
            ],
        ).stdout
        start_file, start_pos = parse_source_coordinates(dump_header)

        mysql(
            container,
            password,
            "INSERT INTO "
            f"{SOURCE_DB}.items(id,label) VALUES(2,'after_backup');",
        )
        status = mysql(container, password, "SHOW BINARY LOG STATUS;")
        stop_file, stop_pos = parse_status(status)
        if stop_file != start_file or stop_pos <= start_pos:
            raise RehearsalError("binary log did not advance across recovery window")

        mysql(
            container,
            password,
            "INSERT INTO "
            f"{SOURCE_DB}.items(id,label) VALUES(3,'after_cutoff');",
        )
        mysql(
            container,
            password,
            f"DROP DATABASE {SOURCE_DB}; CREATE DATABASE {SOURCE_DB};",
        )
        run(
            [
                "docker",
                "exec",
                "-e",
                f"MYSQL_PWD={password}",
                container,
                "sh",
                "-lc",
                f"exec mysql -uroot {SOURCE_DB} < {dump_path}",
            ],
        )
        with tempfile.TemporaryDirectory(prefix="cognara-pitr-binlog-") as temporary:
            local_binlog = os.path.join(temporary, start_file)
            run(
                [
                    "docker",
                    "cp",
                    f"{container}:/var/lib/mysql/{start_file}",
                    local_binlog,
                ]
            )
            binlog_common = [
                "/usr/bin/mysqlbinlog",
                f"--start-position={start_pos}",
                f"--stop-position={stop_pos}",
                local_binlog,
            ]
            inspection_sql = run(
                [
                    *binlog_common,
                    "--base64-output=DECODE-ROWS",
                    "-vv",
                ],
                timeout=120,
            ).stdout
            replay_sql = run(binlog_common, timeout=120).stdout
        if "after_backup" not in inspection_sql:
            raise RehearsalError("binary log replay window omitted after_backup")
        if "BINLOG '" not in replay_sql:
            raise RehearsalError("binary log replay output omitted BINLOG statements")
        run(
            [
                "docker",
                "exec",
                "-i",
                "-e",
                f"MYSQL_PWD={password}",
                container,
                "mysql",
                "-uroot",
                SOURCE_DB,
            ],
            input_text=replay_sql,
            timeout=120,
        )
        rows = mysql(
            container,
            password,
            f"SELECT id,label FROM {SOURCE_DB}.items ORDER BY id;",
        ).splitlines()
        expected = ["1\tbefore_backup", "2\tafter_backup"]
        if rows != expected:
            raise RehearsalError(f"PITR row mismatch: {rows!r}")

        dump_sha = run(
            [
                "docker",
                "exec",
                container,
                "sha256sum",
                dump_path,
            ],
        ).stdout.split()[0]
        print(
            json.dumps(
                {
                    "status": "PASS",
                    "mysql_image": IMAGE,
                    "duration_sec": round(time.monotonic() - started, 3),
                    "backup_format": "mysqldump_single_transaction",
                    "start_file": start_file,
                    "start_position": start_pos,
                    "stop_position": stop_pos,
                    "restored_rows": len(rows),
                    "excluded_after_cutoff": True,
                    "dump_sha256": dump_sha,
                },
                ensure_ascii=False,
                sort_keys=True,
            )
        )
        return 0
    finally:
        if started_container and os.getenv("COGNARA_PITR_KEEP") != "1":
            try:
                if container_image(container) == IMAGE:
                    run(["docker", "stop", container], timeout=30)
            except (RehearsalError, subprocess.TimeoutExpired):
                pass


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (subprocess.TimeoutExpired, RehearsalError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        raise SystemExit(1)

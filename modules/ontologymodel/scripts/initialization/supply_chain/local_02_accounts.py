"""Prepare only the T04-05A-R1 loopback MySQL identities using the local login path."""

import argparse
import csv
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from uuid import UUID

from .initialize import MODULE, load
from .validation.checks import require


HOST = "127.0.0.1"
PORT = 3306
METADATA = "cognitive_platform_metadata"
STORE = MODULE / ".venv" / "t04-05a-r1"
CONFIG = STORE / "config.json"
WINDOWS = Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32"
MYSQL = Path("C:/Program Files/MySQL/MySQL Server 8.4/bin/mysql.exe")
READ = ("SELECT",)
INSERT = ("SELECT", "INSERT")
DOMAINS = {
    "a123": (METADATA, dict.fromkeys(("a1_asset", "a2_asset_metadata", "a3_asset_responsibility",
                                       "a3_asset_responsibility_history"), INSERT)),
    "a6": (METADATA, {"a6_asset_lifecycle_event": READ}),
    "b1": (METADATA, {"b1_model": (*INSERT, "UPDATE (label)"),
                      "b1_version": (*INSERT, "UPDATE (graph_metadata)"), "b1_member": INSERT,
                      "b1_entity": INSERT, "b1_reference": INSERT,
                      "b1_review": READ, "b1_annotation": READ}),
    "c1": (METADATA, dict.fromkeys(("c1_source", "c1_resource", "c1_resource_origin"), INSERT)),
    "erp_ro": ("ontology_demo_database", {"work_center_shifts": READ}),
    "facts_ro": ("cognitive_platform_data", {"work_center_shifts": READ}),
}


def account(domain):
    return f"t04r1_{domain}"


def local_operator():
    result = subprocess.run([WINDOWS / "whoami.exe", "/user", "/fo", "csv", "/nh"],
                            capture_output=True, text=True, timeout=5, check=False)
    require(result.returncode == 0, "Cannot identify the authenticated Windows operator")
    _, sid = next(csv.reader(result.stdout.splitlines()))
    require(re.fullmatch(r"S-1-[\d-]+", sid) is not None, "Cannot verify Windows operator SID")
    return sid


def protected_store(directory=STORE):
    # Use filesystem DACLs for local isolation. Never follow a replacement link.
    require(directory.is_dir() and directory.resolve() == directory and not directory.is_junction(),
            "The protected local configuration directory is unavailable")
    sid = local_operator()
    config = directory / "config.json"
    paths = [directory] + ([config] if config.exists() else [])
    for path in paths:
        require(path.resolve() == path and not path.is_symlink(), "Unexpected local configuration link")
        # SID rendering is locale-dependent. Verify the ACL with Windows security objects.
        shell = WINDOWS / "WindowsPowerShell" / "v1.0" / "powershell.exe"
        literal = str(path).replace("'", "''")
        kind = "DirectoryInfo" if path == directory else "FileInfo"
        command = (f"$acl=[IO.{kind}]::new('{literal}').GetAccessControl(); "
                   "$acl.GetOwner([Security.Principal.SecurityIdentifier]).Value; "
                   "$acl.AreAccessRulesProtected; "
                   "$acl.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier]) | "
                   "Where-Object AccessControlType -eq Allow | ForEach-Object {$_.IdentityReference.Value}")
        access = subprocess.run([shell, "-NoProfile", "-NonInteractive", "-Command", command],
                                capture_output=True, text=True, timeout=10, check=False)
        lines = access.stdout.strip().splitlines()
        require(access.returncode == 0 and len(lines) >= 3 and lines[0] == sid
                and (path != directory or lines[1] == "True") and set(lines[2:]) == {sid},
                "Local configuration must be owned by and accessible only to the Windows operator")
    return sid


def admin(sql, stage):
    args = [MYSQL, "--no-defaults", "--login-path=opt0203_admin", "--protocol=TCP", f"--host={HOST}",
            f"--port={PORT}", f"--database={METADATA}", "--connect-timeout=5", "--batch", "--raw",
            "--skip-column-names", "--default-character-set=utf8mb4"]
    result = subprocess.run(args, input=sql + "\n", capture_output=True, encoding="utf-8", timeout=15, check=False)
    require(result.returncode == 0, f"Local MySQL failed during {stage} (exit {result.returncode})")
    return [tuple(row.split("\t")) for row in result.stdout.splitlines()]


def save(config):
    pending = CONFIG.with_suffix(".pending")
    with pending.open("x", encoding="utf-8") as stream:
        json.dump(config, stream)
        stream.flush()
        os.fsync(stream.fileno())
    pending.replace(CONFIG)


def prepare(instance, *, renew):
    sid = protected_store()
    scope = load("validation/LOCAL-01_SCOPE.json")["mysql"]
    fingerprint = sha256(instance.encode()).hexdigest()
    require(fingerprint.startswith(scope["expected_historical_uuid_sha256_prefix"]), "Unapproved instance identifier")
    observed = admin("SELECT @@server_uuid, @@port, @@lower_case_table_names, DATABASE(), CURRENT_USER(), "
                     "@@general_log, @@log_raw, @@mandatory_roles;", "instance verification")
    require(observed == [(instance, str(PORT), "1", METADATA, "root@localhost", "0", "0", "")],
            "Instance, login, logger or mandatory role settings differ")
    plugins = admin("SELECT PLUGIN_NAME FROM information_schema.PLUGINS WHERE PLUGIN_TYPE = 'AUDIT' "
                    "AND PLUGIN_STATUS = 'ACTIVE';", "audit plugin verification")
    require({row[0] for row in plugins} <= {"sha2_cache_cleaner", "mysqlx_cache_cleaner"},
            "An unreviewed audit plugin is active")

    if CONFIG.exists():
        config = json.loads(CONFIG.read_text(encoding="utf-8"))
        require(config.get("sid") == sid and config.get("uuid") == instance, "Local enrollment differs")
    else:
        require(not renew, "Complete initial enrollment before renewing the development window")
        config = {"sid": sid, "uuid": instance, "expires_at": (datetime.now(UTC) + timedelta(days=1)).isoformat(),
                  "passwords": {}}
        save(config)
    used = config["passwords"]
    if renew:
        require(not (STORE / "revoked").exists() and set(used) == set(DOMAINS)
                and all(not record["staged"] for record in used.values()),
                "Enrollment must be complete and explicitly unrevoked before renewal")
    for domain, (database, tables) in DOMAINS.items():
        user = account(domain)
        principal = f"'{user}'@'{HOST}'"
        matches = admin(f"SELECT Host, account_locked FROM mysql.user WHERE User = '{user}';", f"{domain} account check")
        if domain not in used:
            require(not matches, f"Existing unenrolled account for {domain}; stop without overriding it")
            rows = admin(f"CREATE USER {principal} IDENTIFIED BY RANDOM PASSWORD ACCOUNT LOCK;", f"{domain} creation")
            require(len(rows) == 1 and len(rows[0]) >= 3 and rows[0][:2] == (user, HOST) and bool(rows[0][2]),
                    f"Unexpected enrollment receipt for {domain}; the account remains locked")
            used[domain] = {"password": rows[0][2], "staged": True}
            save(config)
        else:
            require(matches in ([(HOST, "Y")], [(HOST, "N")]), f"Enrolled account differs for {domain}")

        if used[domain]["staged"]:
            for table, privileges in tables.items():
                admin(f"GRANT {', '.join(privileges)} ON `{database}`.`{table}` TO {principal};", f"{domain} table grant")
            admin(f"ALTER USER {principal} ACCOUNT UNLOCK;", f"{domain} enrollment finalization")
            used[domain]["staged"] = False
            save(config)
    if renew:
        config["expires_at"] = (datetime.now(UTC) + timedelta(days=1)).isoformat()
        save(config)
    return {"status": "WINDOW_RENEWED" if renew else "PROVISIONED", "accounts": [account(domain) for domain in DOMAINS],
            "database_uuid_sha256": fingerprint}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instance-uuid", type=UUID, required=True)
    parser.add_argument("--confirm-local-development", action="store_true", required=True)
    parser.add_argument("--renew-development-window", action="store_true")
    args = parser.parse_args(argv)
    try:
        print(json.dumps(prepare(str(args.instance_uuid), renew=args.renew_development_window)))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        # This entry point never includes client stderr or password-bearing rows in an error.
        print(f"Account preparation stopped ({type(error).__name__})." if not isinstance(error, ValueError)
              or type(error) is not ValueError else f"Account preparation stopped: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

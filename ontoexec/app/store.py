"""平台库：任务、执行、证据、服务、发布。表前缀 de_，不与 A/B/C 混。"""
from __future__ import annotations

from contextlib import contextmanager
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from .config import PLATFORM_DB
from .fg_json_store import dumps_json, loads_json

SCHEMA = """
CREATE TABLE IF NOT EXISTS de_task(
  task_id TEXT PRIMARY KEY, envelope TEXT, status TEXT, execution_id TEXT,
  created_at TEXT, error TEXT, result TEXT
);
CREATE TABLE IF NOT EXISTS de_execution(
  execution_id TEXT PRIMARY KEY, task_id TEXT, capability_type TEXT,
  capability_version TEXT, status TEXT, duration_ms INTEGER, created_at TEXT
);
CREATE TABLE IF NOT EXISTS de_decision(
     decision_id TEXT PRIMARY KEY, service TEXT, category TEXT, scenario TEXT,
     reasoning TEXT, outcome TEXT, confidence REAL, risk TEXT, principal TEXT,
     evidence_refs TEXT, execution_ids TEXT, graph TEXT, created_at TEXT,
     plan_step_key TEXT, tenant TEXT, chain_digest TEXT, prev_digest TEXT
   );
   CREATE TABLE IF NOT EXISTS de_chat_turn(
  turn_id TEXT PRIMARY KEY, question TEXT NOT NULL, answer TEXT,
  payload TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS de_evidence(
  evidence_id TEXT PRIMARY KEY, execution_id TEXT, payload TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS de_service(
  service_id TEXT, version TEXT, definition TEXT, status TEXT, created_at TEXT,
  PRIMARY KEY(service_id, version)
);
CREATE TABLE IF NOT EXISTS de_release(
  service_id TEXT, version TEXT, channel TEXT, auth_policy TEXT, created_at TEXT,
  PRIMARY KEY(service_id, version, channel)
);
"""

JSON_PROBE_COLUMNS = {
    "de_task": ("envelope", "result"),
    "de_evidence": ("payload",),
    "de_service": ("definition",),
    "de_release": ("auth_policy",),
}


def connect() -> sqlite3.Connection:
    Path(PLATFORM_DB).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(PLATFORM_DB)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def transaction() -> Iterator[sqlite3.Connection]:
    conn = connect()
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init() -> None:
    with transaction() as c:
        c.executescript(SCHEMA)
        for column, decl in (("plan_step_key", "TEXT"), ("tenant", "TEXT"),
                             ("chain_digest", "TEXT"), ("prev_digest", "TEXT")):
            try:
                c.execute(f"ALTER TABLE de_decision ADD COLUMN {column} {decl}")
            except sqlite3.OperationalError:
                pass
        try:  # 兼容旧库
            c.execute("ALTER TABLE de_task ADD COLUMN result TEXT")
        except sqlite3.OperationalError:
            pass


def database_status() -> str:
    """Read-only schema probe; never creates a missing database."""
    path = Path(PLATFORM_DB)
    if not path.is_file():
        return "UNAVAILABLE"
    connection = None
    try:
        uri = path.resolve().as_uri() + "?mode=ro"
        connection = sqlite3.connect(uri, uri=True, timeout=1)
        connection.execute("SELECT 1 FROM de_service LIMIT 1").fetchone()
        for table, columns in JSON_PROBE_COLUMNS.items():
            projection = ", ".join(columns)
            rows = connection.execute(
                f"SELECT {projection} FROM {table} LIMIT 100"
            ).fetchall()
            for row in rows:
                for value in row:
                    if value is None:
                        continue
                    if not isinstance(value, str):
                        raise ValueError("JSON column is not text")
                    if not isinstance(loads_json(value), dict):
                        raise ValueError("JSON column root must be an object")
        return "AVAILABLE"
    except (OSError, sqlite3.Error, ValueError):
        return "UNAVAILABLE"
    finally:
        if connection is not None:
            connection.close()


# ---------------------------------------------------------------- task
def get_task(task_id: str) -> dict[str, Any] | None:
    with transaction() as c:
        r = c.execute("SELECT * FROM de_task WHERE task_id=?", (task_id,)).fetchone()
    return dict(r) if r else None


def save_task(task_id: str, envelope: dict[str, Any], status: str,
              execution_id: str | None, created_at: str, error: str | None = None,
              result: dict[str, Any] | None = None) -> None:
    with transaction() as c:
        c.execute(
            "INSERT OR REPLACE INTO de_task VALUES (?,?,?,?,?,?,?)",
            (task_id, dumps_json(envelope), status, execution_id,
             created_at, error, dumps_json(result) if result else None),
        )


def save_execution(ex: dict[str, Any]) -> None:
    with transaction() as c:
        c.execute("INSERT OR REPLACE INTO de_execution VALUES (?,?,?,?,?,?,?)",
                  (ex["execution_id"], ex["task_id"], ex["capability_type"],
                   ex["capability_version"], ex["status"], ex["duration_ms"], ex["created_at"]))


def save_evidence(evidence_id: str, execution_id: str, payload: dict[str, Any], created_at: str) -> None:
    with transaction() as c:
        c.execute("INSERT OR REPLACE INTO de_evidence VALUES (?,?,?,?)",
                  (evidence_id, execution_id, dumps_json(payload), created_at))


def get_evidence(evidence_id: str) -> dict[str, Any] | None:
    with transaction() as c:
        r = c.execute("SELECT * FROM de_evidence WHERE evidence_id=?", (evidence_id,)).fetchone()
    if not r:
        return None
    return {"evidence_id": r["evidence_id"], "execution_id": r["execution_id"],
            "created_at": r["created_at"], **loads_json(r["payload"])}


def get_evidence_by_execution(execution_id: str) -> dict[str, Any] | None:
    with transaction() as c:
        r = c.execute(
            "SELECT * FROM de_evidence WHERE execution_id=? ORDER BY created_at DESC LIMIT 1",
            (execution_id,),
        ).fetchone()
    if not r:
        return None
    return {"evidence_id": r["evidence_id"], "execution_id": r["execution_id"],
            "created_at": r["created_at"], **loads_json(r["payload"])}


def get_execution(execution_id: str) -> dict[str, Any] | None:
    with transaction() as c:
        r = c.execute("SELECT * FROM de_execution WHERE execution_id=?", (execution_id,)).fetchone()
    return dict(r) if r else None


def get_task_by_execution(execution_id: str) -> dict[str, Any] | None:
    with transaction() as c:
        r = c.execute("SELECT * FROM de_task WHERE execution_id=?", (execution_id,)).fetchone()
    return dict(r) if r else None


# ---------------------------------------------------------------- service
def save_service(defn: dict[str, Any], created_at: str) -> None:
    with transaction() as c:
        c.execute("INSERT OR REPLACE INTO de_service VALUES (?,?,?,?,?)",
                  (defn["service_id"], defn["version"],
                   dumps_json(defn), "REGISTERED", created_at))


def list_services() -> list[dict[str, Any]]:
    with transaction() as c:
        rows = c.execute("SELECT * FROM de_service ORDER BY service_id, version").fetchall()
    out = []
    for r in rows:
        d = loads_json(r["definition"])
        out.append({"service_id": r["service_id"], "version": r["version"],
                    "kind": d.get("kind"), "purpose": d.get("purpose"),
                    "status": r["status"], "created_at": r["created_at"]})
    return out


def get_service(service_id: str, version: str | None = None) -> dict[str, Any] | None:
    record = get_service_record(service_id, version)
    return record[0] if record else None


def get_service_record(
    service_id: str, version: str | None = None,
) -> tuple[dict[str, Any], str] | None:
    with transaction() as c:
        if version:
            r = c.execute("SELECT * FROM de_service WHERE service_id=? AND version=?",
                          (service_id, version)).fetchone()
        else:
            r = c.execute("SELECT * FROM de_service WHERE service_id=? ORDER BY version DESC LIMIT 1",
                          (service_id,)).fetchone()
    return (loads_json(r["definition"]), r["status"]) if r else None


def set_service_status(service_id: str, version: str, status: str) -> None:
    with transaction() as c:
        c.execute("UPDATE de_service SET status=? WHERE service_id=? AND version=?",
                  (status, service_id, version))


# ---------------------------------------------------------------- release
def save_release(service_id: str, version: str, channel: str,
                 auth_policy: dict[str, Any], created_at: str) -> None:
    with transaction() as c:
        c.execute("INSERT OR REPLACE INTO de_release VALUES (?,?,?,?,?)",
                  (service_id, version, channel, dumps_json(auth_policy), created_at))


def list_releases() -> list[dict[str, Any]]:
    with transaction() as c:
        rows = c.execute("SELECT * FROM de_release ORDER BY service_id, version, channel").fetchall()
    return [{"service_id": r["service_id"], "version": r["version"], "channel": r["channel"],
             "auth_policy": loads_json(r["auth_policy"]), "created_at": r["created_at"]} for r in rows]


def released_on(service_id: str, version: str, channel: str) -> bool:
    with transaction() as c:
        r = c.execute("SELECT 1 FROM de_release WHERE service_id=? AND version=? AND channel=?",
                      (service_id, version, channel)).fetchone()
    return r is not None


def purge_evidence_before(cutoff: str) -> int:
    with transaction() as c:
        cur = c.execute("DELETE FROM de_evidence WHERE created_at < ?", (cutoff,))
        return cur.rowcount or 0


def purge_test_services() -> int:
    """清掉测试夹具留下的服务（svc.test.*），保持目录干净。"""
    with transaction() as c:
        c.execute("DELETE FROM de_release WHERE service_id LIKE 'svc.test.%'")
        cur = c.execute("DELETE FROM de_service WHERE service_id LIKE 'svc.test.%'")
        return cur.rowcount or 0

def list_evidence_by_plan_step(plan_step_key: str, limit: int = 50) -> list[dict[str, Any]]:
    """按 F/G 的 plan_step_key 列出证据（联调对账用）。"""
    limit = max(1, min(int(limit), 200))
    with transaction() as c:
        rows = c.execute(
            """SELECT evidence_id, execution_id, payload, created_at
                 FROM de_evidence
                WHERE json_extract(payload, '$.plan_step_key') = ?
                ORDER BY created_at DESC LIMIT ?""",
            (plan_step_key, limit),
        ).fetchall()
    out = []
    for row in rows:
        payload = loads_json(row["payload"]) if isinstance(row["payload"], str) else (row["payload"] or {})
        asset = payload.get("asset") or {}
        out.append({
            "evidence_id": row["evidence_id"],
            "execution_id": row["execution_id"],
            "created_at": row["created_at"],
            "asset": asset,
            "capability": (payload.get("capability") or {}).get("type"),
            "provider": payload.get("provider"),
            "result_digest": payload.get("result_digest"),
        })
    return out

def verify_evidence(evidence_id: str) -> dict[str, Any] | None:
    """校验证据的 result_digest 是否与已存结果一致（防篡改/防错记）。"""
    evidence = get_evidence(evidence_id)
    if evidence is None:
        return None
    from .d3 import _digest

    task = get_task(evidence.get("task_id") or "")
    result = (task or {}).get("result")
    if isinstance(result, str):
        try:
            result = loads_json(result)
        except ValueError:
            result = None
    data = result.get("data") if isinstance(result, dict) else None
    expected = evidence.get("result_digest")
    actual = _digest(data) if data is not None else None
    return {
        "evidence_id": evidence_id,
        "execution_id": evidence.get("execution_id"),
        "task_id": evidence.get("task_id"),
        "result_digest": expected,
        "recomputed_digest": actual,
        "matches": expected is not None and expected == actual,
    }

def list_tasks_by_plan_step(plan_step_key: str, limit: int = 50) -> list[dict[str, Any]]:
    """按 plan_step_key 列出已提交任务（恢复/续跑时判断哪些步骤已执行）。"""
    limit = max(1, min(int(limit), 200))
    with transaction() as c:
        rows = c.execute(
            """SELECT task_id, execution_id, status, created_at, envelope, error
                 FROM de_task
                WHERE json_extract(envelope, '$.correlation_context.plan_step_key') = ?
                ORDER BY created_at DESC LIMIT ?""",
            (plan_step_key, limit),
        ).fetchall()
    out = []
    for row in rows:
        envelope = row["envelope"]
        if isinstance(envelope, str):
            try:
                envelope = loads_json(envelope)
            except ValueError:
                envelope = {}
        out.append({
            "task_id": row["task_id"],
            "execution_id": row["execution_id"],
            "status": row["status"],
            "created_at": row["created_at"],
            "capability": (envelope or {}).get("capability_type"),
            "asset_id": ((envelope or {}).get("target") or {}).get("asset_id"),
            "error": row["error"],
        })
    return out

def evidence_ids_for_task(task_id: str) -> list[str]:
    """同一任务产生的全部证据（按时间顺序）。"""
    with transaction() as c:
        rows = c.execute(
            "SELECT evidence_id FROM de_evidence WHERE execution_id IN "
            "(SELECT execution_id FROM de_task WHERE task_id=?) ORDER BY created_at",
            (task_id,),
        ).fetchall()
    return [r["evidence_id"] for r in rows]

def save_decision(record: dict[str, Any]) -> None:
    with transaction() as c:
        c.execute(
            "INSERT OR REPLACE INTO de_decision VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (record["decision_id"], dumps_json(record.get("service") or {}),
             record.get("category"), record.get("scenario"), record.get("reasoning"),
             record.get("outcome"), record.get("confidence"), record.get("risk"),
             record.get("principal"), dumps_json(record.get("evidence_refs") or []),
             dumps_json(record.get("execution_ids") or []),
             dumps_json(record.get("graph") or {}), record.get("created_at"),
             record.get("plan_step_key"), record.get("tenant"),
             record.get("chain_digest"), record.get("prev_digest")),
        )


def list_decisions(limit: int = 20, plan_step_key: str | None = None,
                   tenant: str | None = None) -> list[dict[str, Any]]:
    limit = max(1, min(int(limit), 200))
    clauses, params = [], []
    if plan_step_key:
        clauses.append("plan_step_key=?")
        params.append(plan_step_key)
    if tenant:
        clauses.append("tenant=?")
        params.append(tenant)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    with transaction() as c:
        rows = c.execute(
            f"SELECT * FROM de_decision{where} ORDER BY created_at DESC LIMIT ?",
            (*params, limit),
        ).fetchall()
    return [dict(r) for r in rows]


def get_decision(decision_id: str) -> dict[str, Any] | None:
    with transaction() as c:
        r = c.execute("SELECT * FROM de_decision WHERE decision_id=?", (decision_id,)).fetchone()
    return dict(r) if r else None


def save_chat_turn(question: str, payload: dict[str, Any]) -> str:
    turn_id = "cht_" + uuid.uuid4().hex
    created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with transaction() as c:
        c.execute(
            "INSERT INTO de_chat_turn (turn_id,question,answer,payload,created_at) VALUES (?,?,?,?,?)",
            (turn_id, question, payload.get("text"), dumps_json(payload), created_at),
        )
    return turn_id


def list_chat_turns(limit: int = 20) -> list[dict[str, Any]]:
    limit = max(1, min(int(limit), 100))
    with transaction() as c:
        rows = c.execute(
            "SELECT turn_id,question,answer,created_at FROM de_chat_turn ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_chat_turn(turn_id: str) -> dict[str, Any] | None:
    with transaction() as c:
        row = c.execute("SELECT * FROM de_chat_turn WHERE turn_id=?", (turn_id,)).fetchone()
    if row is None:
        return None
    item = dict(row)
    item["payload"] = loads_json(item.get("payload")) or {}
    return item

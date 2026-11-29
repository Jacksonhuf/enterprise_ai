"""上游 A/B/C 交付物的接入层。

原则：**以他们给的为准**，我们不重新造数据。
  · B1 TTL   → 语义（类 / 属性 / 关系）
  · B2 / B3  → 资产目录（指标、规则、经验、判断…）
  · SQL      → 业务数据（25 张表）

把 MySQL 建库脚本转成 SQLite（`data/upstream.db`），供 D 的适配器查询；
同时解析 TTL 与 B2/B3，供控制台展示"这次调用引用了上游什么"。
"""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import logging
import os
import re
import sqlite3
import tempfile
import zipfile
from pathlib import Path
from typing import Any, Iterator

from .config import DATA_DIR
from .fg_json_store import write_json

DEFAULT_DIR = Path(r"D:\XXY\AI大模型\TOB多智能体\方案材料\交付设计\联调测试")
UPSTREAM_DB = DATA_DIR / "upstream.db"
CACHE = DATA_DIR / "upstream_status.json"
MAX_UPSTREAM_FILES = 128
MAX_UPSTREAM_ENTRY_BYTES = 25 * 1024 * 1024
MAX_UPSTREAM_TOTAL_BYTES = 100 * 1024 * 1024
WINDOWS_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def _quote_identifier(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


SQL_IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")


def _archive_basename(filename: str) -> str:
    name = Path(filename.replace("\\", "/")).name
    if (
        not name
        or name in (".", "..")
        or any(char in '<>:"/\\|?*' or ord(char) < 32 for char in name)
        or name.rstrip(" .") != name
        or name.split(".", 1)[0].upper() in WINDOWS_RESERVED_NAMES
    ):
        raise ValueError("上游压缩包包含不安全文件名")
    return name

TYPE_MAP = [
    (r"VARCHAR\(\d+\)", "TEXT"),
    (r"CHAR\(\d+\)", "TEXT"),
    (r"DECIMAL\(\d+,\d+\)", "REAL"),
    (r"TINYINT\(\d+\)", "INTEGER"),
    (r"BIGINT", "INTEGER"),
    (r"SMALLINT", "INTEGER"),
    (r"INT", "INTEGER"),
    (r"DOUBLE|FLOAT", "REAL"),
    (r"DATETIME|TIMESTAMP|DATE|TIME", "TEXT"),
    (r"JSON", "TEXT"),
    (r"TEXT|LONGTEXT|MEDIUMTEXT", "TEXT"),
    (r"BLOB", "BLOB"),
]

SKIP_PREFIX = ("PRIMARY", "FOREIGN", "KEY", "INDEX", "UNIQUE", "CONSTRAINT", "CHECK")


# ---------------------------------------------------------------- 定位材料
def root() -> Path:
    p = Path(os.getenv("DE_UPSTREAM_DIR", DEFAULT_DIR))
    return p


def _unpacked() -> Path | None:
    """材料是 zip + docx；解到 data/upstream_src/ 下。"""
    src = root()
    if not src.exists():
        return None
    out = DATA_DIR / "upstream_src"
    zip_path = src / "供应链本体模型设计详细说明.zip"
    if not zip_path.exists():
        out.mkdir(parents=True, exist_ok=True)
        return out
    with zipfile.ZipFile(zip_path) as z:
        entries = [info for info in z.infolist() if not info.is_dir()]
        if len(entries) > MAX_UPSTREAM_FILES:
            raise ValueError("上游压缩包文件数超过限制")
        total = sum(info.file_size for info in entries)
        if total > MAX_UPSTREAM_TOTAL_BYTES:
            raise ValueError("上游压缩包解压总量超过限制")
        names = set()
        for info in entries:
            name = _archive_basename(info.filename)
            key = name.casefold()
            if not name or key in names:
                raise ValueError("上游压缩包包含空文件名或重复文件名")
            if info.file_size > MAX_UPSTREAM_ENTRY_BYTES:
                raise ValueError("上游压缩包单文件超过限制")
            if info.flag_bits & 0x1:
                raise ValueError("上游压缩包不支持加密文件")
            target = out / name
            if target.exists() and target.read_bytes() != z.read(info):
                raise ValueError("上游压缩包与现有解包文件冲突")
            names.add(key)
        out.mkdir(parents=True, exist_ok=True)
        for info in entries:
            target = out / _archive_basename(info.filename)
            if not target.exists():
                temporary = None
                try:
                    with tempfile.NamedTemporaryFile(
                        mode="wb",
                        dir=out,
                        prefix="upstream_src-",
                        suffix=".tmp",
                        delete=False,
                    ) as handle:
                        temporary = handle.name
                        handle.write(z.read(info))
                        handle.flush()
                        os.fsync(handle.fileno())
                    os.replace(temporary, target)
                finally:
                    if temporary and os.path.exists(temporary):
                        os.unlink(temporary)
    return out


# ---------------------------------------------------------------- SQL → SQLite
def _columns(block: str) -> tuple[list[tuple[str, str]], str | None]:
    cols: list[tuple[str, str]] = []
    pk: str | None = None
    for raw in block.split("\n"):
        line = raw.strip().rstrip(",")
        if not line:
            continue
        upper = line.upper()
        if upper.startswith("PRIMARY KEY"):
            m = re.search(r"\((.*?)\)", line)
            if m:
                if line[m.end():].strip():
                    raise ValueError("上游 SQL 主键定义不安全")
                pk_columns = [part.strip() for part in m.group(1).split(",")]
                if not pk_columns or any(
                    not SQL_IDENTIFIER_PATTERN.fullmatch(part)
                    for part in pk_columns
                ):
                    raise ValueError("上游 SQL 主键列名不安全")
                pk = ", ".join(pk_columns)
            continue
        if upper.startswith(SKIP_PREFIX):
            continue
        parts = line.split(None, 1)
        if len(parts) < 2:
            continue
        name, rest = parts[0], parts[1].upper()
        if not SQL_IDENTIFIER_PATTERN.fullmatch(name):
            raise ValueError("上游 SQL 列名不安全")
        sql_type = "TEXT"
        for pattern, target in TYPE_MAP:
            if re.search(pattern, rest):
                sql_type = target
                break
        cols.append((name, sql_type))
    return cols, pk


def build_db(force: bool = False) -> dict[str, Any]:
    src = _unpacked()
    if not src:
        return {"ok": False, "reason": "上游材料目录不存在"}
    sql_path = src / "create-database.sql"
    if not sql_path.exists():
        return {"ok": False, "reason": "缺 create-database.sql"}

    if UPSTREAM_DB.exists() and not force:
        return {"ok": True, "reused": True, **_counts()}

    sql = sql_path.read_text(encoding="utf-8", errors="ignore")
    sql = re.sub(r"CREATE DATABASE.*?;", "", sql, flags=re.S)

    # 逐行解析建表块：从 "CREATE TABLE x (" 到第一行以 ")" 开头
    blocks: list[tuple[str, str]] = []
    lines = sql.split("\n")
    i = 0
    while i < len(lines):
        m = re.match(r"\s*CREATE TABLE\s+(\w+)\s*\(", lines[i])
        if m:
            name = m.group(1)
            body: list[str] = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith(")"):
                body.append(lines[i])
                i += 1
            blocks.append((name, "\n".join(body)))
        i += 1

    if not blocks:
        return {"ok": False, "reason": "没有解析到 CREATE TABLE"}

    UPSTREAM_DB.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    conn = None
    created: list[str] = []
    failed: list[str] = []
    try:
        with tempfile.NamedTemporaryFile(
            dir=UPSTREAM_DB.parent,
            prefix=f"{UPSTREAM_DB.stem}-",
            suffix=".tmp.db",
            delete=False,
        ) as handle:
            temporary = handle.name
        conn = sqlite3.connect(temporary)
        for name, block in blocks:
            cols, pk = _columns(block)
            if not cols:
                continue
            ddl = ", ".join(f"{_quote_identifier(c)} {t}" for c, t in cols)
            if pk:
                ddl += ", PRIMARY KEY (" + ", ".join(
                    _quote_identifier(part.strip())
                    for part in pk.split(",")
                ) + ")"
            conn.execute(f'CREATE TABLE "{name}" ({ddl})')
            created.append(name)
        conn.commit()

        # 灌数据：逐条 INSERT，失败的单独记
        inserted: dict[str, int] = {}
        for stmt in re.findall(r"INSERT INTO [^;]+;", sql, re.S):
            table = re.search(r"INSERT INTO (\w+)", stmt).group(1)
            try:
                conn.execute(stmt)
                inserted[table] = inserted.get(table, 0) + 1
            except sqlite3.Error as e:
                failed.append(f"{table}: {e}")
        conn.commit()

        # 文档检索用本地语料补一张表（上游包不含文档数据，这里明确标注）
        docs = DATA_DIR / "raw" / "documents.csv"
        if docs.exists():
            conn.execute('CREATE TABLE IF NOT EXISTS "document" '
                         '(doc_id TEXT, item_id TEXT, doc_type TEXT, title TEXT, content TEXT)')
            with docs.open(encoding="utf-8-sig", newline="") as f:
                rows = [(r.get("doc_id"), r.get("item_id"), r.get("doc_type"),
                         r.get("title"), r.get("content")) for r in csv_reader(f)]
            conn.executemany('INSERT INTO "document" VALUES (?,?,?,?,?)', rows)
            conn.commit()
        conn.close()
        conn = None
        os.replace(temporary, UPSTREAM_DB)
        temporary = None
    finally:
        if conn is not None:
            conn.close()
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)

    st = {"ok": True, "tables": len(created), "created": created,
          "failed_inserts": failed[:5], "status_cache": "AVAILABLE",
          **_counts()}
    try:
        _write_status(st)
    except (OSError, ValueError):
        st["status_cache"] = "UNAVAILABLE"
        logging.getLogger(__name__).warning(
            "Upstream database committed but status cache is unavailable"
        )
    return st


def _write_status(status: dict[str, Any]) -> None:
    write_json(CACHE, status)


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(UPSTREAM_DB)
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


def _counts() -> dict[str, Any]:
    if not UPSTREAM_DB.exists():
        return {}
    out: dict[str, int] = {}
    with transaction() as c:
        names = [r[0] for r in c.execute(
            "SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
        for n in names:
            out[n] = c.execute(
                f"SELECT COUNT(*) FROM {_quote_identifier(n)}"
            ).fetchone()[0]
    return {"table_counts": out, "total_rows": sum(out.values())}


# ---------------------------------------------------------------- TTL / B2 / B3
def _parse_ttl(path: Path) -> dict[str, Any]:
    txt = path.read_text(encoding="utf-8", errors="ignore")
    classes = sorted(set(re.findall(r"^sc:(\w+)\s+a\s+owl:Class", txt, re.M)))
    obj = sorted(set(re.findall(r"^sc:(\w+)\s+a\s+owl:ObjectProperty", txt, re.M)))
    data = sorted(set(re.findall(r"^sc:(\w+)\s+a\s+owl:DatatypeProperty", txt, re.M)))
    return {"classes": classes, "object_properties": obj, "datatype_properties": data,
            "sha256": _sha(path), "size": path.stat().st_size}


def _parse_assets(path: Path, prefix: str) -> dict[str, Any]:
    txt = path.read_text(encoding="utf-8", errors="ignore")
    ids = sorted(set(re.findall(rf"{re.escape(prefix)}\.\d-([A-Z]+)-(\d+)", txt)))
    return {"count": len(ids), "ids": [f"{prefix}-{a}-{b}" for a, b in ids],
            "sha256": _sha(path), "size": path.stat().st_size}


def _sha(p: Path) -> str:
    return "sha256:" + hashlib.sha256(p.read_bytes()).hexdigest()


def csv_reader(f):
    import csv as _csv
    return _csv.DictReader(f)


# ---------------------------------------------------------------- 我们的 ref → 上游 B2 资产
# 诚实映射：一个能力可能对应多条上游资产时全部列出，不假装 1:1
B2_REFS: dict[str, list[str]] = {
    "metric.wc.daily_capacity": ["B2.2-CALC-001"],
    "metric.operation.duration": ["B2.2-CALC-002"],
    "metric.order.earliest_completion": ["B2.2-CALC-003"],
    "metric.inventory.available": ["B2.2-CALC-004"],
    "rule.capacity.overload": ["B2.3-RULE-001"],
    "rule.moq.min_batch": ["B2.3-RULE-009"],
    "rule.inventory.no_double_promise": ["B2.3-RULE-004"],
    "rule.inventory.transit_buffer": ["B2.3-RULE-005"],
    "rule.bom.alternative_allowed": ["B2.3-RULE-006"],
    # 交期判断是组合能力，对应多条资产
    "rule.atp.can_commit": ["B2.2-CALC-003", "B2.2-CALC-004", "B2.3-RULE-003"],
}

B1_CLASS = {
    "CustomerOrder": "sc:CustomerOrder", "Inventory": "sc:Inventory",
    "ProductionOrder": "sc:ProductionOrder", "Operation": "sc:Operation",
    "WorkCenter": "sc:WorkCenter", "Customer": "sc:Customer",
    "FinishedItem": "sc:FinishedItem", "Supplier": "sc:Supplier",
    "BOMLevel": "sc:BOMLevel", "Routing": "sc:Routing",
    "ATPCommitment": "sc:ATPCommitment", "Document": "sc:Document",
}

# 指标 → (本体类, 物理表)：证据里没有 entity 时用它补出来
METRIC_SOURCE = {
    "metric.inventory.available": ("Inventory", "inventory"),
    "metric.wc.daily_capacity": ("WorkCenter", "work_centers"),
    "metric.order.earliest_completion": ("ProductionOrder", "production_orders"),
    "metric.operation.duration": ("Operation", "operations"),
}

# 规则 → (本体类, 涉及的表)：规则本身不算表，但输入来自这些表
RULE_SOURCE = {
    "rule.atp.can_commit": ("CustomerOrder", ["customer_orders", "inventory", "production_orders"]),
    "rule.moq.min_batch": ("FinishedItem", ["finished_items"]),
    "rule.capacity.overload": ("WorkCenter", ["work_centers"]),
    "rule.inventory.no_double_promise": ("Inventory", ["inventory"]),
    "rule.inventory.transit_buffer": ("Inventory", ["inventory", "inventory_inbound"]),
}


def b2_refs(ref: str | None) -> list[str]:
    return B2_REFS.get(ref or "", [])


# ---------------------------------------------------------------- 本体解析
def _src() -> Path | None:
    return _unpacked()


def ontology() -> dict[str, Any]:
    """把 B1 TTL 解析成「类 → 属性（含源字段）」的结构，供前端展示。"""
    src = _src()
    if not src:
        return {"available": False}
    p = src / "B1_supply_chain_ontology_v1.1.ttl"
    if not p.exists():
        return {"available": False, "reason": "缺 B1 TTL"}
    txt = p.read_text(encoding="utf-8", errors="ignore")

    # 类块
    classes: dict[str, dict[str, Any]] = {}
    for m in re.finditer(r"^sc:(\w+)\s+a\s+owl:Class\s*;(.*?)\.\s*$", txt, re.M | re.S):
        name, body = m.group(1), m.group(2)
        label = re.search(r'rdfs:label\s+"([^"]*)"', body)
        domain = re.search(r'sc:businessDomain\s+"([^"]*)"', body)
        comment = re.search(r'rdfs:comment\s+"([^"]*)"', body, re.S)
        classes[name] = {
            "uri": f"sc:{name}", "label": label.group(1) if label else name,
            "domain": domain.group(1) if domain else "", "comment": (comment.group(1) if comment else "")[:120],
            "datatype_properties": [], "object_properties": [],
        }

    # 属性块
    for m in re.finditer(r"^sc:(\w+)\s+a\s+owl:(DatatypeProperty|ObjectProperty)(.*?)\.\s*$",
                         txt, re.M | re.S):
        pname, kind, body = m.group(1), m.group(2), m.group(3)
        dom = re.search(r"rdfs:domain\s+sc:(\w+)", body)
        rng = re.search(r"rdfs:range\s+(\w+):(\w+)", body)
        label = re.search(r'rdfs:label\s+"([^"]*)"', body)
        srcfield = re.search(r'sc:sourceFieldPath\s+"([^"]*)"', body)
        comment = re.search(r'rdfs:comment\s+"([^"]*)"', body, re.S)
        if not dom:
            continue
        owner = classes.get(dom.group(1))
        if not owner:
            continue
        item = {
            "name": pname,
            "label": label.group(1) if label else pname,
            "range": f"{rng.group(1)}:{rng.group(2)}" if rng else "",
            "source_field": srcfield.group(1) if srcfield else "",
            "comment": (comment.group(1) if comment else "")[:100],
        }
        key = "object_properties" if kind == "ObjectProperty" else "datatype_properties"
        owner[key].append(item)

    out = sorted(classes.values(), key=lambda c: (c["domain"], c["uri"]))
    return {"available": True, "classes": out,
            "stats": {"classes": len(out),
                      "object_properties": sum(len(c["object_properties"]) for c in out),
                      "datatype_properties": sum(len(c["datatype_properties"]) for c in out)}}


def relations() -> dict[str, Any]:
    """只取对象属性，画关系图用。"""
    ont = ontology()
    if not ont.get("available"):
        return ont
    edges = []
    for c in ont["classes"]:
        for r in c["object_properties"]:
            edges.append({"from": c["label"], "from_uri": c["uri"],
                          "to": r["range"], "relation": r["name"],
                          "label": r["label"], "source_field": r["source_field"],
                          "comment": r.get("comment", "")})
    return {"available": True, "edges": edges, "count": len(edges)}


# ---------------------------------------------------------------- 表浏览
def _ddl_blocks() -> dict[str, str]:
    src = _src()
    if not src:
        return {}
    p = src / "create-database.sql"
    if not p.exists():
        return {}
    lines = p.read_text(encoding="utf-8", errors="ignore").split("\n")
    out: dict[str, str] = {}
    i = 0
    while i < len(lines):
        m = re.match(r"\s*CREATE TABLE\s+(\w+)\s*\(", lines[i])
        if m:
            name, buf = m.group(1), [lines[i]]
            i += 1
            while i < len(lines) and not lines[i].strip().startswith(")"):
                buf.append(lines[i])
                i += 1
            out[name] = "\n".join(buf)
        i += 1
    return out


def table_detail(name: str, limit: int = 20) -> dict[str, Any]:
    if not UPSTREAM_DB.exists():
        return {"available": False, "reason": "上游库未构建"}
    if limit < 1:
        return {"available": False, "reason": "limit 必须为正整数"}
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,127}", name):
        return {"available": False, "reason": "表名不符合安全标识符规则"}
    with transaction() as c:
        actual = c.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
            (name,),
        ).fetchone()
        if not actual:
            return {"available": False, "reason": "表不存在"}
        name = actual[0]
        quoted = _quote_identifier(name)
        cols = [r[1] for r in c.execute(f"PRAGMA table_info({quoted})").fetchall()]
        if not cols:
            return {"available": False, "reason": "表不存在"}
        rows = [dict(r) for r in c.execute(
            f"SELECT * FROM {quoted} LIMIT ?", (min(limit, 200),)).fetchall()]
        total = c.execute(f"SELECT COUNT(*) FROM {quoted}").fetchone()[0]
    return {"available": True, "table": name, "columns": cols, "rows": rows,
            "row_count": total, "ddl": _ddl_blocks().get(name, ""),
            "note": "本地补充的 document 表不在上游包里" if name == "document" else ""}


def status() -> dict[str, Any]:
    """联调视图用：上游是谁、给了什么、我们用了什么。"""
    src = _unpacked()
    if not src:
        return {"available": False, "reason": "未找到上游材料目录"}

    files = []
    for p in sorted(src.glob("*")):
        if p.is_file():
            files.append({"name": p.name, "size": p.stat().st_size, "sha256": _sha(p)})

    ttl = _parse_ttl(src / "B1_supply_chain_ontology_v1.1.ttl") \
        if (src / "B1_supply_chain_ontology_v1.1.ttl").exists() else {}
    b2 = _parse_assets(src / "B2_supply_chain_business_operations.md", "B2") \
        if (src / "B2_supply_chain_business_operations.md").exists() else {}
    b3 = _parse_assets(src / "B3_supply_chain_reasoning_action_assets.md", "B3") \
        if (src / "B3_supply_chain_reasoning_action_assets.md").exists() else {}

    counts = _counts()
    return {
        "available": True,
        "root": "configured",
        "files": files,
        "b1": {"classes": len(ttl.get("classes", [])),
               "object_properties": len(ttl.get("object_properties", [])),
               "datatype_properties": len(ttl.get("datatype_properties", [])),
               "class_list": ttl.get("classes", []),
               "sha256": ttl.get("sha256")},
        "b2": {"assets": b2.get("count", 0), "ids": b2.get("ids", [])[:40],
               "sha256": b2.get("sha256")},
        "b3": {"assets": b3.get("count", 0), "ids": b3.get("ids", [])[:40],
               "sha256": b3.get("sha256")},
        "c1": {"tables": len(counts.get("table_counts", {})),
               "rows": counts.get("total_rows", 0),
               "table_counts": counts.get("table_counts", {})},
        "db": UPSTREAM_DB.name,
    }

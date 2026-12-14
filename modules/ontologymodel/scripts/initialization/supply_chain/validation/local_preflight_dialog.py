"""Local masked credential dialog for the read-only LOCAL-01 preflight."""

import argparse
import json
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Thread
import tkinter as tk
from tkinter import ttk

import mysql.connector
from neo4j import GraphDatabase, READ_ACCESS
from neo4j.exceptions import DriverError, Neo4jError


HERE = Path(__file__).resolve().parent
MYSQL_STEPS = ("instance", "schemas", "tables", "columns", "foreign_keys", "view_dependencies", "triggers", "programs")
GRAPH_STEPS = ("databases", "scope_counts", "legacy_batch", "relationship_counts", "constraints", "indexes")


def statements(file, comment):
    content = (HERE / file).read_text(encoding="utf-8")
    executable = "\n".join(line for line in content.splitlines() if not line.lstrip().startswith(comment))
    return [statement.strip() for statement in executable.split(";") if statement.strip()]


def mysql_probe(user, password):
    sql = statements("LOCAL-01_mysql_preflight.sql", "--")
    result = {}
    with mysql.connector.connect(host="127.0.0.1", port=3306, user=user, password=password,
                                 connection_timeout=5, read_timeout=12) as connection:
        connection.start_transaction(readonly=True)
        with connection.cursor(dictionary=True) as cursor:
            for name, statement in zip(MYSQL_STEPS, sql, strict=True):
                cursor.execute(statement)
                result[name] = cursor.fetchall()
        connection.rollback()
    return result


def graph_probe(user, password, database):
    sql = statements("LOCAL-01_neo4j_preflight.cypher", "//")
    result = {"selected_database": database}
    with GraphDatabase.driver("bolt://127.0.0.1:7687", auth=(user, password), connection_timeout=5,
                              max_transaction_retry_time=0) as driver:
        with driver.session(database="system", default_access_mode=READ_ACCESS) as session:
            result["databases"] = session.run(
                "SHOW DATABASES YIELD name,currentStatus WHERE name=$selected RETURN name,currentStatus",
                selected=database,
            ).data()
        if not any(row["name"] == database and row["currentStatus"] == "online" for row in result["databases"]):
            raise ValueError("The selected graph database is not online or visible")
        with driver.session(database=database, default_access_mode=READ_ACCESS) as session:
            def read(tx):
                for name, statement in zip(GRAPH_STEPS[1:], sql[1:], strict=True):
                    result[name] = tx.run(statement).data()
            session.execute_read(read)
    return result


def collect(values, output, queue):
    mysql_user, mysql_password, graph_user, graph_password, database = values
    try:
        result = {"stage": "LOCAL-01_READ_ONLY_PREFLIGHT",
                  "mysql": mysql_probe(mysql_user, mysql_password),
                  "neo4j": graph_probe(graph_user, graph_password, database)}
        with output.open("x", encoding="utf-8") as file:
            json.dump(result, file, ensure_ascii=False, indent=2)
            file.write("\n")
    except mysql.connector.Error as error:
        queue.put(f"MySQL 连接或读取失败（错误码 {error.errno}）。请检查项目账号和 3306 连接后重试。")
    except (DriverError, Neo4jError) as error:
        queue.put(f"Neo4j 连接或读取失败（{type(error).__name__}）。请核对图数据库名和账号后重试。")
    except (OSError, ValueError) as error:
        queue.put(f"预检未完成（{type(error).__name__}）。请关闭后重开。")
    else:
        queue.put(None)


def show(output, *, operation=collect, apply=False):
    root = tk.Tk()
    root.title("T04 LOCAL-01 · 确认备份与初始化" if apply else "T04 LOCAL-01 · 本机只读登录")
    root.geometry("610x380" if apply else "580x342")
    root.resizable(False, False)
    content = ttk.Frame(root, padding=20)
    content.pack(fill="both", expand=True)
    prompt = ("仅处理已批准的两个业务库、正式管理库和专用图。请确认依赖这些对象的写入者已停用。"
              if apply else "输入本机项目账号。只核实对象范围，不创建、删除或装载数据。")
    ttk.Label(content, text=prompt, wraplength=540).grid(
        row=0, column=0, columnspan=2, sticky="w", pady=(0, 12)
    )
    entries = []
    for row, (label, password) in enumerate((
        ("MySQL 用户名（127.0.0.1:3306）", False), ("MySQL 密码", True),
        ("Neo4j 用户名（127.0.0.1:7687）", False), ("Neo4j 密码", True), ("专用图数据库名", False),
    ), 1):
        ttk.Label(content, text=label).grid(row=row, column=0, sticky="w", pady=4)
        field = ttk.Entry(content, width=30, show="●" if password else "")
        field.grid(row=row, column=1, sticky="ew", padx=(12, 0))
        entries.append(field)
    entries[-1].insert(0, "neo4j")
    ready = tk.BooleanVar(value=not apply)
    if apply:
        ttk.Checkbutton(content, text="已停用目标库的业务写入，使用已批准的备份和对象范围", variable=ready).grid(
            row=6, column=0, columnspan=2, sticky="w", pady=(6, 0)
        )
    status = ttk.Label(content, text="填写本机凭据后继续。", wraplength=510)
    status.grid(row=7, column=0, columnspan=2, sticky="w", pady=(10, 0))
    queue = SimpleQueue()

    def begin():
        if not ready.get():
            status.config(text="请先确认已停用目标库的业务写入。")
            return
        values = tuple(entry.get() for entry in entries)
        if not all(values):
            status.config(text="请填写两组用户名和密码，并确认图数据库名。")
            return
        # Clear displayed password fields immediately. Credentials are never written to output.
        for i in (1, 3):
            entries[i].delete(0, "end")
        button.state(["disabled"])
        status.config(text="正在核实并备份，随后按白名单装载和验证。请勿关闭窗口……"
                      if apply else "正在连接本机 MySQL 与 Neo4j，执行只读检查……")
        root.protocol("WM_DELETE_WINDOW", lambda: None)
        Thread(target=operation, args=(values, output, queue), daemon=True).start()
        root.after(200, check)

    def check():
        try:
            failure = queue.get_nowait()
        except Empty:
            root.after(200, check)
            return
        if failure is None:
            status.config(text="实际初始化及读回验证已完成。请回到聊天回复“已完成”。"
                          if apply else "只读预检已完成。请回到聊天回复“预检完成”。")
            button.config(text="关闭", command=root.destroy)
        else:
            status.config(text=failure)
            if apply:
                button.config(text="关闭", command=root.destroy)
        root.protocol("WM_DELETE_WINDOW", root.destroy)
        button.state(["!disabled"])

    button = ttk.Button(content, text="登录并执行已批准初始化" if apply else "登录并核查", command=begin)
    button.grid(row=8 if apply else 6, column=1, sticky="e", pady=(14, 0))
    entries[0].focus_set()
    root.mainloop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    show(parser.parse_args().output)

"""配置：路径与端口。"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTRACTS_DIR = Path(os.getenv("DE_CONTRACTS_DIR", ROOT / "contracts"))
DATA_DIR = Path(os.getenv("DE_DATA_DIR", ROOT / "data"))
RAW_DIR = DATA_DIR / "raw"
UPSTREAM_RAW = RAW_DIR
SCENARIO_DB = DATA_DIR / "scenario.db"
PLATFORM_DB = DATA_DIR / "platform.db"

HOST = os.getenv("DE_HOST", "127.0.0.1")
PORT = int(os.getenv("DE_PORT", "8033"))


def boolean_env(name: str) -> bool:
    value = os.getenv(name, "").strip().lower()
    if value in ("", "0", "false", "no"):
        return False
    if value in ("1", "true", "yes"):
        return True
    raise ValueError(f"{name} must be a boolean flag")


def startup_bootstrap_enabled() -> bool:
    return boolean_env("DE_STARTUP_BOOTSTRAP")

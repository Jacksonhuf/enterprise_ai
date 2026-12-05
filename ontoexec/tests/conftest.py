"""D/E 测试的公共数据准备。

不依赖外部预先导出的 DE_DATA_DIR：默认用仓库内 data 目录，
先把平台库与服务定义确保到当前版本，再跑用例。
"""
from __future__ import annotations

import os

import pytest


@pytest.fixture(scope="session", autouse=True)
def _ensure_data_plane():
    if os.getenv("DE_SKIP_TEST_BOOTSTRAP") == "1":
        yield
        return
    from app import bootstrap

    bootstrap.ensure()
    yield

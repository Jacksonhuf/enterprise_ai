"""包入口：python -m app 或安装后的 ontoexec 命令。"""
from __future__ import annotations

import uvicorn

from .config import HOST, PORT


def main() -> None:
    """启动 HTTP 服务（默认 127.0.0.1:8033）。"""
    uvicorn.run("app.api:app", host=HOST, port=PORT, reload=False, log_level="info")


if __name__ == "__main__":
    main()

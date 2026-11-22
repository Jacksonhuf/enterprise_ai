"""开发启动：python run.py"""
from __future__ import annotations

import uvicorn

from app.config import HOST, PORT

if __name__ == "__main__":
    uvicorn.run("app.api:app", host=HOST, port=PORT, reload=False, log_level="info")

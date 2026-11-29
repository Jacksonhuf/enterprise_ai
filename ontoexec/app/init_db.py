"""Explicit local schema and seed initialization for the D/E verification app."""
from __future__ import annotations

import json

from . import store
from .fg_support import ensure_data_plane


def main() -> int:
    store.init()
    created = ensure_data_plane()
    print(
        json.dumps(
            {
                "status": "INITIALIZED",
                "platform_database_status": store.database_status(),
                "created": created,
            },
            ensure_ascii=False,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

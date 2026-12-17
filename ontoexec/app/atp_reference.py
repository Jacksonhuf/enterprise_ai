"""Compatibility import for the reference ATP engine outside the app package."""
from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from atp_reference_engine import ATPService  # noqa: E402

__all__ = ["ATPService"]

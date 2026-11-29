"""R21: the native API uses lifespan without changing startup fail-closed behavior."""
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.api import app


def test_native_api_runs_startup_validation_once():
    with patch("app.api._startup") as startup:
        with TestClient(app):
            pass
    startup.assert_called_once_with()


def test_native_api_propagates_startup_failure():
    with patch("app.api._startup", side_effect=RuntimeError("invalid startup")):
        with pytest.raises(RuntimeError, match="invalid startup"):
            with TestClient(app):
                pass

"""R15/R21: bootstrap must not report success for a partial upstream checkout."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def _import_source_module():
    path = ROOT / "scripts/import-source.py"
    spec = spec_from_file_location("cognara_import_source", path)
    assert spec is not None and spec.loader is not None
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_complete_inventory_is_required(tmp_path):
    module = _import_source_module()
    for relative in module.REQUIRED_SOURCE_FILES:
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    for relative in module.REQUIRED_SOURCE_DIRS:
        (tmp_path / relative).mkdir(parents=True, exist_ok=True)
    assert module.missing_sources(tmp_path) == []
    assert module.source_complete(tmp_path)


def test_missing_anydoc_dependency_rejects_partial_checkout(tmp_path):
    module = _import_source_module()
    for relative in module.REQUIRED_SOURCE_FILES:
        if relative.endswith("anydoc-go/go.mod"):
            continue
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    for relative in module.REQUIRED_SOURCE_DIRS:
        (tmp_path / relative).mkdir(parents=True, exist_ok=True)
    assert module.missing_sources(tmp_path) == [
        "backend/platform/third_party/anydoc-go/go.mod"
    ]
    assert not module.source_complete(tmp_path)

"""Upstream zip extraction is bounded and filename-deterministic."""
from __future__ import annotations

import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import upstream


class UpstreamUnpackSafetyTests(unittest.TestCase):
    def _archive(self, directory: Path, entries: dict[str, bytes]) -> Path:
        path = directory / "供应链本体模型设计详细说明.zip"
        with zipfile.ZipFile(path, "w") as archive:
            for name, content in entries.items():
                archive.writestr(name, content)
        return path

    def test_duplicate_basenames_are_rejected_before_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "source"
            root.mkdir()
            self._archive(
                root,
                {
                    "a/create-database.sql": b"one",
                    "b/create-database.sql": b"two",
                },
            )
            output = Path(tmp) / "output"
            with patch.object(upstream, "root", return_value=root), patch.object(
                upstream, "DATA_DIR", output
            ):
                with self.assertRaisesRegex(ValueError, "重复"):
                    upstream._unpacked()
            self.assertFalse((output / "upstream_src" / "create-database.sql").exists())

    def test_valid_archive_extracts_without_temporary_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "source"
            root.mkdir()
            self._archive(
                root,
                {
                    "docs/create-database.sql": b"CREATE TABLE sample(id TEXT);",
                    "docs/readme.md": b"fixture",
                },
            )
            output = Path(tmp) / "output"
            with patch.object(upstream, "root", return_value=root), patch.object(
                upstream, "DATA_DIR", output
            ):
                result = upstream._unpacked()
            extracted = result
            self.assertEqual(
                (extracted / "create-database.sql").read_bytes(),
                b"CREATE TABLE sample(id TEXT);",
            )
            self.assertEqual((extracted / "readme.md").read_bytes(), b"fixture")
            self.assertEqual(list(extracted.glob("upstream_src-*.tmp")), [])

    def test_existing_different_file_is_rejected_without_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "source"
            root.mkdir()
            self._archive(root, {"create-database.sql": b"new-content"})
            output = Path(tmp) / "output"
            extracted = output / "upstream_src"
            extracted.mkdir(parents=True)
            existing = extracted / "create-database.sql"
            existing.write_bytes(b"old-content")
            with patch.object(upstream, "root", return_value=root), patch.object(
                upstream, "DATA_DIR", output
            ):
                with self.assertRaisesRegex(ValueError, "冲突"):
                    upstream._unpacked()
            self.assertEqual(existing.read_bytes(), b"old-content")

    def test_entry_size_limit_is_enforced(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "source"
            root.mkdir()
            self._archive(root, {"create-database.sql": b"1234"})
            output = Path(tmp) / "output"
            with patch.object(upstream, "root", return_value=root), patch.object(
                upstream, "DATA_DIR", output
            ), patch.object(upstream, "MAX_UPSTREAM_ENTRY_BYTES", 3):
                with self.assertRaisesRegex(ValueError, "单文件"):
                    upstream._unpacked()
            self.assertFalse((output / "upstream_src" / "create-database.sql").exists())

    def test_file_count_limit_is_enforced(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "source"
            root.mkdir()
            self._archive(
                root,
                {
                    "one.sql": b"1",
                    "two.sql": b"2",
                    "three.sql": b"3",
                },
            )
            output = Path(tmp) / "output"
            with patch.object(upstream, "root", return_value=root), patch.object(
                upstream, "DATA_DIR", output
            ), patch.object(upstream, "MAX_UPSTREAM_FILES", 2):
                with self.assertRaisesRegex(ValueError, "文件数"):
                    upstream._unpacked()
            self.assertFalse((output / "upstream_src").exists())

    def test_total_size_limit_is_enforced(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "source"
            root.mkdir()
            self._archive(root, {"one.sql": b"12", "two.sql": b"34"})
            output = Path(tmp) / "output"
            with patch.object(upstream, "root", return_value=root), patch.object(
                upstream, "DATA_DIR", output
            ), patch.object(upstream, "MAX_UPSTREAM_TOTAL_BYTES", 3):
                with self.assertRaisesRegex(ValueError, "总量"):
                    upstream._unpacked()
            self.assertFalse((output / "upstream_src").exists())

    def test_unsafe_windows_filenames_are_rejected(self):
        for name in ("CON", "nul.txt", "bad?.sql", "bad:name.sql", "trailing. "):
            with self.subTest(name=name):
                with self.assertRaisesRegex(ValueError, "不安全文件名"):
                    upstream._archive_basename(name)

    def test_case_insensitive_duplicate_names_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "source"
            root.mkdir()
            self._archive(root, {"DATA.sql": b"one", "data.sql": b"two"})
            output = Path(tmp) / "output"
            with patch.object(upstream, "root", return_value=root), patch.object(
                upstream, "DATA_DIR", output
            ):
                with self.assertRaisesRegex(ValueError, "重复"):
                    upstream._unpacked()
            self.assertFalse((output / "upstream_src").exists())


if __name__ == "__main__":
    unittest.main()

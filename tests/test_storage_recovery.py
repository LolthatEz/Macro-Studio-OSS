import json
import os
import tempfile
import unittest

from macro_studio.storage import backup_path, load_json, save_json


class StorageRecoveryTests(unittest.TestCase):
    def test_save_json_writes_file(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = os.path.join(temp_dir, "data.json")
            save_json(path, {"x": 1})
            with open(path, "r", encoding="utf-8") as handle:
                self.assertEqual(json.load(handle)["x"], 1)

    def test_save_json_creates_backup_when_file_exists(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = os.path.join(temp_dir, "data.json")
            save_json(path, {"x": 1})
            save_json(path, {"x": 2})
            bak = backup_path(path)
            self.assertTrue(os.path.exists(bak))
            with open(bak, "r", encoding="utf-8") as handle:
                self.assertEqual(json.load(handle)["x"], 1)

    def test_load_json_returns_default_when_missing(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = os.path.join(temp_dir, "missing.json")
            value = load_json(path, {"default": True})
            self.assertEqual(value, {"default": True})

    def test_load_json_recovers_from_backup_on_decode_error(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = os.path.join(temp_dir, "data.json")
            bak = backup_path(path)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("{ not-json")
            with open(bak, "w", encoding="utf-8") as handle:
                json.dump({"ok": 1}, handle)

            value = load_json(path, {"default": True})
            self.assertEqual(value, {"ok": 1})
            with open(path, "r", encoding="utf-8") as handle:
                self.assertEqual(json.load(handle), {"ok": 1})

    def test_load_json_returns_default_when_backup_invalid(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = os.path.join(temp_dir, "data.json")
            bak = backup_path(path)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("{ bad")
            with open(bak, "w", encoding="utf-8") as handle:
                handle.write("{ also-bad")
            value = load_json(path, {"default": True})
            self.assertEqual(value, {"default": True})

    def test_save_json_can_disable_backup(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = os.path.join(temp_dir, "data.json")
            save_json(path, {"x": 1})
            save_json(path, {"x": 2}, create_backup=False)
            self.assertFalse(os.path.exists(backup_path(path)))


if __name__ == "__main__":
    unittest.main()


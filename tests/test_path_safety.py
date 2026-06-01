import os
import tempfile
import unittest

import macro_recorder as mr


class PathSafetyTests(unittest.TestCase):
    def test_macro_path_sanitizes_traversal_like_id(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            profile_paths = {"macros": os.path.join(temp_dir, "macros")}
            os.makedirs(profile_paths["macros"], exist_ok=True)
            path = mr.macro_path(profile_paths, "../../outside")
            self.assertTrue(path.startswith(os.path.abspath(profile_paths["macros"])))
            self.assertTrue(path.endswith("outside.json"))

    def test_macro_path_keeps_valid_id(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            profile_paths = {"macros": os.path.join(temp_dir, "macros")}
            os.makedirs(profile_paths["macros"], exist_ok=True)
            path = mr.macro_path(profile_paths, "daily_report_01")
            self.assertTrue(path.endswith("daily_report_01.json"))


if __name__ == "__main__":
    unittest.main()


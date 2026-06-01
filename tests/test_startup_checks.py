import unittest
from unittest import mock

from macro_studio.checks import resolve_tesseract_cmd, run_startup_checks


class StartupChecksTests(unittest.TestCase):
    def test_reports_missing_optional_modules(self):
        issues = run_startup_checks(None, None, tesseract_cmd="")
        self.assertEqual(len(issues), 2)

    @mock.patch("macro_studio.checks.resolve_tesseract_cmd", return_value="")
    def test_reports_missing_tesseract_binary(self, _resolve):
        class DummyPytesseract:
            pass

        issues = run_startup_checks(object(), DummyPytesseract(), tesseract_cmd="")
        self.assertTrue(any("Tesseract executable not found" in issue for issue in issues))

    def test_no_ocr_issue_when_binary_exists(self):
        class DummyPytesseract:
            pass

        issues = run_startup_checks(object(), DummyPytesseract(), tesseract_cmd="C:\\tesseract.exe")
        self.assertFalse(any("Tesseract executable not found" in issue for issue in issues))

    @mock.patch("macro_studio.checks.os.path.exists", return_value=True)
    @mock.patch("macro_studio.checks.shutil.which", return_value=None)
    def test_resolve_tesseract_cmd_finds_fallback_path(self, _which, _exists):
        path = resolve_tesseract_cmd()
        self.assertTrue(path.lower().endswith("tesseract.exe"))


if __name__ == "__main__":
    unittest.main()

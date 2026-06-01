import unittest

import macro_recorder as mr


class HotkeyUtilityTests(unittest.TestCase):
    def test_normalize_hotkey_string_adds_brackets_for_modifiers(self):
        self.assertEqual(mr.normalize_hotkey_string("ctrl+shift+s"), "<ctrl>+<shift>+s")

    def test_normalize_hotkey_string_keeps_existing_format(self):
        self.assertEqual(mr.normalize_hotkey_string("<f8>"), "<f8>")

    def test_hotkey_to_keys_parses_normalized(self):
        self.assertEqual(mr.hotkey_to_keys("<ctrl>+<alt>+k"), ["ctrl", "alt", "k"])

    def test_hotkey_to_keys_empty(self):
        self.assertEqual(mr.hotkey_to_keys(""), [])


if __name__ == "__main__":
    unittest.main()


import unittest

from macro_studio.schema import sanitize_macro, sanitize_macro_id, sanitize_step, validate_macro


class SchemaValidationTests(unittest.TestCase):
    def test_sanitize_macro_id_blocks_path_chars(self):
        self.assertEqual(sanitize_macro_id("../../evil"), "evil")

    def test_sanitize_macro_id_replaces_spaces_and_symbols(self):
        self.assertEqual(sanitize_macro_id("my macro:1"), "my_macro_1")

    def test_sanitize_macro_id_fallback_when_empty(self):
        self.assertEqual(sanitize_macro_id("   ", fallback="hello"), "hello")

    def test_sanitize_step_drops_unknown_type(self):
        self.assertIsNone(sanitize_step({"type": "unknown"}))

    def test_sanitize_step_normalizes_delay(self):
        step = sanitize_step({"type": "delay", "seconds": "2.5"})
        self.assertEqual(step["type"], "delay")
        self.assertAlmostEqual(step["seconds"], 2.5)

    def test_sanitize_step_clamps_image_confidence(self):
        step = sanitize_step({"type": "image_wait", "image": "a.png", "confidence": 3.2})
        self.assertEqual(step["confidence"], 1.0)

    def test_sanitize_macro_applies_defaults(self):
        macro = sanitize_macro({}, fallback_id="id1", fallback_name="name1")
        self.assertEqual(macro["id"], "id1")
        self.assertEqual(macro["name"], "name1")
        self.assertEqual(macro["schedule"]["type"], "none")
        self.assertEqual(macro["steps"], [])

    def test_sanitize_macro_filters_invalid_steps(self):
        raw = {
            "id": "abc",
            "name": "test",
            "steps": [{"type": "delay", "seconds": 1}, {"type": "oops"}, "bad"],
        }
        macro = sanitize_macro(raw, fallback_id="x", fallback_name="y")
        self.assertEqual(len(macro["steps"]), 1)
        self.assertEqual(macro["steps"][0]["type"], "delay")

    def test_sanitize_macro_normalizes_schedule_interval(self):
        raw = {"id": "abc", "schedule": {"type": "interval", "interval_minutes": "20"}}
        macro = sanitize_macro(raw, fallback_id="abc", fallback_name="A")
        self.assertEqual(macro["schedule"]["type"], "interval")
        self.assertEqual(macro["schedule"]["interval_minutes"], 20)

    def test_validate_macro_rejects_non_dict(self):
        errors = validate_macro([])
        self.assertTrue(errors)

    def test_validate_macro_rejects_unknown_step(self):
        errors = validate_macro({"id": "x", "steps": [{"type": "nope"}], "schedule": {"type": "none"}})
        self.assertTrue(any("unknown type" in e for e in errors))

    def test_validate_macro_rejects_invalid_schedule(self):
        errors = validate_macro({"id": "x", "steps": [], "schedule": {"type": "cron"}})
        self.assertTrue(any("invalid schedule type" in e for e in errors))

    def test_validate_macro_rejects_invalid_macro_id(self):
        errors = validate_macro({"id": "../../bad", "steps": [], "schedule": {"type": "none"}})
        self.assertTrue(any("invalid macro id" in e for e in errors))


if __name__ == "__main__":
    unittest.main()

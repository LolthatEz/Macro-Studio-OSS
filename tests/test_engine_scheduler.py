import time
import unittest

from macro_studio.engine import StepRegistry, run_scheduler_tick


class StepRegistryTests(unittest.TestCase):
    def test_execute_returns_unhandled_for_unknown(self):
        registry = StepRegistry()
        handled, result = registry.execute("missing")
        self.assertFalse(handled)
        self.assertIsNone(result)

    def test_execute_dispatches_handler(self):
        registry = StepRegistry()
        registry.register("delay", lambda **kwargs: kwargs["value"] + 1)
        handled, result = registry.execute("delay", value=3)
        self.assertTrue(handled)
        self.assertEqual(result, 4)


class SchedulerTests(unittest.TestCase):
    def test_interval_macro_runs_when_elapsed(self):
        macros = {"a": {"schedule": {"type": "interval", "interval_minutes": 1}}}
        state = {"a": {"last_run": 0}}
        now_epoch = 120
        due = run_scheduler_tick(["a"], macros, state, now_epoch=now_epoch, now_struct=time.localtime(now_epoch))
        self.assertEqual(due, ["a"])
        self.assertEqual(state["a"]["last_run"], now_epoch)

    def test_interval_macro_skips_when_not_elapsed(self):
        macros = {"a": {"schedule": {"type": "interval", "interval_minutes": 10}}}
        now_epoch = 1000
        state = {"a": {"last_run": now_epoch - 120}}
        due = run_scheduler_tick(["a"], macros, state, now_epoch=now_epoch, now_struct=time.localtime(now_epoch))
        self.assertEqual(due, [])

    def test_daily_macro_runs_once_per_day(self):
        now_struct = time.struct_time((2026, 2, 9, 9, 30, 0, 0, 0, -1))
        macros = {"a": {"schedule": {"type": "daily", "time": "09:30"}}}
        state = {"a": {}}
        due_first = run_scheduler_tick(["a"], macros, state, now_epoch=0, now_struct=now_struct)
        due_second = run_scheduler_tick(["a"], macros, state, now_epoch=0, now_struct=now_struct)
        self.assertEqual(due_first, ["a"])
        self.assertEqual(due_second, [])

    def test_daily_macro_skips_on_invalid_time(self):
        now_struct = time.struct_time((2026, 2, 9, 9, 30, 0, 0, 0, -1))
        macros = {"a": {"schedule": {"type": "daily", "time": "bad"}}}
        state = {"a": {}}
        due = run_scheduler_tick(["a"], macros, state, now_epoch=0, now_struct=now_struct)
        self.assertEqual(due, [])

    def test_scheduler_ignores_missing_macro_entries(self):
        due = run_scheduler_tick(["a"], {}, {}, now_epoch=100, now_struct=time.localtime(100))
        self.assertEqual(due, [])

    def test_scheduler_ignores_unknown_schedule_type(self):
        macros = {"a": {"schedule": {"type": "cron"}}}
        due = run_scheduler_tick(["a"], macros, {}, now_epoch=100, now_struct=time.localtime(100))
        self.assertEqual(due, [])


if __name__ == "__main__":
    unittest.main()


import threading
import time
import unittest
from unittest import mock

import macro_recorder as mr


class PlaybackHarness:
    _register_step_handlers = mr.MacroStudioApp._register_step_handlers
    _is_stop_requested = mr.MacroStudioApp._is_stop_requested
    _wait_or_stop = mr.MacroStudioApp._wait_or_stop
    _handle_step_fail = mr.MacroStudioApp._handle_step_fail
    _execute_step = mr.MacroStudioApp._execute_step
    _step_delay = mr.MacroStudioApp._step_delay
    _step_loop_begin = mr.MacroStudioApp._step_loop_begin
    _step_loop_end = mr.MacroStudioApp._step_loop_end
    _step_move = mr.MacroStudioApp._step_move
    _step_click = mr.MacroStudioApp._step_click
    _step_scroll = mr.MacroStudioApp._step_scroll
    _step_key = mr.MacroStudioApp._step_key
    _step_text = mr.MacroStudioApp._step_text
    _step_hotkey = mr.MacroStudioApp._step_hotkey
    _step_window_focus = mr.MacroStudioApp._step_window_focus
    _step_image_wait = mr.MacroStudioApp._step_image_wait
    _step_image_click = mr.MacroStudioApp._step_image_click
    _step_text_click = mr.MacroStudioApp._step_text_click
    _wait_for_image = mr.MacroStudioApp._wait_for_image

    def __init__(self):
        self.stop_playback_event = threading.Event()
        self.current_macro = {"steps": [{}, {}, {}, {}, {}]}
        self.logged = []
        self.step_registry = mr.StepRegistry()
        self._register_step_handlers()

    def log(self, message):
        self.logged.append(message)

    def resolve_asset_path(self, relative_path):
        return relative_path


class PlaybackLogicTests(unittest.TestCase):
    def test_wait_or_stop_times_out_when_not_stopped(self):
        app = PlaybackHarness()
        start = time.perf_counter()
        stopped = app._wait_or_stop(0.04, granularity=0.01)
        elapsed = time.perf_counter() - start
        self.assertFalse(stopped)
        self.assertGreaterEqual(elapsed, 0.03)
        self.assertLess(elapsed, 0.3)

    def test_wait_or_stop_returns_early_on_stop(self):
        app = PlaybackHarness()
        threading.Timer(0.05, app.stop_playback_event.set).start()
        start = time.perf_counter()
        stopped = app._wait_or_stop(2.0, granularity=0.02)
        elapsed = time.perf_counter() - start
        self.assertTrue(stopped)
        self.assertLess(elapsed, 0.5)

    def test_handle_step_fail_continue_keeps_running(self):
        app = PlaybackHarness()
        result = app._handle_step_fail({"on_fail": "continue"}, index=2)
        self.assertIsNone(result)
        self.assertFalse(app.stop_playback_event.is_set())

    def test_handle_step_fail_skip_clamps_to_step_count(self):
        app = PlaybackHarness()
        result = app._handle_step_fail({"on_fail": "skip", "skip": 10}, index=1)
        self.assertEqual(result, 5)
        self.assertFalse(app.stop_playback_event.is_set())

    def test_handle_step_fail_stop_sets_stop_event(self):
        app = PlaybackHarness()
        result = app._handle_step_fail({"on_fail": "stop"}, index=0)
        self.assertIsNone(result)
        self.assertTrue(app.stop_playback_event.is_set())

    def test_execute_step_loop_end_rewinds_until_remaining_exhausted(self):
        app = PlaybackHarness()
        steps = [{"type": "loop_end"}]
        loop_stack = [{"start": 4, "remaining": 2}]

        first = app._execute_step(steps, 0, speed=1.0, loop_stack=loop_stack)
        self.assertEqual(first, 5)
        self.assertEqual(loop_stack[-1]["remaining"], 1)

        second = app._execute_step(steps, 0, speed=1.0, loop_stack=loop_stack)
        self.assertIsNone(second)
        self.assertEqual(loop_stack, [])

    def test_execute_step_loop_end_without_begin_logs_issue(self):
        app = PlaybackHarness()
        result = app._execute_step([{"type": "loop_end"}], 0, speed=1.0, loop_stack=[])
        self.assertIsNone(result)
        self.assertIn("Loop end without begin.", app.logged)

    def test_wait_for_image_exits_immediately_when_stop_requested(self):
        app = PlaybackHarness()
        app.stop_playback_event.set()
        step = {"image": "dummy.png", "confidence": 0.9, "grayscale": False}
        with mock.patch.object(mr.os.path, "exists", return_value=True):
            with mock.patch.object(
                mr.pyautogui,
                "locateOnScreen",
                side_effect=AssertionError("locateOnScreen should not be called after stop"),
            ):
                result = app._wait_for_image(step, timeout=5.0)
        self.assertIsNone(result)

    def test_execute_step_delay_respects_stop_signal(self):
        app = PlaybackHarness()
        threading.Timer(0.05, app.stop_playback_event.set).start()
        start = time.perf_counter()
        app._execute_step([{"type": "delay", "seconds": 2.0}], 0, speed=1.0, loop_stack=[])
        elapsed = time.perf_counter() - start
        self.assertLess(elapsed, 0.5)


if __name__ == "__main__":
    unittest.main()

# coding: utf-8

import unittest
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


CAPSULE_PATH = (
    Path(__file__).resolve().parents[1] / "util" / "client" / "ui" / "capsule.py"
)
spec = spec_from_file_location("capsule_under_test", CAPSULE_PATH)
capsule_module = module_from_spec(spec)
assert spec is not None and spec.loader is not None
spec.loader.exec_module(capsule_module)
CapsuleOverlay = capsule_module.CapsuleOverlay


class FakeWindow:
    def __init__(self):
        self.next_id = 0
        self.scheduled = []
        self.cancelled = []
        self.destroyed = False
        self.alpha = None

    def state(self):
        return "normal"

    def attributes(self, name, value):
        if name == "-alpha":
            self.alpha = value

    def after(self, delay, callback):
        self.next_id += 1
        timer_id = f"timer-{self.next_id}"
        self.scheduled.append((timer_id, delay, callback))
        return timer_id

    def after_cancel(self, timer_id):
        self.cancelled.append(timer_id)

    def destroy(self):
        self.destroyed = True


class CapsuleOverlayTimerTest(unittest.TestCase):
    def setUp(self):
        self.overlay = CapsuleOverlay()
        self.window = FakeWindow()
        self.overlay._window = self.window
        self.overlay._canvas = object()
        self.overlay._draw = lambda: None

    def test_recording_cancels_complete_auto_hide_timer(self):
        self.overlay._show_complete_impl()
        complete_timer_id = self.window.scheduled[-1][0]

        self.overlay._show_recording_impl()

        self.assertIn(complete_timer_id, self.window.cancelled)

    def test_recording_cancels_disconnected_auto_hide_timer(self):
        self.overlay._show_not_connected_impl()
        disconnected_timer_id = self.window.scheduled[-1][0]

        self.overlay._show_recording_impl()

        self.assertIn(disconnected_timer_id, self.window.cancelled)

    def test_recording_cancels_active_fade_and_restores_alpha(self):
        self.overlay.hide_with_fade()
        fade_timer_id = self.window.scheduled[-1][0]
        self.window.alpha = 0.5

        self.overlay._show_recording_impl()

        self.assertIn(fade_timer_id, self.window.cancelled)
        self.assertEqual(0.95, self.window.alpha)


if __name__ == "__main__":
    unittest.main()

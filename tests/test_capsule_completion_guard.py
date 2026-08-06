# coding: utf-8

import unittest
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


GUARD_PATH = (
    Path(__file__).resolve().parents[1] / "util" / "client" / "output" / "capsule_guard.py"
)
spec = spec_from_file_location("capsule_guard_under_test", GUARD_PATH)
capsule_guard_module = module_from_spec(spec)
assert spec is not None and spec.loader is not None
spec.loader.exec_module(capsule_guard_module)
should_show_capsule_complete = capsule_guard_module.should_show_capsule_complete


class CapsuleCompletionGuardTest(unittest.TestCase):
    def test_rejects_stale_mic_result_after_new_recording_started(self):
        message = {
            "source": "mic",
            "time_start": 100.0,
        }

        self.assertFalse(
            should_show_capsule_complete(
                message,
                latest_recording_start_time=120.0,
            )
        )

    def test_allows_latest_mic_result(self):
        message = {
            "source": "mic",
            "time_start": 120.0,
        }

        self.assertTrue(
            should_show_capsule_complete(
                message,
                latest_recording_start_time=120.0,
            )
        )

    def test_keeps_non_mic_results_unchanged(self):
        message = {
            "source": "file",
            "time_start": 100.0,
        }

        self.assertTrue(
            should_show_capsule_complete(
                message,
                latest_recording_start_time=120.0,
            )
        )


if __name__ == "__main__":
    unittest.main()

# coding: utf-8

import unittest
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


AUDIO_PATH = (
    Path(__file__).resolve().parents[1] / "util" / "client" / "ui" / "capsule_audio.py"
)
spec = spec_from_file_location("capsule_audio_under_test", AUDIO_PATH)
capsule_audio_module = module_from_spec(spec)
assert spec is not None and spec.loader is not None
spec.loader.exec_module(capsule_audio_module)
AudioBarController = capsule_audio_module.AudioBarController


class AudioBarControllerTest(unittest.TestCase):
    def test_speech_level_raises_bars_quickly(self):
        controller = AudioBarController()
        controller.set_rms(0.08)

        heights = []
        for _ in range(6):
            heights = controller.update()

        self.assertGreater(max(heights), 18.0)
        self.assertGreater(max(heights) - min(heights), 8.0)

    def test_silence_decays_close_to_baseline(self):
        controller = AudioBarController()
        controller.set_rms(0.08)
        for _ in range(10):
            controller.update()

        controller.set_rms(0.0)
        heights = []
        for _ in range(16):
            heights = controller.update()

        self.assertLess(max(heights), 5.0)

    def test_wave_shape_changes_between_frames(self):
        controller = AudioBarController()
        controller.set_rms(0.08)

        first = controller.update()
        second = controller.update()

        total_delta = sum(abs(a - b) for a, b in zip(first, second))
        self.assertGreater(total_delta, 4.0)

    def test_segment_levels_drive_individual_bars(self):
        controller = AudioBarController()
        levels = [0.0] * controller.BAR_COUNT
        levels[4] = 1.0
        levels[5] = 0.8

        controller.set_levels(levels)
        for _ in range(4):
            heights = controller.update()

        self.assertGreater(heights[4], heights[0] + 10.0)
        self.assertGreater(heights[5], heights[15] + 8.0)


if __name__ == "__main__":
    unittest.main()

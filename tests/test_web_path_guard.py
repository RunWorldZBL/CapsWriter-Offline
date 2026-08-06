# coding: utf-8
"""PathGuard 白名单校验测试"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'core' / 'client' / 'web'))

import path_guard  # noqa: E402


class PathGuardTest(unittest.TestCase):
    def setUp(self):
        self.guard = path_guard.PathGuard(ROOT)

    def check(self, rel):
        result = self.guard.validate(rel)
        return result[0] if result else None

    def test_valid_paths(self):
        self.assertEqual(self.check('LLM/default.py'), 'role')
        self.assertEqual(self.check('LLM/大助理.py'), 'role')
        self.assertEqual(self.check('hot.txt'), 'hotword')
        self.assertEqual(self.check('hot-server.txt'), 'hotword')
        self.assertEqual(self.check('2026/08/05.md'), 'archive_md')
        self.assertEqual(self.check('2026/08/05-默认.md'), 'archive_md')
        self.assertEqual(self.check('2026/08/assets/a.mp3'), 'audio')
        self.assertEqual(self.check('2026/08/assets/a.WAV'), 'audio')
        self.assertEqual(self.check('logs/client_latest.log'), 'log')

    def test_backslash_normalized(self):
        self.assertEqual(self.check('LLM\\default.py'), 'role')

    def test_reject_traversal(self):
        self.assertIsNone(self.check('../config_client.py'))
        self.assertIsNone(self.check('LLM/../hot.txt'))
        self.assertIsNone(self.check('2026/../../config_client.py'))

    def test_reject_outside_whitelist(self):
        self.assertIsNone(self.check('config_client.py'))
        self.assertIsNone(self.check('core/client/app.py'))
        self.assertIsNone(self.check('2026/08/05.txt'))
        self.assertIsNone(self.check('logs/x.txt'))
        self.assertIsNone(self.check('1970/01/x.md '))  # 尾随空格

    def test_reject_dunder(self):
        self.assertIsNone(self.check('LLM/__init__.py'))

    def test_reject_absolute(self):
        self.assertIsNone(self.check('C:/Windows/win.ini'))
        self.assertIsNone(self.check('/etc/passwd'))

    def test_reject_empty(self):
        self.assertIsNone(self.check(''))
        self.assertIsNone(self.check(None))

    def test_resolved_path_inside_base(self):
        result = self.guard.validate('hot.txt')
        self.assertIsNotNone(result)
        _, abs_path = result
        self.assertIn(self.guard.base_dir, abs_path.resolve().parents)


if __name__ == '__main__':
    unittest.main()

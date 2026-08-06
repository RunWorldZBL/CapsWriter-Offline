# coding: utf-8
"""ApiHandlers 文件端点测试（清单/读/写）"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'core' / 'client' / 'web'))

import api_handlers  # noqa: E402


def make_base(tmp: Path):
    (tmp / 'LLM').mkdir(parents=True)
    (tmp / 'LLM' / '__init__.py').write_text('# pkg', encoding='utf-8')
    (tmp / 'LLM' / 'default.py').write_text('name = ""\n', encoding='utf-8')
    (tmp / 'hot.txt').write_text('甲方的\n热词二\n', encoding='utf-8')
    (tmp / 'hot-rule.txt').write_text('规则\n', encoding='utf-8')
    (tmp / 'hot-server.txt').write_text('服务端\n', encoding='utf-8')
    (tmp / 'hot-rectify.txt').write_text('遗留\n', encoding='utf-8')


class ApiFilesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        make_base(self.base)
        self.api = api_handlers.ApiHandlers(base_dir=self.base, app=None, port=0)

    def tearDown(self):
        self.tmp.cleanup()

    def test_list_files_kinds_and_reload(self):
        files = self.api.list_files()['files']
        by_name = {f['name']: f for f in files}
        self.assertNotIn('__init__.py', by_name)
        self.assertEqual(by_name['default.py']['kind'], 'role')
        self.assertEqual(by_name['default.py']['reload'], 'hot')
        self.assertEqual(by_name['hot.txt']['reload'], 'hot')
        self.assertEqual(by_name['hot-rule.txt']['reload'], 'hot')
        self.assertEqual(by_name['hot-server.txt']['reload'], 'restart-server')
        self.assertEqual(by_name['hot-rectify.txt']['reload'], 'none')

    def test_read_file(self):
        data = self.api.read_file('hot.txt')
        self.assertIn('热词二', data['content'])

    def test_read_forbidden(self):
        with self.assertRaises(api_handlers.ApiError) as ctx:
            self.api.read_file('../config_client.py')
        self.assertEqual(ctx.exception.status, 403)

    def test_read_missing(self):
        with self.assertRaises(api_handlers.ApiError) as ctx:
            self.api.read_file('hot-nothing.txt')
        self.assertEqual(ctx.exception.status, 404)

    def test_write_roundtrip(self):
        result = self.api.write_file('hot.txt', '新热词\n')
        self.assertTrue(result['ok'])
        self.assertEqual(result['reload'], 'hot')
        self.assertEqual((self.base / 'hot.txt').read_text(encoding='utf-8'), '新热词\n')

    def test_write_forbidden(self):
        with self.assertRaises(api_handlers.ApiError) as ctx:
            self.api.write_file('../evil.py', 'x')
        self.assertEqual(ctx.exception.status, 403)

    def test_write_wrong_kind_forbidden(self):
        (self.base / '2026' / '02').mkdir(parents=True)
        (self.base / '2026' / '02' / 'x.md').write_text('x', encoding='utf-8')
        with self.assertRaises(api_handlers.ApiError) as ctx:
            self.api.write_file('2026/02/x.md', 'x')
        self.assertEqual(ctx.exception.status, 403)

    def test_write_atomic_failure_keeps_original(self):
        original = (self.base / 'hot.txt').read_text(encoding='utf-8')
        with mock.patch.object(api_handlers.os, 'replace', side_effect=OSError('disk full')):
            with self.assertRaises(api_handlers.ApiError) as ctx:
                self.api.write_file('hot.txt', '坏内容')
        self.assertEqual(ctx.exception.status, 500)
        self.assertEqual((self.base / 'hot.txt').read_text(encoding='utf-8'), original)
        self.assertFalse((self.base / 'hot.txt.webtmp').exists())


if __name__ == '__main__':
    unittest.main()

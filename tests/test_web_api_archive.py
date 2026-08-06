# coding: utf-8
"""ApiHandlers 归档/音频/日志/状态端点测试"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'core' / 'client' / 'web'))

import api_handlers  # noqa: E402


def make_base(tmp: Path):
    arch = tmp / '2026' / '08'
    (arch / 'assets').mkdir(parents=True)
    (arch / '05.md').write_text('[11:00:00](assets/a.mp3) 日记内容\n', encoding='utf-8')
    (arch / '05-默认.md').write_text('# LLM 对话记录\n', encoding='utf-8')
    (arch / 'assets' / 'a.mp3').write_bytes(b'ID3fake')
    logs = tmp / 'logs'
    logs.mkdir()
    (logs / 'client_latest.log').write_text('\n'.join(f'line{i}' for i in range(20)), encoding='utf-8')
    (tmp / 'hot.txt').write_text('词一\n\n词二\n', encoding='utf-8')
    (tmp / '1970' / '01').mkdir(parents=True)  # 时钟异常遗留目录
    (tmp / '1970' / '01' / '01.md').write_text('x', encoding='utf-8')


class ApiArchiveTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        make_base(self.base)
        self.api = api_handlers.ApiHandlers(base_dir=self.base, app=None, port=1234)

    def tearDown(self):
        self.tmp.cleanup()

    def test_list_archives_tree(self):
        years = self.api.list_archives()['archives']
        self.assertEqual(years[0]['year'], '2026')  # 新年份在前
        files = years[0]['months'][0]['files']
        by_name = {f['name']: f for f in files}
        self.assertEqual(by_name['05.md']['kind'], 'diary')
        self.assertEqual(by_name['05-默认.md']['kind'], 'llm')

    def test_read_archive(self):
        data = self.api.read_archive('2026/08/05.md')
        self.assertIn('日记内容', data['content'])

    def test_read_archive_forbidden(self):
        with self.assertRaises(api_handlers.ApiError) as ctx:
            self.api.read_archive('hot.txt')
        self.assertEqual(ctx.exception.status, 403)

    def test_audio_path(self):
        p = self.api.get_audio_path('2026/08/assets/a.mp3')
        self.assertEqual(p.read_bytes(), b'ID3fake')

    def test_audio_missing(self):
        with self.assertRaises(api_handlers.ApiError) as ctx:
            self.api.get_audio_path('2026/08/assets/no.mp3')
        self.assertEqual(ctx.exception.status, 404)

    def test_tail_log(self):
        lines = self.api.tail_log(5)['lines']
        self.assertEqual(lines, ['line15', 'line16', 'line17', 'line18', 'line19'])

    def test_tail_log_missing(self):
        (self.base / 'logs' / 'client_latest.log').unlink()
        self.assertEqual(self.api.tail_log(5)['lines'], [])

    def test_status_without_app(self):
        s = self.api.status()
        self.assertEqual(s['roles'], [])
        self.assertEqual(s['hotword_count'], 2)
        self.assertEqual(s['port'], 1234)
        self.assertIn('llm_enabled', s)
        self.assertIn('version', s)

    def test_status_with_fake_app(self):
        class RC:
            name = '翻译'
            provider = 'deepseek'
            model = 'deepseek-v4-flash'
            enabled = True

        class LLM:
            roles = {'翻译': RC()}

        class App:
            llm = LLM()

        api = api_handlers.ApiHandlers(base_dir=self.base, app=App(), port=0)
        roles = api.status()['roles']
        self.assertEqual(roles[0]['name'], '翻译')
        self.assertEqual(roles[0]['model'], 'deepseek-v4-flash')


if __name__ == '__main__':
    unittest.main()

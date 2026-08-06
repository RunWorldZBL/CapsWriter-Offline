# coding: utf-8
"""WebServer HTTP 集成测试"""
import http.client
import json
import socket
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'core' / 'client' / 'web'))

import web_server  # noqa: E402


def make_base(tmp: Path):
    (tmp / 'LLM').mkdir(parents=True)
    (tmp / 'LLM' / 'default.py').write_text('name = ""\n', encoding='utf-8')
    (tmp / 'hot.txt').write_text('热词\n', encoding='utf-8')
    arch = tmp / '2026' / '08'
    (arch / 'assets').mkdir(parents=True)
    (arch / '05.md').write_text('[11:00:00](assets/a.mp3) 日记\n', encoding='utf-8')
    (arch / 'assets' / 'a.mp3').write_bytes(b'ID3fake')


class WebServerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        make_base(self.base)
        self.server = web_server.WebServer(app=None, port=0, base_dir=self.base)
        self.server.start()
        assert self.server.httpd is not None, '服务未能启动'

    def tearDown(self):
        self.server.stop()
        self.tmp.cleanup()

    def get(self, path):
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        conn.request('GET', path)
        resp = conn.getresponse()
        body = resp.read()
        conn.close()
        return resp.status, body

    def put(self, path, payload):
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        conn.request('PUT', path, body=json.dumps(payload).encode('utf-8'),
                     headers={'Content-Type': 'application/json'})
        resp = conn.getresponse()
        body = resp.read()
        conn.close()
        return resp.status, body

    def test_api_files(self):
        status, body = self.get('/api/files')
        self.assertEqual(status, 200)
        names = [f['name'] for f in json.loads(body)['files']]
        self.assertIn('default.py', names)

    def test_api_file_forbidden(self):
        status, body = self.get('/api/file?path=../config_client.py')
        self.assertEqual(status, 403)
        self.assertIn('error', json.loads(body))

    def test_api_put_roundtrip(self):
        status, body = self.put('/api/file', {'path': 'hot.txt', 'content': '写入测试\n'})
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body)['ok'])
        self.assertEqual((self.base / 'hot.txt').read_text(encoding='utf-8'), '写入测试\n')

    def test_api_archive_and_audio(self):
        status, body = self.get('/api/archive?path=2026/08/05.md')
        self.assertEqual(status, 200)
        self.assertIn('日记', json.loads(body)['content'])
        status, body = self.get('/api/audio?path=2026/08/assets/a.mp3')
        self.assertEqual(status, 200)
        self.assertEqual(body, b'ID3fake')

    def test_static_missing_returns_404(self):
        original = web_server.STATIC_DIR
        web_server.STATIC_DIR = self.base / 'no_such_static'  # 模拟产物缺失
        try:
            status, _ = self.get('/')
        finally:
            web_server.STATIC_DIR = original
        self.assertEqual(status, 404)

    def test_api_status(self):
        status, body = self.get('/api/status')
        self.assertEqual(status, 200)
        self.assertIn('llm_enabled', json.loads(body))

    def test_wait_ready(self):
        self.assertTrue(self.server.wait_ready(timeout=2))

    def test_port_occupied_fails_gracefully(self):
        sock = socket.socket()
        sock.bind(('127.0.0.1', 0))
        sock.listen(1)
        port = sock.getsockname()[1]
        try:
            s2 = web_server.WebServer(app=None, port=port, base_dir=self.base)
            s2.start()  # 不应抛异常
            self.assertIsNone(s2.httpd)
        finally:
            sock.close()


if __name__ == '__main__':
    unittest.main()

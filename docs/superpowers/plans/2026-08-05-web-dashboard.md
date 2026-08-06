# 本地 Web 控制面板实现计划

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在客户端进程内新增一个本地 Web 控制面板（历史记录浏览 + LLM 角色/热词在线编辑 + 状态与日志查看），启动麦克风模式时自动打开浏览器。

**Architecture:** 后端为标准库 `ThreadingHTTPServer` 独立线程（零新增依赖），只做"文件系统 ↔ JSON"转换；前端为 React 18 + Vite + Ant Design 5，构建产物输出到 `core/client/web/static/` 由同一 HTTP 服务托管。配置写回依赖现有 watchdog 热重载。

**Tech Stack:** Python 3.12 标准库（http.server）/ React 18 + Vite 5 + antd 5 + @uiw/react-codemirror + react-markdown / pytest（unittest 风格）

**Spec:** `docs/superpowers/specs/2026-08-05-web-dashboard-design.md`

**重要约定（本仓库特性）：**
- 当前目录**不是 git 仓库**，所有"Commit"步骤替换为"运行相关测试确认通过"后直接继续。
- 测试用 `python -m pytest tests/<file> -v` 从项目根运行；web 模块通过 `sys.path.insert` 按顶层模块加载（避免触发 `core/client/__init__.py` 的重依赖链），因此 web 模块内部的相互 import 必须用 `try/except ImportError` 双写兼容。
- 端口：生产 6019；测试一律用 0（随机空闲端口）。
- 服务只绑定 `127.0.0.1`。

---

## Chunk 1: 后端（path_guard / api_handlers / web_server + 测试）

### Task 1: path_guard 路径白名单模块

**Files:**
- Create: `core/client/web/__init__.py`
- Create: `core/client/web/path_guard.py`
- Test: `tests/test_web_path_guard.py`

- [ ] **Step 1: 写失败的测试**

创建 `tests/test_web_path_guard.py`：

```python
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
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_web_path_guard.py -v`
Expected: FAIL（`ModuleNotFoundError: No module named 'path_guard'`）

- [ ] **Step 3: 实现 path_guard**

创建 `core/client/web/__init__.py`：

```python
# coding: utf-8
"""本地 Web 控制面板模块"""
from core.logger import get_logger

logger = get_logger('client')

from .web_server import WebServer  # noqa: E402

__all__ = ['WebServer']
```

创建 `core/client/web/path_guard.py`：

```python
# coding: utf-8
"""
路径白名单校验（防目录穿越）

只允许访问：
- LLM/ 下的 .py 角色文件（排除 __ 开头的 dunder 文件）
- 项目根目录的 hot*.txt 热词文件
- 年份归档目录（YYYY/MM/）下的 .md 与 assets/ 音频
- logs/ 下的 .log
"""
import re
from pathlib import Path

ROLE_RE = re.compile(r'^LLM/(?!__)[^/\\]+\.py$')
HOTWORD_RE = re.compile(r'^hot[^/\\]*\.txt$')
ARCHIVE_MD_RE = re.compile(r'^\d{4}/\d{2}/[^/\\]+\.md$')
AUDIO_RE = re.compile(r'^\d{4}/\d{2}/assets/[^/\\]+\.(?:mp3|wav)$', re.IGNORECASE)
LOG_RE = re.compile(r'^logs/[^/\\]+\.log$')

_KIND_PATTERNS = [
    ('role', ROLE_RE),
    ('hotword', HOTWORD_RE),
    ('archive_md', ARCHIVE_MD_RE),
    ('audio', AUDIO_RE),
    ('log', LOG_RE),
]


class PathGuard:
    """相对路径白名单校验器"""

    def __init__(self, base_dir):
        self.base_dir = Path(base_dir).resolve()

    def validate(self, rel_path):
        """校验相对路径，返回 (kind, 绝对路径 Path)；不合法返回 None"""
        if not rel_path:
            return None
        rel = str(rel_path).replace('\\', '/').lstrip('/')
        # 拒绝目录穿越与盘符绝对路径
        if '..' in rel.split('/') or re.match(r'^[a-zA-Z]:', rel):
            return None
        kind = next((k for k, p in _KIND_PATTERNS if p.match(rel)), None)
        if kind is None:
            return None
        abs_path = (self.base_dir / rel).resolve()
        # 双保险：解析后必须仍在项目根内
        if self.base_dir not in abs_path.parents:
            return None
        return kind, abs_path
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_web_path_guard.py -v`
Expected: 8 passed

### Task 2: api_handlers 文件端点（清单/读/原子写）

**Files:**
- Create: `core/client/web/api_handlers.py`
- Test: `tests/test_web_api_files.py`

- [ ] **Step 1: 写失败的测试**

创建 `tests/test_web_api_files.py`：

```python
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
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_web_api_files.py -v`
Expected: FAIL（`ModuleNotFoundError: No module named 'api_handlers'`）

- [ ] **Step 3: 实现 api_handlers（文件端点部分）**

创建 `core/client/web/api_handlers.py`：

```python
# coding: utf-8
"""
Web API 端点实现：文件系统 ↔ JSON

只做数据转换，不涉及 HTTP 细节（由 web_server 调用）。
所有 path 参数先过 PathGuard 白名单。
"""
import os
import re
from pathlib import Path

from config_client import ClientConfig as Config, BASE_DIR, __version__

try:
    from .path_guard import PathGuard
except ImportError:  # 测试时按顶层模块加载
    from path_guard import PathGuard

# 各热词文件的生效方式（与设计文档 §2 一致）
HOT_RELOAD_HOTWORDS = {'hot.txt', 'hot-rule.txt'}
RESTART_SERVER_HOTWORDS = {'hot-server.txt'}

_YEAR_RE = re.compile(r'^\d{4}$')
_MONTH_RE = re.compile(r'^\d{2}$')


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


def _reload_kind(kind, name):
    if kind == 'role':
        return 'hot'
    if name in HOT_RELOAD_HOTWORDS:
        return 'hot'
    if name in RESTART_SERVER_HOTWORDS:
        return 'restart-server'
    return 'none'


class ApiHandlers:
    def __init__(self, base_dir=None, app=None, port=6019):
        self.guard = PathGuard(base_dir or BASE_DIR)
        self.app = app
        self.port = port

    def _require(self, rel_path, kinds):
        """校验路径并确保存在，返回 (kind, abs_path)"""
        result = self.guard.validate(rel_path)
        if result is None:
            raise ApiError(403, f'路径不在白名单: {rel_path}')
        kind, abs_path = result
        if kind not in kinds:
            raise ApiError(403, f'该路径类型不允许此操作: {rel_path}')
        if not abs_path.exists():
            raise ApiError(404, f'文件不存在: {rel_path}')
        return kind, abs_path

    # ---- 可编辑文件 ----

    def list_files(self):
        base = self.guard.base_dir
        items = []
        llm_dir = base / 'LLM'
        if llm_dir.is_dir():
            for p in sorted(llm_dir.glob('*.py')):
                if p.name.startswith('__'):
                    continue
                st = p.stat()
                items.append({'name': p.name, 'path': f'LLM/{p.name}', 'kind': 'role',
                              'reload': 'hot', 'size': st.st_size, 'mtime': st.st_mtime})
        for p in sorted(base.glob('hot*.txt')):
            st = p.stat()
            items.append({'name': p.name, 'path': p.name, 'kind': 'hotword',
                          'reload': _reload_kind('hotword', p.name),
                          'size': st.st_size, 'mtime': st.st_mtime})
        return {'files': items}

    def read_file(self, rel_path):
        _, abs_path = self._require(rel_path, {'role', 'hotword'})
        return {'path': rel_path, 'content': abs_path.read_text(encoding='utf-8')}

    def write_file(self, rel_path, content):
        kind, target = self._require(rel_path, {'role', 'hotword'})
        tmp = target.with_name(target.name + '.webtmp')
        try:
            tmp.write_text(content, encoding='utf-8')
            os.replace(tmp, target)
        except OSError as e:
            tmp.unlink(missing_ok=True)
            raise ApiError(500, f'写入失败: {e}')
        return {'ok': True, 'reload': _reload_kind(kind, target.name)}
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_web_api_files.py -v`
Expected: 7 passed

### Task 3: api_handlers 归档/音频/日志/状态端点

**Files:**
- Modify: `core/client/web/api_handlers.py`（追加方法）
- Test: `tests/test_web_api_archive.py`

- [ ] **Step 1: 写失败的测试**

创建 `tests/test_web_api_archive.py`：

```python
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
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_web_api_archive.py -v`
Expected: FAIL（`AttributeError: 'ApiHandlers' object has no attribute 'list_archives'`）

- [ ] **Step 3: 追加实现**

在 `core/client/web/api_handlers.py` 的 `ApiHandlers` 类中（`write_file` 之后）追加：

```python
    # ---- 历史归档 ----

    def list_archives(self):
        base = self.guard.base_dir
        years = []
        year_dirs = [d for d in base.iterdir() if d.is_dir() and _YEAR_RE.match(d.name)]
        for y in sorted(year_dirs, key=lambda d: d.name, reverse=True):
            months = []
            month_dirs = [d for d in y.iterdir() if d.is_dir() and _MONTH_RE.match(d.name)]
            for m in sorted(month_dirs, key=lambda d: d.name, reverse=True):
                files = [
                    {'name': f.name, 'path': f'{y.name}/{m.name}/{f.name}',
                     'kind': 'llm' if '-' in f.stem else 'diary',
                     'size': f.stat().st_size}
                    for f in sorted(m.glob('*.md'), key=lambda x: x.name, reverse=True)
                ]
                if files:
                    months.append({'month': m.name, 'files': files})
            if months:
                years.append({'year': y.name, 'months': months})
        return {'archives': years}

    def read_archive(self, rel_path):
        _, abs_path = self._require(rel_path, {'archive_md'})
        return {'path': rel_path, 'content': abs_path.read_text(encoding='utf-8')}

    def get_audio_path(self, rel_path):
        _, abs_path = self._require(rel_path, {'audio'})
        return abs_path

    # ---- 日志 ----

    def tail_log(self, tail=500):
        target = self.guard.base_dir / 'logs' / 'client_latest.log'
        if not target.exists():
            return {'lines': []}
        with open(target, 'rb') as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - 256 * 1024))
            text = f.read().decode('utf-8', errors='replace')
        return {'lines': text.splitlines()[-int(tail):]}

    # ---- 状态 ----

    def status(self):
        roles = []
        llm = getattr(self.app, 'llm', None) if self.app else None
        if llm is not None:
            for rc in llm.roles.values():  # 读快照，容忍热重载瞬间的不一致
                roles.append({'name': rc.name or '默认', 'provider': rc.provider,
                              'model': rc.model, 'enabled': rc.enabled})
        hot_file = self.guard.base_dir / 'hot.txt'
        hotword_count = 0
        if hot_file.exists():
            hotword_count = sum(
                1 for line in hot_file.read_text(encoding='utf-8').splitlines() if line.strip())
        return {'version': __version__, 'llm_enabled': Config.llm_enabled,
                'roles': roles, 'hotword_count': hotword_count, 'port': self.port}
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_web_api_archive.py -v`
Expected: 9 passed

- [ ] **Step 5: 回归全部 web 测试**

Run: `python -m pytest tests/test_web_path_guard.py tests/test_web_api_files.py tests/test_web_api_archive.py -v`
Expected: 24 passed

### Task 4: web_server HTTP 服务

**Files:**
- Create: `core/client/web/web_server.py`
- Test: `tests/test_web_server.py`

- [ ] **Step 1: 写失败的测试**

创建 `tests/test_web_server.py`：

```python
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
        status, _ = self.get('/')
        self.assertEqual(status, 404)  # 测试环境无 static/index.html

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
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_web_server.py -v`
Expected: FAIL（`ModuleNotFoundError: No module named 'web_server'`）

- [ ] **Step 3: 实现 web_server**

创建 `core/client/web/web_server.py`：

```python
# coding: utf-8
"""
本地 Web 控制面板 HTTP 服务

标准库 ThreadingHTTPServer，独立线程运行，与 asyncio 主循环隔离。
只监听 127.0.0.1。任何启动失败只记日志，不影响听写主流程。
"""
import json
import mimetypes
import socket
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

try:
    from .api_handlers import ApiHandlers, ApiError
except ImportError:  # 测试时按顶层模块加载
    from api_handlers import ApiHandlers, ApiError

try:
    from core.logger import get_logger
    logger = get_logger('client')
except Exception:  # 测试环境 core 包不可用时兜底
    import logging
    logger = logging.getLogger('web')

STATIC_DIR = Path(__file__).resolve().parent / 'static'


class _Handler(BaseHTTPRequestHandler):
    server_version = 'CapsWriterWeb/1.0'
    protocol_version = 'HTTP/1.1'

    # ---- 工具 ----

    def log_message(self, fmt, *args):
        logger.debug('web: ' + (fmt % args))

    def _json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _error(self, status, message):
        self._json({'error': message}, status)

    # ---- 路由 ----

    def do_GET(self):
        parsed = urlparse(self.path)
        path, qs = parsed.path, parse_qs(parsed.query)
        api = self.server.api
        try:
            if path == '/api/status':
                return self._json(api.status())
            if path == '/api/files':
                return self._json(api.list_files())
            if path == '/api/file':
                return self._json(api.read_file(qs.get('path', [''])[0]))
            if path == '/api/archives':
                return self._json(api.list_archives())
            if path == '/api/archive':
                return self._json(api.read_archive(qs.get('path', [''])[0]))
            if path == '/api/logs':
                return self._json(api.tail_log(int(qs.get('tail', ['500'])[0])))
            if path == '/api/audio':
                return self._audio(api.get_audio_path(qs.get('path', [''])[0]))
            return self._static(path)
        except ApiError as e:
            return self._error(e.status, e.message)
        except Exception as e:
            logger.exception('web 请求处理异常')
            return self._error(500, str(e))

    def do_PUT(self):
        if urlparse(self.path).path != '/api/file':
            return self._error(404, 'not found')
        try:
            length = int(self.headers.get('Content-Length', 0))
            body = json.loads(self.rfile.read(length).decode('utf-8'))
            result = self.server.api.write_file(body.get('path', ''), body.get('content', ''))
            return self._json(result)
        except ApiError as e:
            return self._error(e.status, e.message)
        except (ValueError, json.JSONDecodeError) as e:
            return self._error(400, f'请求格式错误: {e}')
        except Exception as e:
            logger.exception('web 写文件异常')
            return self._error(500, str(e))

    # ---- 静态文件与音频 ----

    def _send_bytes(self, data, ctype, status=200):
        self.send_response(status)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _static(self, url_path):
        rel = url_path.lstrip('/') or 'index.html'
        target = (STATIC_DIR / rel).resolve()
        if target != STATIC_DIR and STATIC_DIR not in target.parents:
            return self._error(403, 'forbidden')
        if target.is_dir():
            target = target / 'index.html'
        if not target.exists():
            return self._error(404, 'not found')
        ctype = mimetypes.guess_type(str(target))[0] or 'application/octet-stream'
        self._send_bytes(target.read_bytes(), ctype)

    def _audio(self, abs_path):
        ctype = 'audio/mpeg' if abs_path.suffix.lower() == '.mp3' else 'audio/wav'
        self._send_bytes(abs_path.read_bytes(), ctype)


class WebServer:
    """本地 Web 控制面板（独立线程）"""

    def __init__(self, app=None, port=6019, base_dir=None):
        self.app = app
        self.port = port
        self.api = ApiHandlers(base_dir=base_dir, app=app, port=port)
        self.httpd = None
        self.thread = None

    @property
    def server_port(self):
        return self.httpd.server_address[1] if self.httpd else self.port

    @property
    def url(self):
        return f'http://127.0.0.1:{self.server_port}'

    def start(self):
        """启动服务；端口占用等失败只记日志，不抛异常"""
        if self.httpd:
            return
        try:
            self.httpd = ThreadingHTTPServer(('127.0.0.1', self.port), _Handler)
            self.httpd.api = self.api
            self.httpd.daemon_threads = True
        except OSError as e:
            logger.warning(f'Web 控制面板启动失败（端口 {self.port}）: {e}')
            self.httpd = None
            return
        self.api.port = self.server_port
        self.thread = threading.Thread(
            target=self.httpd.serve_forever, name='web-panel', daemon=True)
        self.thread.start()
        logger.info(f'Web 控制面板: {self.url}')

    def stop(self):
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None

    def wait_ready(self, timeout=5.0):
        """轮询端口直至就绪"""
        deadline = time.time() + timeout
        while time.time() < deadline:
            if not self.httpd:
                return False
            try:
                with socket.create_connection(('127.0.0.1', self.server_port), timeout=0.5):
                    return True
            except OSError:
                time.sleep(0.1)
        return False

    def open_browser_when_ready(self):
        """端口就绪后自动打开浏览器（后台线程，失败仅记日志）"""
        def _open():
            try:
                if self.wait_ready():
                    webbrowser.open(self.url)
            except Exception as e:
                logger.warning(f'自动打开浏览器失败: {e}')
        threading.Thread(target=_open, name='web-open-browser', daemon=True).start()
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_web_server.py -v`
Expected: 8 passed

- [ ] **Step 5: Chunk 1 全量回归**

Run: `python -m pytest tests/test_web_path_guard.py tests/test_web_api_files.py tests/test_web_api_archive.py tests/test_web_server.py -v`
Expected: 32 passed

---

## Chunk 2: 集成挂点 + React 前端 + 端到端验证

### Task 5: 客户端集成（config + app + mic_runner + 自开浏览器）

**Files:**
- Modify: `config_client.py`（`llm_stop_key` 行后追加）
- Modify: `core/client/app.py`
- Modify: `core/client/manager/mic_runner.py:44-46`

- [ ] **Step 1: config_client.py 增加开关**

在 `config_client.py:62`（`llm_stop_key` 行）之后追加：

```python
    web_enabled = True          # 是否启用本地 Web 控制面板
    web_port = 6019             # Web 控制面板端口（改动需重启客户端）
```

- [ ] **Step 2: app.py 挂载组件**

`core/client/app.py:34`（`from .diary.diary_writer import DiaryWriter` 行）之后追加 import：

```python
from .web import WebServer
```

`__init__` 中 `self.udp = UDPController(self.shortcut)`（app.py:78）之后追加：

```python
        # 本地 Web 控制面板（独立线程，不影响主流程）
        self.web_server = WebServer(app=self, port=Config.web_port) if Config.web_enabled else None
```

`stop()` 中 `self.llm.stop()`（app.py:99）之后追加：

```python
        if self.web_server:
            self.web_server.stop()
```

- [ ] **Step 3: mic_runner.py 启动并自动打开浏览器**

`core/client/manager/mic_runner.py` `start_resources()` 末尾（第 46 行 `self.app.llm.start()` 之后）追加：

```python
        # 6. 启动 Web 控制面板并自动打开浏览器
        if self.app.web_server:
            self.app.web_server.start()
            self.app.web_server.open_browser_when_ready()
```

- [ ] **Step 4: 语法与导入自检**

Run: `python -c "import ast; [ast.parse(open(f, encoding='utf-8').read()) for f in ['config_client.py','core/client/app.py','core/client/manager/mic_runner.py']]; print('OK')"`
Expected: 输出 `OK`

注意：开发环境缺重依赖（sounddevice 等），**不做** `core.client` 的完整 import 测试；运行时验证留到 Task 8 端到端步骤。

### Task 6: webui 脚手架与构建管线

**Files:**
- Create: `webui/package.json`
- Create: `webui/vite.config.js`
- Create: `webui/index.html`
- Create: `webui/src/main.jsx`
- Create: `webui/src/api.js`

- [ ] **Step 1: 写脚手架文件**

`webui/package.json`：

```json
{
  "name": "capswriter-webui",
  "private": true,
  "version": "1.0.0",
  "scripts": {
    "dev": "vite",
    "build": "vite build"
  },
  "dependencies": {
    "@codemirror/lang-python": "^6.1.6",
    "@uiw/react-codemirror": "^4.23.0",
    "antd": "^5.21.0",
    "react": "^18.3.1",
    "react-dom": "^18.3.1",
    "react-markdown": "^9.0.1"
  },
  "devDependencies": {
    "@vitejs/plugin-react": "^4.3.0",
    "vite": "^5.4.0"
  }
}
```

`webui/vite.config.js`：

```js
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  base: './',
  build: { outDir: '../core/client/web/static', emptyOutDir: true },
  server: { proxy: { '/api': 'http://127.0.0.1:6019' } },
})
```

`webui/index.html`：

```html
<!doctype html>
<html lang="zh-CN">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>CapsWriter 控制面板</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.jsx"></script>
  </body>
</html>
```

`webui/src/main.jsx`：

```jsx
import React from 'react'
import { createRoot } from 'react-dom/client'
import { ConfigProvider } from 'antd'
import zhCN from 'antd/locale/zh_CN'
import App from './App'

createRoot(document.getElementById('root')).render(
  <ConfigProvider locale={zhCN}>
    <App />
  </ConfigProvider>
)
```

`webui/src/api.js`：

```js
async function req(url, opts) {
  const r = await fetch(url, opts)
  const data = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(data.error || `${r.status} ${r.statusText}`)
  return data
}

export const api = {
  status: () => req('/api/status'),
  files: () => req('/api/files'),
  readFile: (p) => req('/api/file?path=' + encodeURIComponent(p)),
  saveFile: (path, content) => req('/api/file', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ path, content }),
  }),
  archives: () => req('/api/archives'),
  archive: (p) => req('/api/archive?path=' + encodeURIComponent(p)),
  logs: (n = 500) => req('/api/logs?tail=' + n),
  audioUrl: (p) => '/api/audio?path=' + encodeURIComponent(p),
}
```

- [ ] **Step 2: 安装依赖**

Run: `cd webui && pnpm install`
Expected: 依赖安装成功，无 ERROR

### Task 7: 前端页面（App + Dashboard/History/ConfigEditor/Logs）

**Files:**
- Create: `webui/src/App.jsx`
- Create: `webui/src/pages/Dashboard.jsx`
- Create: `webui/src/pages/History.jsx`
- Create: `webui/src/pages/ConfigEditor.jsx`
- Create: `webui/src/pages/Logs.jsx`

- [ ] **Step 1: App.jsx 布局**

`webui/src/App.jsx`：

```jsx
import { useState } from 'react'
import { Layout, Menu } from 'antd'
import Dashboard from './pages/Dashboard'
import History from './pages/History'
import ConfigEditor from './pages/ConfigEditor'
import Logs from './pages/Logs'

const { Sider, Content } = Layout

const PAGES = {
  dashboard: <Dashboard />,
  history: <History />,
  config: <ConfigEditor />,
  logs: <Logs />,
}

export default function App() {
  const [page, setPage] = useState('dashboard')
  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Sider theme="light">
        <div style={{ padding: 16, fontWeight: 'bold' }}>CapsWriter 面板</div>
        <Menu
          selectedKeys={[page]}
          onClick={(e) => setPage(e.key)}
          items={[
            { key: 'dashboard', label: '仪表盘' },
            { key: 'history', label: '历史记录' },
            { key: 'config', label: '配置编辑' },
            { key: 'logs', label: '日志' },
          ]}
        />
      </Sider>
      <Content style={{ padding: 24 }}>{PAGES[page]}</Content>
    </Layout>
  )
}
```

- [ ] **Step 2: Dashboard.jsx**

`webui/src/pages/Dashboard.jsx`：

```jsx
import { useEffect, useState } from 'react'
import { Card, Descriptions, Table, Tag, message } from 'antd'
import { api } from '../api'

export default function Dashboard() {
  const [data, setData] = useState(null)
  useEffect(() => {
    api.status().then(setData).catch((e) => message.error(e.message))
  }, [])
  if (!data) return <Card loading title="运行状态" />
  return (
    <Card title="运行状态">
      <Descriptions column={1} bordered size="small">
        <Descriptions.Item label="版本">{data.version}</Descriptions.Item>
        <Descriptions.Item label="LLM 润色">
          {data.llm_enabled ? <Tag color="green">已启用</Tag> : <Tag>未启用</Tag>}
        </Descriptions.Item>
        <Descriptions.Item label="热词数量">{data.hotword_count}</Descriptions.Item>
        <Descriptions.Item label="面板地址">{`http://127.0.0.1:${data.port}`}</Descriptions.Item>
      </Descriptions>
      <Table
        style={{ marginTop: 16 }}
        size="small"
        rowKey="name"
        pagination={false}
        dataSource={data.roles}
        columns={[
          { title: '角色', dataIndex: 'name' },
          { title: 'Provider', dataIndex: 'provider' },
          { title: '模型', dataIndex: 'model' },
          {
            title: '启用', dataIndex: 'enabled',
            render: (v) => (v ? <Tag color="green">是</Tag> : <Tag>否</Tag>),
          },
        ]}
      />
    </Card>
  )
}
```

- [ ] **Step 3: History.jsx（含两种音频链接格式解析）**

`webui/src/pages/History.jsx`：

```jsx
import { useEffect, useState } from 'react'
import { Tree, Card, Empty, message } from 'antd'
import ReactMarkdown from 'react-markdown'
import { api } from '../api'

// 解析归档 md 为条目：[{title, audio, body}]
// 日记格式: [HH:MM:SS](assets/xxx%20yyy.mp3) 文本...  或  [HH:MM:SS](2026/08/assets/xxx.mp3) 文本...
// LLM 格式:  #### [[HH:MM:SS]]((文件名.mp3)   或   #### [HH:MM:SS]
const safeDecode = (s) => { try { return decodeURIComponent(s) } catch { return s } }

function parseArchive(md, mdPath) {
  const dir = mdPath.split('/').slice(0, -1).join('/')
  const entries = []
  let cur = null
  const push = () => { if (cur) entries.push(cur) }
  for (const line of md.split('\n')) {
    // 两种音频路径格式共存：旧条目为 assets/xxx.mp3（%20 编码），新条目为 2026/08/assets/xxx.mp3（根相对）
    const diary = line.match(/^\[(\d{2}:\d{2}:\d{2})\]\(((?:\d{4}\/\d{2}\/)?assets\/.+\.(?:mp3|wav))\)/i)
    const llmAudio = line.match(/^#### \[\[([\d:]+)\]\]\(\((.+)\)$/)
    const llmPlain = line.match(/^#### \[([\d:]+)\]$/)
    const diaryBare = line.match(/^(\d{2}:\d{2}:\d{2})\s/) // 无音频日记行（save_audio 关闭时）
    if (diary) {
      push()
      const raw = /^\d{4}\/\d{2}\//.test(diary[2]) ? diary[2] : `${dir}/${diary[2]}`
      cur = {
        title: diary[1],
        audio: safeDecode(raw),
        body: line.slice(diary[0].length).trim() + '\n',
      }
    } else if (llmAudio) {
      push()
      // 文件名本身以 ( 开头，结尾多一个 )，去掉
      const filename = safeDecode(llmAudio[2].replace(/\)$/, ''))
      cur = { title: llmAudio[1], audio: `${dir}/assets/${filename}`, body: '' }
    } else if (llmPlain) {
      push()
      cur = { title: llmPlain[1], audio: null, body: '' }
    } else if (diaryBare && !line.startsWith('**')) {
      push()
      cur = { title: diaryBare[1], audio: null, body: line.slice(diaryBare[0].length).trim() + '\n' }
    } else if (cur) {
      cur.body += line + '\n'
    } else {
      cur = { title: null, audio: null, body: line + '\n' } // 文件头（正则提示块等）
    }
  }
  push()
  return entries
}

function toTree(archives) {
  return archives.map((y) => ({
    title: y.year,
    key: y.year,
    children: y.months.map((m) => ({
      title: m.month,
      key: `${y.year}/${m.month}`,
      children: m.files.map((f) => ({ title: f.name, key: f.path, isLeaf: true })),
    })),
  }))
}

export default function History() {
  const [tree, setTree] = useState([])
  const [entries, setEntries] = useState(null)
  useEffect(() => {
    api.archives().then((d) => setTree(toTree(d.archives))).catch((e) => message.error(e.message))
  }, [])

  const onSelect = (keys) => {
    if (!keys.length || !String(keys[0]).endsWith('.md')) return
    const path = String(keys[0])
    api.archive(path)
      .then((d) => setEntries(parseArchive(d.content, path)))
      .catch((e) => message.error(e.message))
  }

  return (
    <div style={{ display: 'flex', gap: 16 }}>
      <Card title="归档" style={{ width: 280, flexShrink: 0 }}>
        {tree.length ? <Tree treeData={tree} onSelect={onSelect} /> : <Empty />}
      </Card>
      <div style={{ flex: 1 }}>
        {!entries && <Empty description="选择左侧文件查看" style={{ marginTop: 80 }} />}
        {entries && entries.map((e, i) => (
          <Card key={i} size="small" style={{ marginBottom: 12 }}
                title={e.title || '文件头'}>
            {e.audio && (
              <audio controls src={api.audioUrl(e.audio)} style={{ width: '100%', marginBottom: 8 }} />
            )}
            <ReactMarkdown>{e.body}</ReactMarkdown>
          </Card>
        ))}
      </div>
    </div>
  )
}
```

- [ ] **Step 4: ConfigEditor.jsx**

`webui/src/pages/ConfigEditor.jsx`：

```jsx
import { useEffect, useState } from 'react'
import { Tabs, Select, Button, message, Space, Tag } from 'antd'
import CodeMirror from '@uiw/react-codemirror'
import { python } from '@codemirror/lang-python'
import { api } from '../api'

const RELOAD_TIPS = {
  hot: '已保存并热生效',
  'restart-server': '已保存，需重启服务端生效',
  none: '已保存（该文件当前未被程序引用）',
}

const RELOAD_TAGS = {
  hot: <Tag color="green">热生效</Tag>,
  'restart-server': <Tag color="orange">需重启服务端</Tag>,
  none: <Tag>未被引用</Tag>,
}

export default function ConfigEditor() {
  const [kind, setKind] = useState('role')
  const [files, setFiles] = useState([])
  const [current, setCurrent] = useState(null)
  const [reload, setReload] = useState(null)
  const [content, setContent] = useState('')
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    api.files().then((d) => setFiles(d.files)).catch((e) => message.error(e.message))
  }, [])

  const options = files
    .filter((f) => f.kind === kind)
    .map((f) => ({ label: f.name, value: f.path, reload: f.reload }))

  const load = (path) => {
    setCurrent(path)
    setReload(options.find((o) => o.value === path)?.reload || null)
    api.readFile(path).then((d) => setContent(d.content)).catch((e) => message.error(e.message))
  }

  const save = () => {
    setSaving(true)
    api.saveFile(current, content)
      .then((d) => {
        message.success(RELOAD_TIPS[d.reload] || '已保存')
        if (kind === 'role') message.info('若修改未生效，请到日志页查看重载错误')
      })
      .catch((e) => message.error(e.message))
      .finally(() => setSaving(false))
  }

  return (
    <>
      <Tabs
        activeKey={kind}
        onChange={(k) => { setKind(k); setCurrent(null); setContent('') }}
        items={[
          { key: 'role', label: 'LLM 角色' },
          { key: 'hotword', label: '热词' },
        ]}
      />
      <Space style={{ marginBottom: 12 }}>
        <Select
          style={{ width: 240 }}
          placeholder="选择文件"
          value={current}
          onChange={load}
          options={options}
        />
        {reload && RELOAD_TAGS[reload]}
        <Button type="primary" disabled={!current} loading={saving} onClick={save}>
          保存
        </Button>
      </Space>
      <CodeMirror
        value={content}
        height="65vh"
        extensions={kind === 'role' ? [python()] : []}
        onChange={setContent}
      />
    </>
  )
}
```

- [ ] **Step 5: Logs.jsx**

`webui/src/pages/Logs.jsx`：

```jsx
import { useEffect, useRef, useState } from 'react'
import { Card } from 'antd'
import { api } from '../api'

export default function Logs() {
  const [lines, setLines] = useState([])
  const ref = useRef(null)

  useEffect(() => {
    let alive = true
    const tick = () =>
      api.logs(500).then((d) => { if (alive) setLines(d.lines) }).catch(() => {})
    tick()
    const t = setInterval(tick, 5000)
    return () => { alive = false; clearInterval(t) }
  }, [])

  useEffect(() => {
    if (ref.current) ref.current.scrollTop = ref.current.scrollHeight
  }, [lines])

  return (
    <Card title="客户端日志（client_latest.log）">
      <pre
        ref={ref}
        style={{
          maxHeight: '70vh', overflow: 'auto', background: '#141414',
          color: '#7ee787', padding: 12, fontSize: 12, borderRadius: 6,
        }}
      >
        {lines.join('\n')}
      </pre>
    </Card>
  )
}
```

- [ ] **Step 6: 构建**

Run: `cd webui && pnpm build`
Expected: 构建成功，`core/client/web/static/` 下生成 `index.html` 和 `assets/`（含 js/css）

### Task 8: 端到端验证 + 文档

**Files:**
- Create: `webui/README.md`
- Modify: `assets/BUILD_GUIDE.md`（追加打包说明）

- [ ] **Step 1: 后端静态托管 + API 端到端自检**

Run（从项目根；注意先确认客户端没在运行，否则 6019 被占用会导致自检失败）:

```bash
python - <<'EOF'
import sys, http.client, json
sys.path.insert(0, 'core/client/web')
import web_server

s = web_server.WebServer(app=None, port=6019)
s.start()
assert s.wait_ready(3), '服务未就绪'
c = http.client.HTTPConnection('127.0.0.1', 6019, timeout=5)
for path, expect in [('/', 200), ('/api/status', 200), ('/api/files', 200),
                     ('/api/archives', 200), ('/api/logs', 200),
                     ('/api/file?path=../x', 403)]:
    c.request('GET', path)
    r = c.getresponse(); r.read()
    assert r.status == expect, f'{path} -> {r.status}（期望 {expect}）'
print('端到端自检通过')
s.stop()
EOF
```

Expected: 输出 `端到端自检通过`（`/` 返回 200 要求 Task 7 的构建产物已生成）

- [ ] **Step 2: 浏览器手动走查**

启动上面的服务（或运行客户端），浏览器打开 `http://127.0.0.1:6019`，走查：

- 仪表盘：版本、LLM 状态、角色表格正常显示
- 历史记录：选 `2026/08/05-默认.md`，条目渲染、音频可播放；日记文件头的正则提示块会以纯文本原样显示（预期行为，不要当成 bug 去改）
- 配置编辑：改 `hot.txt` 加一个词 → 保存 → 提示"已保存并热生效"；编辑 `LLM/default.py` 有 Python 语法高亮
- 日志：日志滚动显示

- [ ] **Step 3: webui/README.md**

```markdown
# CapsWriter Web 控制面板前端

## 开发

    pnpm install
    pnpm dev      # 开发服务器，/api 代理到 127.0.0.1:6019

## 构建

    pnpm build    # 产物输出到 ../core/client/web/static/，随项目分发

后端见 `core/client/web/`（Python 标准库实现，零第三方依赖）。
```

- [ ] **Step 4: BUILD_GUIDE.md 追加打包说明**

在 `assets/BUILD_GUIDE.md` 末尾追加：

```markdown
## Web 控制面板

客户端内置本地 Web 控制面板（`core/client/web/`，端口 6019）。
打包时需把前端构建产物包含进 datas：

    --add-data "core/client/web/static;core/client/web/static"

产物由 `webui/` 目录 `pnpm build` 生成并随项目分发，打包机无需安装 Node。
```

- [ ] **Step 5: 全量测试回归**

Run: `python -m pytest tests/ -v`
Expected: 全部通过（含既有 `test_capsule_*` 3 个文件与新增 4 个 web 测试文件，共 32+ 项）

---

## 完成标准

- 32 项新增测试全部通过，既有测试不回归
- `pnpm build` 产物生成于 `core/client/web/static/`
- 端到端自检脚本通过，浏览器四页走查通过
- 客户端启动（麦克风模式）自动打开 `http://127.0.0.1:6019`

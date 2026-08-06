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
        except (OSError, UnicodeError) as e:
            tmp.unlink(missing_ok=True)
            raise ApiError(500, f'写入失败: {e}')
        return {'ok': True, 'reload': _reload_kind(kind, target.name)}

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
        n = max(0, int(tail))
        return {'lines': text.splitlines()[-n:] if n else []}

    # ---- 状态 ----

    def status(self):
        roles = []
        llm = getattr(self.app, 'llm', None) if self.app is not None else None
        if llm is not None:
            for key, rc in llm.roles.items():  # 读快照，容忍热重载瞬间的不一致
                roles.append({'name': key, 'provider': rc.provider,
                              'model': rc.model, 'enabled': rc.enabled})
        hot_file = self.guard.base_dir / 'hot.txt'
        hotword_count = 0
        if hot_file.exists():
            hotword_count = sum(
                1 for line in hot_file.read_text(encoding='utf-8').splitlines() if line.strip())
        return {'version': __version__, 'llm_enabled': Config.llm_enabled,
                'roles': roles, 'hotword_count': hotword_count, 'port': self.port}

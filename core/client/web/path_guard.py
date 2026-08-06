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

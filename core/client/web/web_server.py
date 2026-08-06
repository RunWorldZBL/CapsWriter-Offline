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

    def setup(self):
        super().setup()
        self.connection.settimeout(30)  # 防止请求线程永久挂起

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
                try:
                    tail = int(qs.get('tail', ['500'])[0])
                except ValueError:
                    return self._error(400, 'tail 参数必须是整数')
                return self._json(api.tail_log(tail))
            if path == '/api/audio':
                return self._audio(api.get_audio_path(qs.get('path', [''])[0]))
            return self._static(path)
        except ApiError as e:
            return self._error(e.status, e.message)
        except (BrokenPipeError, ConnectionResetError):
            return  # 客户端断连，静默处理
        except Exception as e:
            logger.exception('web 请求处理异常')
            return self._error(500, str(e))

    def do_PUT(self):
        if urlparse(self.path).path != '/api/file':
            self.close_connection = True  # 未消费 body，避免污染下一条请求
            return self._error(404, 'not found')
        try:
            length = int(self.headers.get('Content-Length', 0))
            if length > 10 * 1024 * 1024:
                self.close_connection = True  # 不读 body，直接断开
                return self._error(400, 'body 过大')
            body = json.loads(self.rfile.read(length).decode('utf-8'))
            result = self.server.api.write_file(body.get('path', ''), body.get('content', ''))
            return self._json(result)
        except ApiError as e:
            return self._error(e.status, e.message)
        except ValueError as e:
            return self._error(400, f'请求格式错误: {e}')
        except (BrokenPipeError, ConnectionResetError):
            return  # 客户端断连，静默处理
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
        except Exception as e:  # 任何启动失败只记日志，不影响听写主流程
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
        if self.thread:
            self.thread.join(timeout=2)
            self.thread = None

    def wait_ready(self, timeout=5.0):
        """轮询端口直至就绪"""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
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

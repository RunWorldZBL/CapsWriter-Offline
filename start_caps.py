# coding: utf-8
"""CapsWriter 一键启动器

替代 start_all.bat，提供 GUI 界面管理服务端和客户端的启动/停止。
"""

import os
import sys
import time
import subprocess
import threading
import tkinter as tk

# 确保工作目录为项目根目录
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
os.chdir(BASE_DIR)


class LauncherApp:
    """启动器主窗口"""

    def __init__(self) -> None:
        self._server_proc = None
        self._client_proc = None
        self._monitoring = False
        self._root = tk.Tk()
        self._setup_ui()
        self._root.protocol('WM_DELETE_WINDOW', self._on_close)

    def _setup_ui(self) -> None:
        self._root.title('CapsWriter')
        self._root.resizable(False, False)
        self._root.configure(bg='#0f172a')

        # 窗口尺寸和居中
        win_w, win_h = 300, 280
        screen_w = self._root.winfo_screenwidth()
        screen_h = self._root.winfo_screenheight()
        x = (screen_w - win_w) // 2
        y = (screen_h - win_h) // 2
        self._root.geometry(f'{win_w}x{win_h}+{x}+{y}')

        # 设置任务栏图标
        icon_path = os.path.join(BASE_DIR, 'assets', 'icon.ico')
        if os.path.exists(icon_path):
            self._root.iconbitmap(icon_path)

        # 标题
        title = tk.Label(
            self._root, text='CapsWriter',
            font=('Microsoft YaHei UI', 18, 'bold'),
            fg='#e2e8f0', bg='#0f172a',
        )
        title.pack(pady=(24, 4))

        subtitle = tk.Label(
            self._root, text='离线语音输入',
            font=('Microsoft YaHei UI', 10),
            fg='#64748b', bg='#0f172a',
        )
        subtitle.pack()

        # 全局状态指示灯
        self._global_status_dot = tk.Canvas(
            self._root, width=10, height=10,
            bg='#0f172a', highlightthickness=0,
        )
        self._global_status_dot.pack(pady=(8, 0))
        self._draw_dot(self._global_status_dot, '#444444')

        self._global_status_label = tk.Label(
            self._root, text='未启动',
            font=('Microsoft YaHei UI', 10),
            fg='#64748b', bg='#0f172a',
        )
        self._global_status_label.pack(pady=(2, 4))

        # 服务端状态行
        server_frame = tk.Frame(self._root, bg='#0f172a')
        server_frame.pack(fill='x', padx=32, pady=(12, 4))

        self._server_dot = tk.Canvas(
            server_frame, width=8, height=8,
            bg='#0f172a', highlightthickness=0,
        )
        self._server_dot.pack(side='left', padx=(0, 8))
        self._draw_dot(self._server_dot, '#444444')

        tk.Label(
            server_frame, text='服务端',
            font=('Microsoft YaHei UI', 11),
            fg='#94a3b8', bg='#0f172a',
        ).pack(side='left')

        self._server_status = tk.Label(
            server_frame, text='未启动',
            font=('Microsoft YaHei UI', 10),
            fg='#64748b', bg='#0f172a',
        )
        self._server_status.pack(side='right')

        # 客户端状态行
        client_frame = tk.Frame(self._root, bg='#0f172a')
        client_frame.pack(fill='x', padx=32, pady=4)

        self._client_dot = tk.Canvas(
            client_frame, width=8, height=8,
            bg='#0f172a', highlightthickness=0,
        )
        self._client_dot.pack(side='left', padx=(0, 8))
        self._draw_dot(self._client_dot, '#444444')

        tk.Label(
            client_frame, text='客户端',
            font=('Microsoft YaHei UI', 11),
            fg='#94a3b8', bg='#0f172a',
        ).pack(side='left')

        self._client_status = tk.Label(
            client_frame, text='未启动',
            font=('Microsoft YaHei UI', 10),
            fg='#64748b', bg='#0f172a',
        )
        self._client_status.pack(side='right')

        # 按钮
        btn_frame = tk.Frame(self._root, bg='#0f172a')
        btn_frame.pack(fill='x', padx=32, pady=(20, 16))

        self._start_btn = tk.Button(
            btn_frame, text='一键启动',
            font=('Microsoft YaHei UI', 13, 'bold'),
            fg='white', bg='#2563eb',
            activeforeground='white', activebackground='#1d4ed8',
            relief='flat', bd=0, padx=20, pady=8,
            cursor='hand2',
            command=self.start_all,
        )
        self._start_btn.pack(fill='x', ipady=4)

        self._stop_btn = tk.Button(
            btn_frame, text='停止',
            font=('Microsoft YaHei UI', 13, 'bold'),
            fg='white', bg='#dc2626',
            activeforeground='white', activebackground='#b91c1c',
            relief='flat', bd=0, padx=20, pady=8,
            cursor='hand2',
            command=self.stop_all,
            state='disabled',
        )
        self._stop_btn.pack(fill='x', pady=(6, 0), ipady=4)

    @staticmethod
    def _draw_dot(canvas: tk.Canvas, color: str) -> None:
        canvas.delete('all')
        canvas.create_oval(1, 1, 7, 7, fill=color, outline='', width=0)

    # ========== 启动/停止 ==========

    def start_all(self) -> None:
        self._start_btn.config(state='disabled', text='启动中...')
        threading.Thread(target=self._start_sequence, daemon=True).start()

    def _start_sequence(self) -> None:
        try:
            # 启动服务端
            self._update_status('server', 'starting')
            server_exe = os.path.join(BASE_DIR, 'start_server.exe')
            self._server_proc = subprocess.Popen(
                [server_exe],
                cwd=BASE_DIR,
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0,
            )

            # 等待服务端就绪
            time.sleep(4)

            # 启动客户端
            self._update_status('server', 'running')
            self._update_status('client', 'starting')
            client_exe = os.path.join(BASE_DIR, 'start_client.exe')
            self._client_proc = subprocess.Popen(
                [client_exe],
                cwd=BASE_DIR,
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0,
            )

            time.sleep(2)
            self._update_status('client', 'running')
            self._update_global_status('running')

            # 启动进程监控
            self._monitoring = True
            self._root.after(2000, self._monitor_processes)

        except Exception as e:
            self._update_global_status('error')
            self._root.after(0, lambda: self._start_btn.config(
                state='normal', text='一键启动',
            ))

    def stop_all(self) -> None:
        self._monitoring = False
        self._stop_btn.config(state='disabled', text='停止中...')

        def _stop():
            # 先终止客户端
            if self._client_proc:
                try:
                    self._client_proc.terminate()
                    self._client_proc.wait(timeout=5)
                except Exception:
                    try:
                        self._client_proc.kill()
                    except Exception:
                        pass
                self._client_proc = None
            self._update_status('client', 'stopped')

            # 再终止服务端
            if self._server_proc:
                try:
                    self._server_proc.terminate()
                    self._server_proc.wait(timeout=5)
                except Exception:
                    try:
                        self._server_proc.kill()
                    except Exception:
                        pass
                self._server_proc = None
            self._update_status('server', 'stopped')

            self._update_global_status('stopped')
            self._root.after(0, lambda: self._start_btn.config(
                state='normal', text='一键启动',
            ))
            self._root.after(0, lambda: self._stop_btn.config(state='disabled'))

        threading.Thread(target=_stop, daemon=True).start()

    # ========== 状态更新 ==========

    def _update_status(self, which: str, status: str) -> None:
        colors = {
            'running': '#34d399',
            'starting': '#f59e0b',
            'stopped': '#444444',
            'error': '#ef4444',
        }
        labels = {
            'running': '运行中',
            'starting': '启动中...',
            'stopped': '未启动',
            'error': '异常',
        }
        color = colors.get(status, '#444444')
        label = labels.get(status, status)

        def _update():
            if which == 'server':
                self._draw_dot(self._server_dot, color)
                self._server_status.config(text=label, fg=color)
            else:
                self._draw_dot(self._client_dot, color)
                self._client_status.config(text=label, fg=color)

        self._root.after(0, _update)

    def _update_global_status(self, status: str) -> None:
        labels = {
            'running': '● 运行中',
            'stopped': '未启动',
            'error': '启动失败',
        }
        colors = {
            'running': '#34d399',
            'stopped': '#64748b',
            'error': '#ef4444',
        }
        label = labels.get(status, status)
        color = colors.get(status, '#64748b')

        def _update():
            self._draw_dot(self._global_status_dot, color)
            self._global_status_label.config(text=label, fg=color)
            if status == 'running':
                self._stop_btn.config(state='normal')
            elif status == 'stopped':
                self._stop_btn.config(state='disabled', text='停止')

        self._root.after(0, _update)

    # ========== 进程监控 ==========

    def _monitor_processes(self) -> None:
        if not self._monitoring:
            return

        # 检查服务端
        if self._server_proc and self._server_proc.poll() is not None:
            self._update_status('server', 'error')
            self._server_proc = None

        # 检查客户端
        if self._client_proc and self._client_proc.poll() is not None:
            self._update_status('client', 'error')
            self._client_proc = None

        # 如果两个都挂了
        if self._server_proc is None and self._client_proc is None:
            self._update_global_status('stopped')
            self._monitoring = False
            self._root.after(0, lambda: self._start_btn.config(
                state='normal', text='一键启动',
            ))
            self._root.after(0, lambda: self._stop_btn.config(state='disabled'))
            return

        self._root.after(2000, self._monitor_processes)

    # ========== 关闭 ==========

    def _on_close(self) -> None:
        self._monitoring = False
        self.stop_all()
        # 给 stop_all 一点时间
        self._root.after(200, self._root.destroy)

    def run(self) -> None:
        self._root.mainloop()


if __name__ == '__main__':
    app = LauncherApp()
    app.run()

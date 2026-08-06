# 桌面胶囊浮窗 — 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 为 CapsWriter-Offline 客户端添加桌面悬浮胶囊，按住录音键时显示音频波动条+计时，松手后显示转写中，完成后短暂显示结果并消失。

**Architecture:** 基于项目已有的 tkinter toast 浮窗基础设施，新建 `CapsuleOverlay` 单例类管理无边框置顶窗口和 Canvas 自绘。音频回调中计算 RMS 音量写入共享变量，tkinter 定时器（33ms）读取后驱动波动条动画。在 `ShortcutTask` 和 `ResultProcessor` 中插入状态切换调用。

**Tech Stack:** Python 3.13, tkinter (Canvas), numpy (RMS 计算), sounddevice (音频回调)

---

## 文件清单

| 操作 | 文件 | 职责 |
|------|------|------|
| 创建 | `util/client/ui/capsule.py` | CapsuleOverlay 窗口管理、三态切换、Canvas 绘制 |
| 创建 | `util/client/ui/capsule_audio.py` | 音频波动条动画、音量值平滑 |
| 修改 | `util/client/audio/stream.py` | 暴露当前 RMS 音量值 |
| 修改 | `util/client/shortcut/task.py` | 集成胶囊状态切换 |
| 修改 | `util/client/output/result_processor.py` | 集成转写完成状态 |
| 修改 | `util/client/ui/__init__.py` | 导出胶囊模块 |

---

### Task 1: 创建音频波动条模块

**Files:**
- Create: `util/client/ui/capsule_audio.py`

- [ ] **Step 1: 创建 `util/client/ui/capsule_audio.py`**

```python
# coding: utf-8
"""音频波动条绘制模块"""

from __future__ import annotations

import math
import random
from typing import List, Optional


class AudioBarState:
    """单根波动条的状态"""
    __slots__ = ('height', 'target', 'velocity')

    def __init__(self) -> None:
        self.height: float = 2.0
        self.target: float = 2.0
        self.velocity: float = 0.0

    def update(self, dt: float, stiffness: float = 0.3, damping: float = 0.7) -> None:
        """弹簧物理更新：向目标高度平滑过渡"""
        force = (self.target - self.height) * stiffness
        self.velocity = self.velocity * damping + force * dt
        self.height += self.velocity


class AudioBarController:
    """
    管理 16 根波动条的状态和动画。

    音量值由外部（AudioStreamManager）写入 current_rms，
    每 33ms 调用 update() 刷新所有竖条状态。
    """

    BAR_COUNT = 16
    MAX_HEIGHT = 36

    def __init__(self) -> None:
        self._bars: List[AudioBarState] = [AudioBarState() for _ in range(self.BAR_COUNT)]
        self._current_rms: float = 0.0
        self._rms_decay: float = 0.0

    def set_rms(self, rms: float) -> None:
        """由音频回调线程调用，写入当前音量值"""
        # RMS 范围大约 0-0.2（取决于麦克风增益），先做简单映射
        scaled = min(rms * 200, 1.0)  # 归一化到 0-1
        self._current_rms = scaled

    def update(self, dt: float = 0.033) -> List[float]:
        """
        更新所有竖条状态，返回当前高度列表（供 Canvas 绘制）。

        Args:
            dt: 距上次更新的时间间隔（秒）

        Returns:
            16 根竖条的高度列表
        """
        # 将 RMS 分配到各竖条，每根竖条叠加不同程度的随机偏移模拟频谱
        base = self._current_rms * self.MAX_HEIGHT
        # 有声音时允许自然衰减
        if self._current_rms < 0.01:
            base = 2.0  # 无声音时归零（显示为最低高度）

        for i, bar in enumerate(self._bars):
            # 每根竖条不同比例的目标高度，模拟频段分布
            factor = 0.4 + 0.6 * (math.sin(i * 0.7 + 0.5) * 0.5 + 0.5)
            bar.target = max(2.0, base * factor)
            bar.update(dt)

        return [bar.height for bar in self._bars]
```

- [ ] **Step 2: 提交**

```bash
git add util/client/ui/capsule_audio.py
git commit -m "feat: add audio bar controller for capsule overlay"
```

---

### Task 2: 创建胶囊浮窗主模块

**Files:**
- Create: `util/client/ui/capsule.py`

- [ ] **Step 1: 创建 `util/client/ui/capsule.py`**

```python
# coding: utf-8
"""桌面胶囊浮窗模块

提供 CapsuleOverlay 单例，管理录音/转写/完成三种状态的桌面悬浮胶囊。
"""

from __future__ import annotations

import tkinter as tk
from typing import Optional, Literal
from collections.abc import Callable

from . import logger

# 延迟导入，避免循环引用
_audio_controller = None


def _get_audio_controller():
    global _audio_controller
    if _audio_controller is None:
        from util.client.ui.capsule_audio import AudioBarController
        _audio_controller = AudioBarController()
    return _audio_controller


# 胶囊尺寸常量
CAPSULE_WIDTH = 420
CAPSULE_HEIGHT = 72
CORNER_RADIUS = 18
BAR_COUNT = 16
BAR_MAX_HEIGHT = 36
BAR_WIDTH = 3
BAR_GAP = 3
BAR_AREA_WIDTH = BAR_COUNT * (BAR_WIDTH + BAR_GAP) - BAR_GAP  # ≈ 90px


class CapsuleOverlay:
    """胶囊浮窗单例"""

    _instance: Optional['CapsuleOverlay'] = None

    def __init__(self) -> None:
        self._window: Optional[tk.Toplevel] = None
        self._canvas: Optional[tk.Canvas] = None
        self._state: Literal['recording', 'transcribing', 'complete'] = 'recording'
        self._start_timestamp: float = 0.0
        self._timer_id: Optional[str] = None
        self._fade_id: Optional[str] = None
        self._alpha: float = 1.0
        self._animated_bar_heights: list[float] = [2.0] * BAR_COUNT
        self._rotation_angle: float = 0.0

    @classmethod
    def get_instance(cls) -> 'CapsuleOverlay':
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    # ========== 公共接口 ==========

    def show_recording(self) -> None:
        self._state = 'recording'
        self._start_timestamp = 0.0  # 将在首次 draw 时记录
        self._ensure_window()
        self._start_updates()

    def show_transcribing(self) -> None:
        self._state = 'transcribing'
        self._ensure_window()
        self._start_updates()

    def show_complete(self, text_length: int = 0) -> None:
        self._state = 'complete'
        self._text_length = text_length
        self._ensure_window()
        self._draw()
        self._window.after(1500, self.hide_with_fade)

    def hide(self) -> None:
        self._stop_updates()
        if self._window:
            try:
                if self._fade_id:
                    self._window.after_cancel(self._fade_id)
                    self._fade_id = None
                self._window.destroy()
            except tk.TclError:
                pass
            self._window = None
            self._canvas = None

    def hide_with_fade(self) -> None:
        """300ms 淡出后隐藏"""
        self._fade_steps = 10
        self._fade_step()

    def _fade_step(self) -> None:
        if not self._window:
            return
        self._fade_steps -= 1
        if self._fade_steps <= 0:
            self.hide()
            return
        try:
            self._window.attributes('-alpha', max(0.0, self._fade_steps / 10.0))
            self._fade_id = self._window.after(30, self._fade_step)
        except tk.TclError:
            pass

    def set_rms(self, rms: float) -> None:
        _get_audio_controller().set_rms(rms)

    # ========== 窗口管理 ==========

    def _ensure_window(self) -> None:
        if self._window is not None:
            try:
                self._window.state()
                return
            except tk.TclError:
                self._window = None
                self._canvas = None

        self._window = tk.Toplevel()
        self._window.overrideredirect(True)
        self._window.attributes('-topmost', True)
        self._window.attributes('-alpha', 0.95)
        self._window.configure(bg='#010101')  # 透明色键

        # 设置透明色
        try:
            self._window.wm_attributes('-transparentcolor', '#010101')
        except tk.TclError:
            pass

        # 位置：屏幕底部中央，任务栏上方 80px
        screen_w = self._window.winfo_screenwidth()
        screen_h = self._window.winfo_screenheight()
        x = (screen_w - CAPSULE_WIDTH) // 2
        y = screen_h - CAPSULE_HEIGHT - 80
        self._window.geometry(f'{CAPSULE_WIDTH}x{CAPSULE_HEIGHT}+{x}+{y}')

        # 禁止调整大小
        self._window.resizable(False, False)

        # Canvas
        self._canvas = tk.Canvas(
            self._window,
            width=CAPSULE_WIDTH,
            height=CAPSULE_HEIGHT,
            bg='#010101',
            highlightthickness=0,
        )
        self._canvas.pack()

    def _start_updates(self) -> None:
        self._stop_updates()
        self._update_loop()

    def _stop_updates(self) -> None:
        if self._timer_id and self._window:
            try:
                self._window.after_cancel(self._timer_id)
            except tk.TclError:
                pass
            self._timer_id = None

    def _update_loop(self) -> None:
        """主更新循环，约 30fps"""
        self._draw()
        if self._state in ('recording', 'transcribing'):
            self._timer_id = self._window.after(33, self._update_loop)

    # ========== 绘制 ==========

    def _draw(self) -> None:
        if not self._canvas:
            return

        canvas = self._canvas
        canvas.delete('all')

        # 绘制胶囊背景（圆角矩形）
        self._draw_background(canvas)

        if self._state == 'recording':
            self._draw_recording(canvas)
        elif self._state == 'transcribing':
            self._draw_transcribing(canvas)
        elif self._state == 'complete':
            self._draw_complete(canvas)

    def _draw_background(self, canvas: tk.Canvas) -> None:
        """绘制胶囊圆角矩形背景"""
        x1, y1 = 1, 1
        x2, y2 = CAPSULE_WIDTH - 1, CAPSULE_HEIGHT - 1
        r = CORNER_RADIUS

        # 用弧线 + 直线绘制圆角矩形
        points = [
            x1 + r, y1,
            x2 - r, y1,
            x2, y1,
            x2, y1 + r,
            x2, y2 - r,
            x2, y2,
            x2 - r, y2,
            x1 + r, y2,
            x1, y2,
            x1, y2 - r,
            x1, y1 + r,
            x1, y1,
        ]
        canvas.create_polygon(
            points, smooth=True, splinesteps=2,
            fill='#0f172a', outline='',
        )
        # 外边框
        border_color = '#1e3a5f'
        if self._state == 'complete':
            border_color = '#2d6a4f'
        canvas.create_polygon(
            points, smooth=True, splinesteps=2,
            fill='', outline=border_color, width=1,
        )

    def _draw_recording(self, canvas: tk.Canvas) -> None:
        """绘制录音中状态"""
        # 更新波动条
        ctrl = _get_audio_controller()
        ctrl.update()
        heights = [bar.height for bar in ctrl._bars]
        self._animated_bar_heights = heights

        # 计算波动条起始 X
        pad_left = 24
        bar_y_center = CAPSULE_HEIGHT // 2

        # 绘制波动条
        for i, h in enumerate(heights):
            x = pad_left + i * (BAR_WIDTH + BAR_GAP)
            y1 = bar_y_center - h / 2
            y2 = bar_y_center + h / 2
            color = '#3b82f6' if h > BAR_MAX_HEIGHT * 0.6 else '#60a5fa'
            canvas.create_rectangle(x, y1, x + BAR_WIDTH, y2, fill=color, outline='', width=0)

        # 分隔线
        sep_x = pad_left + BAR_AREA_WIDTH + 12
        canvas.create_line(sep_x, bar_y_center - 16, sep_x, bar_y_center + 16,
                           fill='#1e293b', width=1)

        # 红点 + "正在聆听..."
        dot_x = sep_x + 16
        dot_y = bar_y_center
        canvas.create_oval(dot_x - 4, dot_y - 4, dot_x + 4, dot_y + 4,
                           fill='#ef4444', outline='', width=0)

        # 文字
        text_x = dot_x + 16
        canvas.create_text(text_x, bar_y_center,
                           text='正在聆听...', anchor='w',
                           fill='#e2e8f0', font=('Microsoft YaHei UI', 14))

        # 计时器
        if self._start_timestamp == 0.0:
            import time
            self._start_timestamp = time.time()
        elapsed = __import__('time').time() - self._start_timestamp
        mins, secs = int(elapsed // 60), int(elapsed % 60)
        timer_text = f'{mins:02d}:{secs:02d}'
        timer_x = CAPSULE_WIDTH - 24
        canvas.create_text(timer_x, bar_y_center,
                           text=timer_text, anchor='e',
                           fill='#64748b', font=('Consolas', 12))

    def _draw_transcribing(self, canvas: tk.Canvas) -> None:
        """绘制转写中状态"""
        cy = CAPSULE_HEIGHT // 2

        # 旋转加载圆
        self._rotation_angle += 15
        import math
        r = 10
        cx = 36
        start = math.radians(self._rotation_angle)
        extent = 270
        canvas.create_arc(cx - r, cy - r, cx + r, cy + r,
                          start=self._rotation_angle, extent=270,
                          outline='#60a5fa', style='arc', width=2)

        # "转写中"
        text_x = cx + r + 16
        canvas.create_text(text_x, cy,
                           text='转写中', anchor='w',
                           fill='#e2e8f0', font=('Microsoft YaHei UI', 14))

        # "请稍候..."
        canvas.create_text(CAPSULE_WIDTH - 24, cy,
                           text='请稍候...', anchor='e',
                           fill='#64748b', font=('Microsoft YaHei UI', 11))

    def _draw_complete(self, canvas: tk.Canvas) -> None:
        """绘制完成状态"""
        cy = CAPSULE_HEIGHT // 2

        # ✅
        canvas.create_text(30, cy,
                           text='✅', anchor='w',
                           font=('Segoe UI Emoji', 16))

        # "转写完成"
        text_len = getattr(self, '_text_length', 0)
        comp_text = f'转写完成' if text_len == 0 else f'转写完成  {text_len} 字'
        canvas.create_text(58, cy,
                           text=comp_text, anchor='w',
                           fill='#e2e8f0', font=('Microsoft YaHei UI', 14))

        # "已上屏"
        canvas.create_text(CAPSULE_WIDTH - 24, cy,
                           text='已上屏', anchor='e',
                           fill='#34d399', font=('Microsoft YaHei UI', 11))
```

- [ ] **Step 2: 提交**

```bash
git add util/client/ui/capsule.py
git commit -m "feat: add capsule overlay window with three states"
```

---

### Task 3: 在 AudioStreamManager 中暴露 RMS 音量

**Files:**
- Modify: `util/client/audio/stream.py`

- [ ] **Step 1: 在 `_audio_callback` 中计算 RMS 并写入胶囊**

在 `util/client/audio/stream.py` 的 `_audio_callback` 方法末尾（`asyncio.run_coroutine_threadsafe(...)` 之后）添加：

```python
        # 计算 RMS 音量供胶囊波动条使用
        try:
            from util.client.ui.capsule import CapsuleOverlay
            rms = float(np.sqrt(np.mean(indata ** 2)))
            CapsuleOverlay.get_instance().set_rms(rms)
        except Exception:
            pass
```

具体修改位置：在 `_audio_callback` 中第 85 行（`asyncio.run_coroutine_threadsafe` 块之后）之前插入上述代码。

- [ ] **Step 2: 提交**

```bash
git add util/client/audio/stream.py
git commit -m "feat: expose RMS volume from audio callback to capsule overlay"
```

---

### Task 4: 在 ShortcutTask 中集成胶囊状态切换

**Files:**
- Modify: `util/client/shortcut/task.py`

- [ ] **Step 1: 修改 `launch()` 方法，添加 `show_recording()` 调用**

在 `util/client/shortcut/task.py` 的 `ShortcutTask.launch()` 方法中，`self._status.start()` 之后添加：

```python
        # 显示胶囊浮窗
        try:
            from util.client.ui.capsule import CapsuleOverlay
            CapsuleOverlay.get_instance().show_recording()
        except Exception:
            pass
```

具体位置：第 83 行 `self._status.start()` 之后。

- [ ] **Step 2: 修改 `cancel()` 方法，添加 `hide()` 调用**

在 `ShortcutTask.cancel()` 方法中，`self._status.stop()` 之后添加：

```python
        # 隐藏胶囊浮窗
        try:
            from util.client.ui.capsule import CapsuleOverlay
            CapsuleOverlay.get_instance().hide()
        except Exception:
            pass
```

- [ ] **Step 3: 修改 `finish()` 方法，添加 `show_transcribing()` 调用**

在 `ShortcutTask.finish()` 方法中，`self._status.stop()` 之后添加：

```python
        # 切换到转写中状态
        try:
            from util.client.ui.capsule import CapsuleOverlay
            CapsuleOverlay.get_instance().show_transcribing()
        except Exception:
            pass
```

- [ ] **Step 4: 提交**

```bash
git add util/client/shortcut/task.py
git commit -m "feat: integrate capsule overlay state transitions into shortcut tasks"
```

---

### Task 5: 在 ResultProcessor 中集成转写完成状态

**Files:**
- Modify: `util/client/output/result_processor.py`

- [ ] **Step 1: 在识别结果输出后调用 `show_complete()`**

在 `result_processor.py` 的 `process_loop` 中，找到输出完成的位置（`get_state().set_output_text(text)` 之后，约第 317 行），添加：

```python
                # 通知胶囊浮窗转写完成
                try:
                    from util.client.ui.capsule import CapsuleOverlay
                    CapsuleOverlay.get_instance().show_complete(text_length=len(text))
                except Exception:
                    pass
```

需要先确认 `text` 变量在作用域内。查看 `process_loop` 中处理文本的代码块，在 `self.state.set_output_text(text)` 之后插入。

- [ ] **Step 2: 提交**

```bash
git add util/client/output/result_processor.py
git commit -m "feat: notify capsule overlay on transcription completion"
```

---

### Task 6: 更新 UI 模块导出

**Files:**
- Modify: `util/client/ui/__init__.py`

- [ ] **Step 1: 添加胶囊模块导出**

在 `util/client/ui/__init__.py` 末尾添加：

```python
# 5. 导出胶囊浮窗
from util.client.ui.capsule import CapsuleOverlay
```

并在 `__all__` 列表中添加 `'CapsuleOverlay'`：

```python
__all__ = [
    'logger',
    'TipsDisplay',
    'CapsuleOverlay',
    'toast',
    'toast_stream',
    'ToastMessage',
    'ToastMessageManager',
    'enable_min_to_tray',
    'stop_tray',
    'on_add_rectify_record',
    'on_add_hotword',
    'on_edit_context',
]
```

- [ ] **Step 2: 提交**

```bash
git add util/client/ui/__init__.py
git commit -m "feat: export CapsuleOverlay from client UI module"
```

---

### Task 7: 端到端手动验证

- [ ] **Step 1: 启动 server 和 client**

```bash
python core_server.py &
python core_client.py
```

- [ ] **Step 2: 测试录音状态**

按住录音快捷键（右 Ctrl），验证：
- 胶囊在屏幕底部中央弹出
- 音频波动条随说话跳动
- 计时器正常走动
- 红点 + "正在聆听..." 显示

- [ ] **Step 3: 测试转写状态**

松开录音快捷键，验证：
- 胶囊切换到"转写中"+ 旋转加载
- 转写完成后切换到"转写完成"+ 字数 + "已上屏"
- 1.5 秒后胶囊淡出消失

- [ ] **Step 4: 测试短按取消**

快速点按录音快捷键（< 0.3s），验证：
- 胶囊不显示（或闪现后立即消失）
- 无残留窗口

- [ ] **Step 5: 边界测试**

- 连续多次长按录音（不应当出现多个胶囊窗口）
- 录音中强行关闭 server（胶囊不应卡死）
```

---

## 自审清单

1. **Spec 覆盖**：三态设计（录音/转写/完成）→ Task 2 实现；音频波动条 → Task 1 + Task 3；位置底部居中 → Task 2 `_ensure_window()`；淡入淡出 → Task 2 `hide_with_fade()`；集成点 ShortcutTask → Task 4；集成点 ResultProcessor → Task 5 ✓
2. **无占位符**：全部步骤包含完整代码 ✓
3. **类型一致性**：`CapsuleOverlay` 公共接口（`show_recording`, `show_transcribing`, `show_complete`, `hide`）在各 Task 中调用一致 ✓

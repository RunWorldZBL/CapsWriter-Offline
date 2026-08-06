# 本地 Web 控制面板设计文档

日期：2026-08-05
状态：已获用户批准（第 2 轮评审修订后）

## 1. 背景与目标

CapsWriter-Offline 是一个离线语音转文字工具（客户端 + 服务端两个进程）。当前痛点：

- 光标不在输入框时，打字模式的输出"打进空气"，只能去 `年份/月份/` 的 md 归档里翻历史结果
- 修改 LLM 角色（`LLM/*.py`）和热词（`hot*.txt`）要手动找文件、用编辑器改
- 没有地方直观查看运行状态和历史记录

**目标**：客户端启动时自动打开一个本地 Web 页面，提供：

- 历史记录浏览（日记归档 + LLM 对话归档，含音频播放）
- LLM 角色与热词的在线编辑（源码式，保存即热生效）
- 运行状态与日志查看

**明确不做**（YAGNI）：

- 不做 `config_client.py` 的网页编辑（该类配置需重启进程，属被砍掉的"C 范围"）
- 不做服务启停按钮、用户认证、远程访问
- 不引入 Python Web 框架（fastapi/flask/aiohttp 均不在打包依赖中）

## 2. 关键前提（来自代码探索）

- 客户端主入口：`core/client/app.py:40` `CapsWriterClient`；资源启动挂点 `core/client/manager/mic_runner.py:28-46` `start_resources()`；统一停止在 `app.py:83` `stop()`
- 热重载能力按文件不同而不同（重要，见下表）；`config_client.py` 仅在 import 时读取，改动需重启进程（托盘"重启"菜单 `core/ui/tray.py:236` 可复用）

| 文件 | 生效方式 |
|---|---|
| `LLM/*.py` 角色文件 | **热生效**：客户端 watchdog 热重载（`core/client/llm/llm_watcher.py`） |
| `hot.txt`、`hot-rule.txt` | **热生效**：客户端 HotwordManager watchdog（`core/client/hotword/manager.py:65-68`） |
| `hot-server.txt` | **需重启服务端**：由服务端进程在 import 时读取（`config_server.py:23,75`） |
| `hot-rectify.txt` | **当前无代码引用**：编辑后无效果（遗留文件，仍允许编辑但需标注） |

- 归档格式：
  - 日记：`年份/月份/日.md`，文件头为正则提示块（`diary_writer.py:20-31`，前端原样渲染）；条目格式 `[HH:MM:SS](assets/(YYYYMMDD-HHMMSS)前缀.mp3) 识别文本`，音频路径含 `assets/` 前缀、空格经 `%20` 编码（`diary_writer.py:88-98`）
  - LLM 对话：`年份/月份/日-角色.md`，条目为 `#### [[HH:MM:SS]]((文件名.mp3)`（非标准语法，**只有文件名、无 `assets/` 前缀**；无音频时为 `#### [HH:MM:SS]`），随后 `**输入**：`、`**输出**：`（`llm_write_md.py:52-67`）
  - 音频实际位置：均为 `年份/月份/assets/(YYYYMMDD-HHMMSS)前20字.mp3`（或 WAV）
- 端口占用现状：6016（服务端 WS）、6017（UDP 广播）、6018（UDP 控制，默认关闭）。**Web 服务用 6019**
- 打包环境（`internal/`，PyInstaller one-dir）有 `websockets`、`pydantic`、`watchdog` 等，**无 Web 框架**；Python 标准库自带 `http.server`、`webbrowser`
- 打包产物为 `start_client.exe` / `start_server.exe`，构建流程见 `assets/BUILD_GUIDE.md`
- 开发机有 Node v23.6.0 / npm 10.9.2 / pnpm 11.15.1，可构建 React 前端
- **当前工作目录不是 git 仓库**，"产物纳入版本管理"指构建产物作为普通文件随项目一并分发

## 3. 架构总览

```
浏览器 (http://127.0.0.1:6019)
    │  fetch /api/*  +  静态资源
    ▼
WebServer（新增，客户端进程内独立线程，stdlib ThreadingHTTPServer）
    │  读写文件系统（带路径白名单校验）
    ▼
LLM/*.py、hot*.txt、年份/月份/归档.md、assets/*.mp3、logs/client_latest.log
    ▲
watchdog 热重载（现有机制，零改动）
```

- Web 服务跑在**客户端进程内的独立线程**，与 asyncio 主事件循环完全隔离：Web 服务崩溃/阻塞绝不影响听写主流程
- 前端是 React 构建出的**纯静态产物**，由同一 HTTP 服务托管，运行时不需要 Node
- 客户端启动完成后用标准库 `webbrowser.open('http://127.0.0.1:6019')` 自动打开页面（用户已确认每次启动都打开）
- **仅麦克风模式启动 Web 服务**：文件转录模式（`FileRunner`，`app.py:129-131`）是一次性任务，不启动 Web 服务、不打开浏览器
- `web_enabled = False` 时：不启动 Web 线程、不打开浏览器，其余行为不变

## 4. 组件划分

### 4.1 后端（Python，新增于 `core/client/web/`）

| 模块 | 职责 | 依赖 |
|---|---|---|
| `web_server.py` | `ThreadingHTTPServer` 子类与请求路由；`start()`/`stop()` 生命周期；静态文件托管 | `api_handlers`、`path_guard` |
| `api_handlers.py` | API 端点实现：文件读写、归档扫描、日志读取。只做"文件系统 ↔ JSON"转换 | `path_guard` |
| `path_guard.py` | 路径白名单校验，防目录穿越。只允许：项目根 `LLM/` 下 `.py`（排除 `__init__.py` 等 dunder 文件）、根目录 `hot*.txt`、年份目录（`\d{4}/\d{2}/`）下 `.md` 与 `assets/` 音频、`logs/` 下 `.log` | 无 |

挂点改动（最小侵入）：

- `core/client/manager/mic_runner.py` `start_resources()`：增加 `self.app.web_server.start()`（Web 服务组件挂在 app 上）
- `core/client/app.py` `__init__` 创建 `WebServer` 组件、`stop()` 里停止
- `config_client.py` 增加 `web_enabled = True`、`web_port = 6019`（改动需重启，符合该类配置现有语义）

### 4.2 前端（新增于项目根 `webui/`）

技术栈：React 18 + Vite + Ant Design 5 + CodeMirror 6。构建产物输出到 `core/client/web/static/`，产物随项目分发（最终用户无需 Node）。

页面结构（左侧 Sider 导航 + 右侧内容区，antd `Layout`）：

1. **仪表盘**：状态卡片——LLM 开关状态、角色列表及启用状态、热词数量、服务地址
2. **历史记录**：左侧年→月→文件 Tree，右侧 Markdown 渲染；LLM 对话条目按"输入/输出"卡片展示；关联音频内嵌 `<audio>` 播放器；日记文件头的正则提示块原样渲染
3. **配置编辑**：LLM 角色 / 热词两个 Tab；文件下拉选择 + CodeMirror 编辑器 + 保存按钮。**每个文件按其生效方式标注**（见 §2 表格）：热生效文件保存后提示"已保存并热生效"；`hot-server.txt` 提示"已保存，需重启服务端生效"；`hot-rectify.txt` 提示"已保存（该文件当前未被程序引用）"
4. **日志**：`client_latest.log` 尾部查看器，5 秒轮询自动滚动

## 5. API 端点

| 端点 | 方法 | 用途 | 返回 |
|---|---|---|---|
| `/api/status` | GET | 运行状态 | `{llm_enabled, roles: [{name, enabled, model}], hotword_count, port}` |
| `/api/files` | GET | 可编辑文件清单 | `{files: [{name, path, kind: 'role'\|'hotword', reload: 'hot'\|'restart-server'\|'none', size, mtime}]}` |
| `/api/file?path=` | GET | 读文件内容 | `{path, content}` |
| `/api/file` | PUT | 原子写回（临时文件 + `os.replace`） | `{ok: true, reload}` 或 `{error}` |
| `/api/archives` | GET | 归档树（扫描 `\d{4}/\d{2}/` 目录） | 嵌套树 JSON |
| `/api/archive?path=` | GET | 读归档 md 原文 | `{path, content}` |
| `/api/audio?path=` | GET | 音频文件流（`assets/` 下 mp3/wav） | 二进制，正确 Content-Type |
| `/api/logs?tail=N` | GET | 日志尾部 N 行（默认 500） | `{lines: [...]}` |

约定：

- 所有 `path` 参数先过 `path_guard` 白名单校验，失败一律 403
- 服务只绑定 `127.0.0.1`
- 错误统一 JSON：`{error: "描述"}`，附带合适的 HTTP 状态码
- `/api/status` 读取的角色/热词状态来自被 watchdog 线程热重载的对象：Web 线程直接读取当前快照，容忍热重载瞬间的短暂不一致，不加锁

## 6. 数据流

**读历史**：前端 `GET /api/archives` → 后端扫描年份目录 → 树 JSON → 用户点选 → `GET /api/archive` → md 原文 → 前端渲染。音频链接解析规则（两种格式都要支持）：

- 日记条目：`[HH:MM:SS](assets/xxx%20yyy.mp3)` —— 提取括号内路径，`%20` 解码，相对该 md 文件所在目录解析
- LLM 条目：`#### [[HH:MM:SS]]((文件名.mp3)` —— 提取 `]]((` 后的纯文件名，拼上该 md 文件同级 `assets/` 目录解析
- 解析出的路径统一转 `/api/audio?path=` 播放；解析失败（无音频条目）只显示文本

**改配置**：前端编辑 → `PUT /api/file` → 后端原子写回 → 前端按该文件的 `reload` 类型提示生效方式。**Web 层不参与重载逻辑**，热生效靠现有 watchdog。

**角色文件语法错误**：保存本身会成功（文件已写回），但 watchdog 热重载会因语法错误失败并记日志。前端在保存角色文件后追加提示"若修改未生效，请到日志页查看重载错误"。

**启动自开浏览器**：`MicRunner.start_resources()` 中 Web 服务线程启动后，轮询端口直至就绪（超时约 5 秒）再调 `webbrowser.open()`；失败仅记日志。

## 7. 错误处理

- Web 线程内所有异常兜底捕获：启动失败、端口被占用 → log warning，主流程继续
- 文件写回：先写同目录临时文件再 `os.replace`，异常时删除临时文件，原文件不丢
- 前端：API 错误统一 antd `message.error` 提示；音频加载失败不阻塞文本展示
- 自动打开浏览器失败（无默认浏览器）→ 仅记日志

## 8. 测试

- 后端：`tests/test_web_server.py`（pytest，沿用项目现有测试惯例）：
  - 各端点正常返回
  - 路径穿越防护（`../`、绝对路径、白名单外扩展名 → 403）
  - 原子写：写后可读回；模拟写失败时原文件不变
  - 端口占用时 `start()` 不抛异常、不影响调用方
- 前端：Vite 构建通过后手动走查四个页面
- 打包验证：PyInstaller 构建后 exe 启动，页面可访问（把 `static/` 加入打包 datas）

## 9. 打包与仓库

- `assets/BUILD_GUIDE.md` 构建流程不变，仅增加：PyInstaller `--add-data` 包含 `core/client/web/static/`
- React 构建产物作为普通文件随项目一并分发（当前目录非 git 仓库）；`webui/` 源码附带 `README` 说明 `pnpm install && pnpm build`
- 后端零新增第三方依赖，exe 体积基本不变

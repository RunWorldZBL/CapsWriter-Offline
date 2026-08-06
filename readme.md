# CapsWriter-Offline 增强版 (v2.6)

![demo](assets/demo.png)

> **按住 CapsLock 说话，松开就上屏。还能自动润色、分段、整理语言。**

本项目基于 [HaujetZhao/CapsWriter-Offline](https://github.com/HaujetZhao/CapsWriter-Offline)（MIT 协议）进行二次开发，在保留原有离线语音输入能力的基础上，新增了 **LLM 润色**、**本地 Web 控制面板** 和 **日记历史优化** 等功能。

原项目是一款专为 Windows 打造的离线语音输入工具，精髓在于：完全离线、响应极快、热词系统强大。本增强版在可选的前提下引入在线 LLM，让转写结果更符合书面表达习惯。

---

## ✨ 增强版核心特性

### 1. LLM 智能润色
- 识别结果自动交给 LLM 处理，清除「呃、啊、那个」等语气词
- 修正语音识别错误，根据语义重新组织语言、合理分段换行
- 预置角色：`default`（默认润色）、`小助理`、`大助理`、`翻译`
- 支持 DeepSeek、OpenAI 兼容、Moonshot、智谱、Claude、Gemini、Ollama 等 API
- 可按应用名触发不同角色，例如说「翻译 xxx」即进入翻译模式

### 2. 本地 Web 控制面板
- 客户端启动后自动打开浏览器，访问 `http://127.0.0.1:6019`
- 基于 React 18 + Vite 5 + Ant Design 5 构建
- 支持：仪表盘、配置编辑、日记历史、日志查看、文件转录归档浏览
- 历史记录按时间倒序排列，最新条目置顶
- 每条日记合并显示原始识别结果与 LLM 润色结果
- 右侧内容区独立滚动，刷新后仍停留在当前页面

### 3. 原有语音输入能力
- 按住 `CapsLock` 或鼠标侧键 `X2` 说话，松开即上屏
- 超低延迟，支持对讲机模式和单击录音模式
- 文件转录：音视频拖拽即可生成 `.srt`、`.txt`、`.json`
- 数字 ITN、热词替换、正则替换、日记归档、录音保存等原项目能力完整保留

---

## 🚀 快速开始

1. **准备环境**：安装 [VC++ 运行库](https://learn.microsoft.com/zh-cn/cpp/windows/latest-supported-vc-redist)。如需文件转录，安装 [FFmpeg](https://ffmpeg.org/download.html) 并加入 PATH。
2. **下载模型**：到原项目 [Models Release](https://github.com/HaujetZhao/CapsWriter-Offline/releases/tag/models) 下载模型，放入 `models/` 对应目录。
3. **配置 LLM**（可选）：编辑 `LLM/default.py`，填入你的 API Key，例如 DeepSeek：
   ```python
   api_key = 'sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx'
   api_url = 'https://api.deepseek.com/v1'
   model = 'deepseek-v4-flash'
   ```
4. **启动服务**：双击 `start_server.exe`。
5. **启动客户端**：双击 `start_client.exe`，客户端会自动打开 Web 控制面板。
6. **开始录音**：按住 `CapsLock` 说话即可。

> 如果不想使用 LLM 或 Web 面板，编辑 `config_client.py` 将 `llm_enabled` 或 `web_enabled` 设为 `False`。

---

## ⚙️ 个性化配置

主要配置项：

| 文件 | 说明 |
|------|------|
| `config_client.py` | 客户端配置：快捷键、LLM 开关、Web 面板端口、热词阈值等 |
| `config_server.py` | 服务端配置：模型类型、GPU 加速、日志级别等 |
| `LLM/*.py` | 各角色的 API 配置、System Prompt、输出方式 |
| `hot.txt` | 个人热词，热生效 |
| `hot-rule.txt` | 正则/等号替换规则，热生效 |
| `hot-server.txt` | 服务端全局热词，需重启服务端生效 |

---

## 💻 平台支持

目前仅保证在 **Windows 10/11 (64 位)** 下完美运行。

---

## 📚 详细文档

- [环境依赖安装说明](docs/环境依赖安装说明.md)
- [热词功能如何使用](docs/热词功能如何使用.md)
- [角色功能如何使用](docs/角色功能如何使用.md)
- [识别语言如何配置](docs/识别语言如何配置.md)
- [文件转录功能如何使用](docs/文件转录功能如何使用.md)
- [显卡加速的若干问题](docs/显卡加速的若干问题.md)
- [模型下载的若干问题](docs/模型下载的若干问题.md)
- [常见问题](docs/常见问题.md)
- [更新日志](docs/CHANGELOG.md)

---

## 🙏 致谢

- 原作者：[Haujet Zhao](https://github.com/HaujetZhao) 的 [CapsWriter-Offline](https://github.com/HaujetZhao/CapsWriter-Offline)
- 底层引擎：[Sherpa-ONNX](https://github.com/k2-fsa/sherpa-onnx)、[FunASR](https://github.com/alibaba-damo-academy/FunASR)
- LLM 支持：DeepSeek、OpenAI、Moonshot、智谱 AI、Claude、Gemini、Ollama

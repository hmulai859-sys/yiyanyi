# ScreenTranslator · 一键开关实时屏幕翻译

[中文说明](#中文说明) | [English](#english)

---

## 中文说明

**ScreenTranslator** 是一款轻量级桌面屏幕翻译工具：按下全局热键（默认 `Ctrl+Alt+T`），即可对当前前台活动窗口、鼠标框选区域或全屏内容进行截图 → 本地 OCR 识别文字及坐标 → 调用在线大模型 API 翻译 → 在透明置顶且鼠标穿透的覆盖层中将译文直接显示在原文字位置；再按一次热键即可关闭。

### 核心功能

- **一键全局热键**：默认 `Ctrl+Alt+T`，支持在设置中自定义组合键（修饰键 `Ctrl` / `Alt` / `Shift` / `Win` + 字母/数字/功能键）。
- **三种捕获模式**：
  - `active_window`：前台活动窗口（默认）
  - `region`：全屏半透明拖拽框选区域（按 `Esc` 或右键取消）
  - `fullscreen`：全屏（含多屏虚拟桌面）
- **透明置顶、鼠标穿透覆盖层**：基于 PySide6 实现（Windows 叠加 `WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE`，跨平台启用 `WA_TransparentForMouseEvents`），译文浮层不抢焦点、不遮挡下方窗口交互。
- **离线 OCR 后端**：Windows 默认使用系统内置 OCR（离线免费、免 Key），非 Windows 自动映射至 Tesseract OCR，并可选配 PaddleOCR。
- **可插拔在线翻译**：默认内置 DeepSeek（OpenAI 兼容接口），支持切换 `deepseek` / `openai` / `openai_compat` / `custom`，自由配置 `Base URL`、`Model` 与 `API Key`。
- **中文托盘与设置面板**：系统托盘图标实时展示状态与气泡提示，右键菜单支持开启/关闭翻译、打开设置与退出。

### 平台支持说明

| 平台 | 截图 | 全局热键 | 默认 OCR | 说明 |
|---|---|---|---|---|
| Windows 10 / 11 | Win32 / DWM 物理像素 | Win32 `RegisterHotKey` | Windows 内置 OCR | 主力支持平台 |
| macOS | `mss` + Quartz（点坐标） | `pynput` | Tesseract OCR | 需授予「辅助功能」与「录屏」权限 |
| Linux (X11) | `mss` | `pynput` | Tesseract OCR | 原生支持 X11；Wayland 下全局热键与选区捕获受限，建议切回 X11 或通过托盘菜单触发 |

### 安装与运行

要求 Python **3.11+**（Python 3.12 / 3.13 均已实测可用）。

> **Windows OCR 依赖说明**：Windows 内置 OCR 通过 `winsdk` 调用系统 WinRT 接口，`requirements.txt` 已按平台自动安装。实机验证：`winsdk 1.0.0b10` 在 CPython 3.12 x64 上可正常工作（`from winsdk.windows.media.ocr import OcrEngine` 导入成功、识别结果正常）。若你的环境装不上 `winsdk`，程序会在 OCR 后端初始化时给出可读错误，可改用 Tesseract 后端。

```bash
# 1. 安装核心依赖
pip install -r requirements.txt

# 或以可编辑方式安装（含开发依赖）
pip install -e ".[dev]"

# 2. 启动程序
python main.py
```

> **macOS / Linux 使用 Tesseract OCR**：请先通过系统包管理器安装 `tesseract`（如 `brew install tesseract` 或 `sudo apt install tesseract-ocr`）。  
> **可选 PaddleOCR**：如需更强的 CJK 识别，可按需安装 `pip install -e ".[paddle]"`。

### 配置说明

程序会自动在用户配置目录读写 `config.json`（首次启动若不存在则使用默认配置，若配置文件损坏会弹出提示且不会覆盖原文件）：

- **Windows**：`%APPDATA%\ScreenTranslator\config.json`
- **macOS**：`~/Library/Application Support/ScreenTranslator/config.json`
- **Linux**：`${XDG_CONFIG_HOME:-~/.config}/ScreenTranslator/config.json`

右键系统托盘图标，打开 **「设置…」** 来修改配置。`config.json` 只保存非密钥选项，例如：

```json
{
  "translator_provider": "deepseek",
  "api_base": "https://api.deepseek.com",
  "model": "deepseek-chat",
  "source_lang": "auto",
  "target_lang": "zh",
  "ocr_backend": "windows",
  "hotkey": "Ctrl+Alt+T",
  "capture_mode": "active_window"
}
```

#### API Key 存在哪里？

在「设置…」中输入 API Key 并保存。ScreenTranslator 用系统凭据库保管密钥：Windows 凭据管理器、macOS Keychain 或 Linux Secret Service。服务名是 `ScreenTranslator`，每个翻译提供商（provider）有独立的条目。重新打开设置时，密钥框保持空白；直接保存会保留原密钥，点「清除」再保存才会删除。

新保存的 `config.json` 不含 `api_key` 字段。启动时如果发现旧版明文密钥，程序会先写入凭据库，并读回核对；只有核对成功才会从旧配置中删除该字段。迁移失败时会保留原配置并提示原因。

如果系统凭据库锁定或不可用，仍可在设置中输入 API Key，然后点 **「仅本次使用」** 开始翻译。密钥和本次修改的其他设置只在当前进程中生效，不写入凭据库，也不会退回明文文件保存。程序重启后，需重新输入这个临时密钥。

### 热键与日常使用

1. 启动 `python main.py`，系统托盘出现「译」字图标。
2. 首次使用请在托盘右键菜单点击 **设置…**，填写 API Key 并保存（修改热键、OCR 后端或翻译配置后会立即热生效）。
3. 按下 `Ctrl+Alt+T`（或左键单击托盘图标）触发一次截图 → OCR → 翻译 → 覆盖层渲染。
4. 再次按下 `Ctrl+Alt+T` 立即隐藏并清空覆盖层。

### 运行测试

```bash
pytest
```

### 打包为单文件可执行程序（Windows）

```bash
pip install pyinstaller
pyinstaller --noconsole --onefile --name screen-translator main.py
```

打包产物位于 `dist/screen-translator.exe`，可在未安装 Python 的 Windows 机器上双击运行。

### 文档与架构

- 需求与验收标准：[SPEC.md](SPEC.md)
- 技术选型与模块接口：[ARCHITECTURE.md](ARCHITECTURE.md)

---

## English

**ScreenTranslator** is a lightweight desktop screen translation tool. Press a global hotkey (default `Ctrl+Alt+T`) to capture the active window, a dragged screen region, or the full screen, run local OCR with screen coordinates, translate via an online LLM API, and render translated text directly over the original text in a transparent, always-on-top, click-through overlay. Press the hotkey again to dismiss.

### Features

- **One-Key Global Hotkey**: Default `Ctrl+Alt+T`, customizable in the Settings dialog.
- **Three Capture Modes**: Active window (`active_window`), interactive drag-to-select region (`region`), and full virtual desktop (`fullscreen`).
- **Transparent Click-Through Overlay**: Built with PySide6 (`WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE` on Windows; `WA_TransparentForMouseEvents` cross-platform) so clicks pass directly to underlying windows.
- **Pluggable Online Translators**: DeepSeek (`https://api.deepseek.com`, `deepseek-chat`) by default; supports `openai`, `openai_compat`, and `custom` endpoints.
- **Offline OCR Backends**: Windows built-in OCR by default on Windows (auto-mapped to Tesseract on macOS/Linux), plus optional PaddleOCR.
- **System Tray & Settings UI**: Tray icon with status tooltips, notifications, quick toggle, and persistent JSON settings without logging API keys.

### Installation & Usage

Requires Python **3.11+** (verified on 3.11, 3.12 and 3.13).

> **Windows OCR note**: the built-in Windows OCR backend calls WinRT through `winsdk`, which `requirements.txt` installs per platform. Verified on real hardware: `winsdk 1.0.0b10` works on CPython 3.12 x64 (`from winsdk.windows.media.ocr import OcrEngine` imports and recognizes text). If `winsdk` cannot be installed, the OCR backend reports a readable error and you can switch to the Tesseract backend.

```bash
pip install -r requirements.txt
python main.py
```

Open **Settings** from the system tray menu to configure the translator, languages, hotkey, capture mode, and OCR backend.

#### Where is my API key stored?

Enter your API key in Settings. The app stores it in Windows Credential Manager, macOS Keychain, or Linux Secret Service under the service name `ScreenTranslator`, with a separate entry for each translation provider. Settings never fills the field with your saved key. Leave it untouched to keep the key, or click **Clear** and then **Save** to delete it.

New `config.json` files have no `api_key` field. On startup, the app migrates a key from an older file to the credential store. It reads the key back and checks it before removing the plaintext field. If migration fails, the app keeps the old file and shows a warning.

If the store is locked or unavailable, Settings still lets you type an API key, then click **Use for this session only**. The key and any other changes you make there apply to the current process only: they are not written to the credential store, and the app never falls back to saving keys in a plaintext file. You must re-enter the temporary key after restarting.

### Testing & Packaging

```bash
# Run tests
pytest

# Build standalone Windows executable
pyinstaller --noconsole --onefile --name screen-translator main.py
```

### License

Released under the [MIT License](LICENSE).

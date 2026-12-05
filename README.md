# ScreenTranslator · 屏幕翻译

[![CI](https://github.com/hmulai859-sys/yiyanyi/actions/workflows/ci.yml/badge.svg)](https://github.com/hmulai859-sys/yiyanyi/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)
[![Platform: Windows](https://img.shields.io/badge/platform-Windows-0078D4.svg)](#平台与-ocr)

[中文说明](#中文说明) · [English](#english)

> **yiyanyi（一眼译）** — 按一下，屏幕上的外语一眼就懂。
>
> 只改了仓库名；程序名、配置路径与凭据库服务名仍是 `ScreenTranslator`，升级不会丢配置或 API Key。

## 中文说明

按 `Ctrl+Alt+T`，把当前活动窗口里的文字翻译成中文。译文盖在原文上，鼠标仍可点击下方窗口。每次触发只截一张图，不会持续录屏，也不会跟随滚动或移动的窗口。内容变了，先关闭译文，再按一次热键重新截图。

截图和 OCR 在本机完成。**翻译服务会收到识别出的文字，不会收到截图。** 默认服务是 DeepSeek，也可以选用自己的 OpenAI 兼容服务。屏幕上有不便外发的内容时，请先切换到框选模式。

### 从源码启动

从仓库根目录运行。Windows 推荐使用 64 位 Python 3.12；项目声明的最低版本为 Python 3.11。建议使用独立的 Python 环境。

```sh
python -m pip install -r requirements.txt
python main.py
```

1. 启动后，按 `Ctrl+Alt+S` 或右键托盘的「译」字图标，打开「设置…」。选择提供商，填入该服务的 API Key，确认 API Base URL、模型和目标语言，点「保存」。
2. 切回目标窗口，按 `Ctrl+Alt+T`。也可以单击桌面的「译」字悬浮窗，或从托盘选择「开启翻译」。
3. 译文显示后，按 `Esc`、再按一次翻译热键，或单击悬浮窗关闭。若 `Esc` 已被占用或绑定为设置热键，请用翻译热键或托盘关闭。

### 捕获与操作

| 设置中的模式 | 截取范围 |
| --- | --- |
| 前台活动窗口 `active_window`（默认） | 当前可见的活动窗口，先点一下目标窗口再按翻译热键。 |
| 鼠标框选区域 `region` | 拖一个矩形，松开以识别；按 `Esc` 或单击右键取消选区。 |
| 全屏 `fullscreen` | 整个虚拟桌面，含副屏。 |

两组热键都能在设置中录制；打开设置的组合不能与翻译热键相同。悬浮窗可以拖动，拖动结束不会触发翻译；显示「…」时暂停响应点击。可在设置或托盘菜单中开关「显示悬浮窗」。托盘的「使用说明」里有热键录制方法、OCR 安装指引和故障排查步骤。

### 平台与 OCR

| 平台 | 截图和热键 | 默认 OCR 与所需环境 |
| --- | --- | --- |
| Windows 10 / 11 | Win32/DWM 取窗口边界，MSS 截图；Win32 全局热键 | `windows`：Windows 系统 OCR，需安装源语言的 OCR 组件。 |
| macOS | Quartz 取窗口边界，MSS 截图；pynput 热键 | 默认选项实际使用 Tesseract。安装引擎和语言数据；系统需允许录屏和辅助功能。 |
| Linux | MSS 截图，pynput 热键；活动窗口依赖支持 EWMH 的 X11 桌面 | 默认选项实际使用 Tesseract。请使用 X11/Xorg；Wayland 下，即使用托盘代替热键也不能解决截图限制。 |

- **Tesseract**（`tesseract`）：除 Python 包 `pytesseract` 外，还需要 PATH 中的 Tesseract 可执行程序和源语言数据。非 Windows 平台会随运行依赖安装 Python 包；Windows 改用此后端时按设置面板的指引安装。源语言为 `auto` 时，此后端按英语识别。
- **PaddleOCR**（`paddle`）：可选本地后端，不在默认安装中。按设置面板的指引安装；首次识别可能需要下载模型。

### 配置、密钥与日志

[配置示例](config.example.json)列出可写入 JSON 的全部默认值。桌面程序读取用户配置目录，而非仓库目录；没有配置时使用默认值，启动时遇到损坏的文件会提示，不会直接覆盖它。

| 平台 | 用户配置路径 |
| --- | --- |
| Windows | `%APPDATA%\ScreenTranslator\config.json`（未设置 `APPDATA` 时使用用户目录下的 `AppData\Roaming`） |
| macOS | `~/Library/Application Support/ScreenTranslator/config.json` |
| Linux | `$XDG_CONFIG_HOME/ScreenTranslator/config.json`（未设置时为 `~/.config/ScreenTranslator/config.json`） |

翻译提供商可选 `deepseek`、`openai`、`openai_compat`、`custom`，均使用 Chat Completions 接口。默认地址为 `https://api.deepseek.com`，模型为 `deepseek-chat`。请只填写信任的服务地址。

不要把密钥写进 JSON。点「保存」时，密钥按提供商分别存入系统凭据库（Windows 凭据管理器、macOS 钥匙串或 Linux Secret Service），服务名为 `ScreenTranslator`。设置不会回填已存密钥：不动输入框会保留它；点「清除」或编辑后清空输入框，再保存就会删除。旧配置里的明文密钥成功迁移到凭据库并读回核对后，程序才会移除旧字段。凭据库不可用时，输入密钥后可点「仅本次使用」；这一按钮只应用当前设置，不执行保存。

默认没有日志文件或固定日志路径。从终端运行 `python main.py`，可在标准错误输出查看日志。

### 验证状态

所有实机验收都在同一台 Windows 机器上完成。耗时是单次观测值，不是性能保证。

✅ 实机验证；⚠️ 仅有代码、单测或调用记录，实际效果未确认；❌ 未在所列环境或场景验证。

| 项目 | 状态 | 验证记录或缺口 |
| --- | --- | --- |
| Windows 10 / 11 截图路径 | ✅ | 在验收机上比对活动窗口、框选、全屏三种截图，像素差异为零。未分别验收两个 Windows 版本。 |
| Windows 内置 OCR | ✅ | `zh-Hans-CN` 识别出 5 个文本块，耗时 85 ms。 |
| 全局热键 | ✅ | 翻译、设置和 `Esc` 均通过 Win32 实际注册，并用真实按键触发。 |
| 鼠标穿透覆盖层 | ✅ | 用 `SendInput` 点击覆盖层，下方窗口收到了点击；另核对了 `GWL_EXSTYLE`。 |
| DeepSeek 官方 API | ✅ | 用真实 API Key 完成端到端翻译，耗时 797 ms。 |
| API Key 凭据存储 | ✅ | 在 Windows 实机通过 `WinVaultKeyring` 验证。 |
| macOS | ⚠️ | 已实现 Quartz、MSS 和 pynput 路径。CI 在真实 macOS runner 上跑通全部 99 个用例（含代码逻辑与降级路径），但那是无桌面会话的环境；**没有人在 Mac 桌面上验证过截图、全局热键或透明覆盖层**。 |
| Linux | ⚠️ | 已实现 X11 路径。CI 在真实 Ubuntu runner 上跑通全部 99 个用例；同样是 headless 环境，**没有人验证过桌面交互**。Wayland 不支持。 |
| PaddleOCR | ⚠️ | 单测使用 NumPy 模拟数据；未安装 `paddlepaddle` 和 `paddleocr`，也未用真实模型识别图片。 |
| Tesseract | ⚠️ | 单测覆盖代码路径；未安装系统 Tesseract 引擎实测。 |
| 第三方 OpenAI 兼容端点 | ❌ | 仅测过 DeepSeek 官方端点，未更换 Base URL 和模型并用第三方真实密钥翻译。 |
| Windows 11 托盘通知 | ⚠️ | 已确认调用 `showMessage`，且 `supportsMessages()` 返回 `true`；UI 自动化（UIA）未捕获瞬态气泡，无法据此确认是否显示。 |
| 多显示器 | ❌ | 验收机只有一块 2880×1920 屏幕，未测试副屏。 |
| 打包 EXE（A10） | ⚠️ | 已用 PyInstaller 6.22.3 打包出单文件 `screen-translator.exe`（79 MB），在本机实测能启动、热键注册成功、无报错。**但未在未装 Python 的干净 Windows 机器上运行过**，所以「免环境依赖」这一点仍然未证实。 |

### 测试和 Windows 打包

从仓库根目录安装开发依赖后运行测试。测试使用 Qt 的 offscreen 平台，不需要填真实 API Key。

```sh
python -m pip install -e ".[dev]"
python -m pytest
```

在 Windows 上，从同一开发环境构建无控制台的单文件程序：

```sh
python -m PyInstaller --noconsole --onefile --name screen-translator main.py
```

输出为 `dist/screen-translator.exe`（约 79 MB）。使用系统 OCR 仍需目标机具备相应语言组件；打包不会附送翻译服务的密钥。

> 打包产物已在本机实测能启动并注册热键，但**尚未在未安装 Python 的干净机器上验证**。若你在一台干净 Windows 上试过，欢迎反馈结果。

[需求规格（最初的 Windows 范围）](SPEC.md) · [初版架构设计](ARCHITECTURE.md) · [技术栈说明](docs/decisions-tech-stack.md) · [MIT 许可证](LICENSE)

## English

> The repository is named **yiyanyi** (一眼译, "translated at a glance"). Only the repository name changed — the application name, config path and credential-store service are still `ScreenTranslator`, so upgrading does not lose your settings or API key.

ScreenTranslator takes a single screenshot, recognizes text locally and displays the translation over the original text in a click-through overlay. It does not record the screen continuously or follow a moving window. **Your translation provider receives the recognized text, not the screenshot.** Use region selection to avoid sending unrelated text.

### Run from source

Run these commands from the repository root, preferably in a virtual environment. The project requires Python 3.11 or later; on Windows, use 64-bit Python 3.12 for the setup described here.

```sh
python -m pip install -r requirements.txt
python main.py
```

1. Press `Ctrl+Alt+S` or right-click the tray icon and choose **设置…** (Settings). Enter your provider's API key, check the base URL, model and target language, then choose **保存** (Save). The defaults are DeepSeek, `https://api.deepseek.com`, `deepseek-chat`, and translation into Chinese. `openai`, `openai_compat` and `custom` also use the Chat Completions API.
2. Focus the window you want to translate and press `Ctrl+Alt+T`. The floating **译** button and the tray menu offer the same toggle. Drag the button to move it; it ignores clicks while busy. Both shortcuts and the button's visibility can be changed in Settings.
3. Press `Esc` to dismiss a visible overlay, or toggle translation again. If Escape is unavailable or bound to Settings, use the translation shortcut or tray menu. To refresh after scrolling, dismiss the overlay and trigger a new capture.

The capture modes are `active_window` (default), `region` (drag to select; Escape or right-click cancels), and `fullscreen` (all monitors). On Windows the default `windows` backend uses system OCR and requires the OCR component for the source language. On macOS and Linux the same default selects Tesseract. Install the Tesseract executable and language data as well as the Python wrapper. With `auto` as its source language, Tesseract reads English. macOS needs Screen Recording and Accessibility permissions; Linux requires X11/Xorg, not Wayland. **使用说明** (Help) in the tray explains how to set up the optional `tesseract` and `paddle` backends. PaddleOCR may download models on first use.

See the [example config](config.example.json) for the public defaults and the [platform paths above](#配置密钥与日志) for the active config location. API keys belong in Settings, not JSON. Save stores a separate key per provider under `ScreenTranslator` in the OS credential store. Leave the field untouched to keep a saved key. Choosing **清除** (Clear), or editing the field and then erasing it, deletes the key when you save. An old plaintext key is removed only after a verified migration. If the credential store is unavailable, enter a key and choose **仅本次使用** (Use for this session only) to apply it without saving. By default the app logs to stderr, not a file; launch it from a terminal to see diagnostics.

### Verification status

All hardware checks took place on one Windows machine. Timings are individual observations, not performance guarantees.

✅ Verified on hardware; ⚠️ code, unit tests or call records only, with the user-visible result unconfirmed; ❌ not tested in the listed environment or scenario.

| Item | Status | Evidence or gap |
| --- | --- | --- |
| Windows 10 / 11 capture path | ✅ | Active window, region and full screen each matched their reference pixel for pixel on the test machine. The two Windows versions were not tested separately. |
| Windows built-in OCR | ✅ | `zh-Hans-CN` recognized 5 text blocks in 85 ms. |
| Global hotkeys | ✅ | Translation, Settings and `Esc` registered through Win32 and responded to actual key presses. |
| Click-through overlay | ✅ | The window underneath received a `SendInput` click through the overlay. The check also inspected `GWL_EXSTYLE`. |
| Official DeepSeek API | ✅ | End-to-end translation with a real API key took 797 ms. |
| API key storage | ✅ | Verified on Windows with `WinVaultKeyring`. |
| macOS | ⚠️ | The code uses Quartz, MSS and pynput. CI runs all 99 tests on a real macOS runner, covering logic and fallback paths, but that runner has no desktop session. **No one has verified capture, global hotkeys or the overlay on a real Mac desktop.** |
| Linux | ⚠️ | The code targets X11. CI runs all 99 tests on a real Ubuntu runner, again headless. **No one has verified the desktop interactions.** Wayland is not supported. |
| PaddleOCR | ⚠️ | Unit tests use synthetic NumPy data. No one installed `paddlepaddle` and `paddleocr` or ran a real model on an image. |
| Tesseract | ⚠️ | Unit tests cover the code path; no one installed and tested the system Tesseract engine. |
| Third-party OpenAI-compatible endpoints | ❌ | Only the official DeepSeek endpoint was tested. No translation used a different base URL and model with a real third-party key. |
| Windows 11 tray notification | ⚠️ | The app called `showMessage` and `supportsMessages()` returned `true`. UI Automation (UIA) did not capture the transient toast, so its appearance remains unconfirmed. |
| Multiple monitors | ❌ | The test machine had one 2880×1920 display. No secondary monitor was tested. |
| Packaged EXE (A10) | ⚠️ | PyInstaller 6.22.3 produced a single-file `screen-translator.exe` (79 MB). It starts, registers its hotkeys and logs no errors on this machine. **It has not been run on a clean Windows machine without Python**, so "no environment needed" is still unproven. |

### Tests and Windows build

```sh
python -m pip install -e ".[dev]"
python -m pytest
```

Build the Windows executable from that environment:

```sh
python -m PyInstaller --noconsole --onefile --name screen-translator main.py
```

Output: `dist/screen-translator.exe`. System OCR language components and a provider key are still required to translate using the default backend. See the [MIT License](LICENSE).

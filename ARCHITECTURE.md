# ARCHITECTURE — 技术选型与架构

## 1. 技术选型

### 推荐方案：Python 3.11 + PySide6(Qt) + 原生 Win32

- **技术栈**：Python 3.11+ / PySide6（UI + 透明置顶覆盖层）/ `ctypes` + `pywin32`（全局热键、截图）/ `winsdk` 或 `dynwinrt`（Windows 内置 OCR）/ PaddleOCR（可选 OCR 后端）/ `httpx`（在线翻译）/ PyInstaller（打包）。
- **为什么适合**：三大硬需求（全局热键、截屏、透明置顶覆盖层）在 Windows 上都有成熟方案，且 Python 生态最全；OCR 是最大难点，Python 有两条路——Windows 内置 OCR（离线、免费、免 key，[微软 dynwinrt 官方样例](https://github.com/microsoft/dynwinrt)）与 PaddleOCR（CJK 更强）；DeepSeek 是 OpenAI 兼容接口（`base_url=https://api.deepseek.com`，模型 `deepseek-chat`，[见官方 SDK 指引](https://github.com/andrewyng/context-hub)），`httpx` 直接调，天然可插拔。
- **开发难度 / 维护成本**：低。代码量小，接口清晰，AI 团队可按接口并行实现；弱点是打包体积偏大、启动略慢，个人工具可接受。
- **目标地区可用性**：中国大陆可用（DeepSeek API 直连；Windows OCR 完全离线）。
- **你自己要管的东西**：无服务器；只在本机存 API key（建议后续升级到 Windows 凭据管理器）；打包与代码签名可选。
- **主要风险**：打包 PaddleOCR 体积可达数百 MB（默认不启用，用 Windows OCR 规避）；`winsdk`/`dynwinrt` 依赖打包需注意；全局热键用 Win32 `RegisterHotKey`。

### 被否决的方案

- **方案 A：Tauri 2（Rust + Web）**——最终产品最轻量、性能最好，但 Rust 门槛高、双工具链（Rust + Node + WebView2），AI 团队多成员并行写 Rust 编译迭代慢；透明窗、热键、截图都要手接 `windows` crate，交付最慢。适合追求极致体积与性能的团队，不适合本项目快速交付。
- **方案 B：Electron（Node + Chromium）**——生态最全、全局热键 / 透明窗内置，但打包 100MB+、常驻内存高，对「一键常驻后台」小工具过重；区域 / 窗口像素级截图与 OCR 仍需原生模块，没省下原生工作量。

### 安装与构建命令

```bash
# 安装依赖
pip install -r requirements.txt
# 运行
python main.py
# 打包（绿色单文件 exe）
pyinstaller --noconsole --onefile --name screen-translator main.py
```

## 2. 模块划分

| 模块 | 职责 | 依赖 |
|---|---|---|
| `src/models` | 共享数据模型（Rect / CapturedImage / OcrResult / TranslatedBlock / Hotkey） | 无 |
| `src/capture` | 截图（窗口 / 区域 / 全屏），产出带屏幕坐标的图像 | models |
| `src/ocr` | 文本识别 + 屏幕坐标 | models |
| `src/translator` | 在线翻译 + 提供商注册表（可插拔） | models, config |
| `src/overlay` | 透明置顶、鼠标穿透覆盖层渲染 | models |
| `src/hotkey` | 全局热键注册 / 注销 | models |
| `src/config` | 配置 schema 与本地持久化 | models |
| `src/app_controller` | 主控状态机，串起以上模块 | 全部 |

依赖方向：`app_controller → (capture, ocr, translator, overlay, hotkey, config) → models`，无环。各子模块只依赖 `models`，互不依赖，可并行开发。

## 3. 数据流

```
用户按热键 (Ctrl+Alt+T)
  → HotkeyManager 回调 AppController.toggle()
  → AppController 按 capture_mode 调 CaptureBackend 截图
  → 得到 CapturedImage（bitmap + 屏幕坐标 Rect）
  → 调 OcrEngine.recognize(image, langs) → OcrResult.blocks[]（每个块含 text + 屏幕 Rect）
  → 对全部 block.text 调 Translator.translate_batch() → 译文列表
  → 组装 TranslatedBlock[]（沿用 OCR 的 rect 坐标）
  → OverlayRenderer.set_target_rect + render(blocks)
  → 覆盖层透明置顶、鼠标穿透，译文叠在原文字位置

再按热键 → toggle 关闭 → OverlayRenderer.hide
任一步异常 → 状态提示（托盘/气泡）→ 回 idle，不崩溃
```

## 4. 目录结构

```
软件开发/
├── SPEC.md
├── ARCHITECTURE.md
├── README.md
├── requirements.txt
├── main.py                       # 入口：组装各模块，启动主控
├── src/
│   ├── __init__.py
│   ├── app_controller.py         # 主控状态机
│   ├── models/
│   │   ├── __init__.py
│   │   └── types.py              # 共享数据模型
│   ├── capture/
│   │   ├── __init__.py
│   │   ├── base.py               # CaptureBackend 接口
│   │   └── win32_capture.py      # Win32 实现
│   ├── ocr/
│   │   ├── __init__.py
│   │   ├── base.py               # OcrEngine 接口
│   │   ├── windows_ocr.py        # Windows 内置 OCR
│   │   └── paddle_ocr.py         # PaddleOCR（可选）
│   ├── translator/
│   │   ├── __init__.py
│   │   ├── base.py               # Translator 接口
│   │   ├── openai_compat.py      # OpenAI 兼容实现（DeepSeek 等）
│   │   └── registry.py           # 提供商注册表
│   ├── overlay/
│   │   ├── __init__.py
│   │   └── overlay_window.py     # OverlayRenderer 接口 + Qt 实现
│   ├── hotkey/
│   │   ├── __init__.py
│   │   ├── base.py               # HotkeyManager 接口
│   │   └── win32_hotkey.py       # Win32 RegisterHotKey 实现
│   └── config/
│       ├── __init__.py
│       ├── schema.py             # AppConfig dataclass
│       └── settings.py           # ConfigStore 接口 + JSON 实现
└── tests/
    └── test_interfaces.py        # 接口签名一致性冒烟测试
```

## 5. 模块间接口约定（权威定义，见 `src/**/base.py`）

### 5.1 数据模型 `src/models/types.py`

```python
@dataclass(frozen=True)
class Rect:
    x: int; y: int; width: int; height: int      # 屏幕坐标（像素）

@dataclass
class CapturedImage:
    bitmap: bytes; width: int; height: int; rect: Rect   # bitmap 为 PNG 字节

@dataclass
class OcrBlock:
    text: str; rect: Rect

@dataclass
class OcrResult:
    blocks: list[OcrBlock]; language: str; engine: str

@dataclass
class TranslatedBlock:
    source_text: str; translated_text: str; rect: Rect   # rect 沿用 OCR 块坐标

@dataclass(frozen=True)
class Hotkey:
    modifiers: tuple[str, ...]; key: str          # 如 (("ctrl","alt"), "t")
```

### 5.2 截屏 `src/capture/base.py`

```python
class CaptureBackend(Protocol):
    name: str
    def capture_rect(self, rect: Rect) -> CapturedImage: ...
    def capture_window(self, hwnd: int) -> CapturedImage: ...
    def capture_active_window(self) -> CapturedImage: ...
```

### 5.3 OCR `src/ocr/base.py`

```python
class OcrEngine(Protocol):
    name: str
    def recognize(self, image: CapturedImage, languages: list[str]) -> OcrResult: ...
```

### 5.4 翻译 `src/translator/base.py`

```python
class Translator(Protocol):
    name: str
    def translate(self, text: str, source_lang: str, target_lang: str) -> str: ...
    def translate_batch(self, texts: list[str], source_lang: str, target_lang: str) -> list[str]: ...
```

### 5.5 覆盖层 `src/overlay/overlay_window.py`

```python
class OverlayRenderer(Protocol):
    def show(self) -> None: ...
    def hide(self) -> None: ...
    def clear(self) -> None: ...
    def set_target_rect(self, rect: Rect) -> None: ...
    def render(self, blocks: list[TranslatedBlock]) -> None: ...
```

### 5.6 全局热键 `src/hotkey/base.py`

```python
class HotkeyManager(Protocol):
    def register(self, hotkey: Hotkey, callback: Callable[[], None]) -> None: ...
    def unregister(self, hotkey: Hotkey) -> None: ...
    def unregister_all(self) -> None: ...
```

### 5.7 配置 `src/config/schema.py` + `settings.py`

```python
@dataclass
class AppConfig:
    translator_provider: str = "deepseek"
    api_base: str = "https://api.deepseek.com"
    api_key: str = ""
    model: str = "deepseek-chat"
    source_lang: str = "auto"
    target_lang: str = "zh"
    ocr_backend: str = "windows"
    hotkey: str = "Ctrl+Alt+T"
    capture_mode: str = "active_window"   # active_window | region | fullscreen

class ConfigStore(Protocol):
    def load(self) -> AppConfig: ...
    def save(self, cfg: AppConfig) -> None: ...
```

### 5.8 翻译器注册表 `src/translator/registry.py`

```python
class TranslatorRegistry:
    def register(self, name: str, factory: Callable[[AppConfig], Translator]) -> None: ...
    def get(self, name: str, cfg: AppConfig) -> Translator: ...
```

> 约定：所有坐标统一使用**屏幕坐标系**（物理像素）。各子模块只 import `src.models.types`，不得反向依赖 `app_controller`。

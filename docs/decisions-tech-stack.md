# 决策记录：技术栈

日期：2026-12-02

## 决策：采用 Python 3.11 + PySide6 + 原生 Win32

- 三大硬需求（全局热键 / 截屏 / 透明置顶覆盖层）在 Windows 上均有成熟方案，Python 生态最全。
- OCR 有两条路：Windows 内置 OCR（离线免费，`winsdk`/`dynwinrt`）与 PaddleOCR（CJK 更强，可选）。
- DeepSeek 为 OpenAI 兼容接口（`base_url=https://api.deepseek.com`，`model=deepseek-chat`），`httpx` 直接调，天然可插拔。

## 否决

- Tauri 2：Rust 门槛高、双工具链，AI 团队并行迭代慢。
- Electron：体积 100MB+、常驻内存高，对常驻后台小工具过重。

## 参考

- DeepSeek API（OpenAI 兼容）指引：https://github.com/andrewyng/context-hub
- 微软 dynwinrt OCR 样例：https://github.com/microsoft/dynwinrt
- PySide6 透明点击穿透覆盖层参考：https://github.com/1-apex/screen-draw
- Win32 RegisterHotKey 全局热键：https://github.com/GianlucaBave/murmury/issues/144

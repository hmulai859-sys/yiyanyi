# 技术栈决策：PySide6 与本机桌面接口

初始决策日期：2026-12-02。Windows 是首要目标；macOS 和 Linux/X11 使用各自的捕获与热键后端。[README](../README.md) 列出当前安装要求和平台限制。

## 窗口与捕获

PySide6 提供托盘、设置、选区、悬浮按钮和译文覆盖层。Windows 用 Win32 注册热键，通过 DWM 获取可见窗口边界，再用 MSS 读取屏幕像素。macOS 和 X11 也使用 MSS 截图，分别从 Quartz 和 X11 窗口属性获取活动窗口的边界，使用 pynput 接收热键。[平台工厂](../src/platform_factory.py)只组装后端；导入工厂不会开始截图或注册热键。

## 识别与翻译

[Windows OCR 后端](../src/ocr/windows_ocr.py)通过 WinRT 调用系统的离线文字识别，支持 PyWinRT 和 winsdk 绑定。macOS 和 Linux 默认使用 Tesseract；PaddleOCR 是可选后端。识别出的每个文字块都带有坐标。

[主控制器](../src/app_controller.py)把文字列表和语言传给翻译器，不向它传递截图。内置的[翻译器](../src/translator/openai_compat.py)用 httpx 请求 Chat Completions 接口；默认使用 DeepSeek。译文沿用原文字块的坐标，显示在点击穿透的覆盖层上。

## 为什么不选 Tauri 或 Electron

Tauri 需要维护额外的 Rust 和前端工具链；Electron 会额外引入 Chromium 运行时。两者在这个项目中仍需对接系统热键、窗口边界和 OCR。所选方案让 Qt 处理窗口交互，操作系统的差异保留在平台后端。

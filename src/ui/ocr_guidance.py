"""同一套安装步骤用于设置、使用说明和识别失败提示。"""
from __future__ import annotations

from html import escape
from importlib.util import find_spec
from shutil import which
import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QPushButton, QTextBrowser, QVBoxLayout, QWidget

PADDLE_PIP = "pip install paddlepaddle paddleocr Pillow"
TESSERACT_PIP = "pip install pytesseract Pillow"
TESSERACT_APT = "sudo apt install tesseract-ocr tesseract-ocr-chi-sim"
TESSERACT_BREW = "brew install tesseract"
TESSERACT_LANGS = "tesseract --list-langs"

GUIDES = {
    "paddle": f'''<p>在启动本程序的 Python 环境中运行：</p><p><code>{PADDLE_PIP}</code></p>
        <p>首次识别可能需要下载模型。若没有适合当前平台的安装包，请查阅
        <a href="https://www.paddleocr.ai/latest/quick_start.html">PaddleOCR 官方安装文档</a>。</p>''',
    "tesseract": f'''<p>先在启动本程序的 Python 环境中运行：<br><code>{TESSERACT_PIP}</code></p>
        <p>再按操作系统安装识别引擎：</p><ul>
        <li><b>Windows：</b>在 <a href="https://github.com/UB-Mannheim/tesseract/wiki">UB-Mannheim 安装包下载页</a>
        获取安装程序。将含 tesseract.exe 的目录添加到 PATH 后，重新启动本程序。</li>
        <li><b>macOS：</b><code>{TESSERACT_BREW}</code>；需要额外语言包时运行 <code>brew install tesseract-lang</code>。</li>
        <li><b>Debian / Ubuntu：</b><code>{TESSERACT_APT}</code>（含简体中文）。</li></ul>
        <p>也可下载 <a href="https://github.com/tesseract-ocr/tessdata_fast/raw/refs/heads/main/chi_sim.traineddata">chi_sim.traineddata</a>
        到引擎的 tessdata 目录。运行 <code>{TESSERACT_LANGS}</code>，列表应有 chi_sim；在设置里将源语言选为“中文”。</p>''',
}


def local_commands(backend: str) -> str:
    if backend == "paddle":
        return PADDLE_PIP
    commands = [TESSERACT_PIP]
    if sys.platform == "darwin":
        commands += [TESSERACT_BREW, "brew install tesseract-lang"]
    # Linux 不一定使用 apt；只复制当前系统可能执行的安装命令。
    elif sys.platform.startswith("linux") and which("apt"):
        commands.append(TESSERACT_APT)
    return "\n".join([*commands, TESSERACT_LANGS])


def missing_dependencies(backend: str) -> str:
    packages = {"PIL": "Pillow"}
    if backend == "paddle":
        packages.update(paddle="paddlepaddle", paddleocr="paddleocr", numpy="numpy")
    else:
        packages.update(pytesseract="pytesseract")
    # 只查模块，不在 GUI 线程上导入大型库、初始化模型或下载文件。
    missing = [name for module, name in packages.items() if find_spec(module) is None]
    notes = ["当前 Python 缺少：" + "、".join(missing)] if missing else []
    if backend == "tesseract" and not which("tesseract"):
        notes.append("在 PATH 中未找到 tesseract 可执行文件")
    return "；".join(notes)


class OcrInstallPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.browser = QTextBrowser(self)
        self.browser.setAccessibleName("OCR 安装说明")
        self.browser.setOpenExternalLinks(True)
        layout.addWidget(self.browser)
        self.copy_button = QPushButton("复制命令", self)
        self.copy_button.setToolTip("复制适用于当前系统的终端命令；不会执行安装。")
        self.copy_button.clicked.connect(self._copy)
        layout.addWidget(self.copy_button, alignment=Qt.AlignmentFlag.AlignLeft)
        self._backend = ""

    def set_backend(self, backend: str, error: str = ""):
        if backend not in GUIDES:
            self.hide()
            return
        self._backend = backend
        name = "PaddleOCR" if backend == "paddle" else "Tesseract"
        notes = (escape(s) for s in (error, missing_dependencies(backend)) if s)
        status = "".join(f"<p>{note}</p>" for note in notes)
        self.browser.setHtml(f"<b>{name} 安装说明</b>{status}{GUIDES[backend]}")
        self.copy_button.setText("复制命令")
        self.show()

    def _copy(self):
        QApplication.clipboard().setText(local_commands(self._backend))
        self.copy_button.setText("已复制命令")

"""托盘和设置共用的离线使用说明。"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFormLayout, QTextBrowser, QVBoxLayout, QWidget,
)

from src.ui.ocr_guidance import GUIDES

_SECTIONS = (
    ("快速开始", """<ol>
        <li>右键托盘里的“译”字图标，选择“设置…”。选好翻译提供商，填入该服务的 API Key，点“保存”。</li>
        <li>切回想翻译的窗口，按 <b>Ctrl+Alt+T</b>（默认热键）。程序截取一次屏幕，在本机识别文字，再把文字发给翻译服务。</li>
        <li>译文出现在原文位置。再按一次同一热键即可关闭。内容变了？先关闭，再按一次重新截图。</li></ol>
        <p>除了热键，也可以直接点击桌面上的“译”字悬浮窗触发翻译；不方便用键盘时，也可以用托盘菜单的“开启翻译”和“关闭翻译”。</p>"""),
    ("热键设置", """<p>点“热键（按键录制）”框，按住修饰键，再按主键并松开。例如按住 Ctrl 再按 A，会显示 <b>Ctrl+A</b>。只按修饰键不会改掉原值。</p>
        <p>可组合 Ctrl、Alt、Shift、Win（Mac 上对应 Command）；主键可选字母、数字、F1～F24、空格、方向键、Home、End 或翻页键。</p>
        <p>Esc 取消正在录制的组合，Backspace 或 Delete 清空。要使用输入框保留的按键（如 Ctrl+V、Tab），右键“手动输入…”；已有组合也可以直接粘贴。必须填入有效热键才能保存。</p>
        <p><b>打开设置热键：</b>默认 <b>Ctrl+Alt+S</b>，用于随时呼出设置面板。点“打开设置热键”录制框按下新组合键即可修改（同样支持粘贴或右键手动输入），但不能与主热键相同。</p>
        <p><b>悬浮窗按钮：</b>单击桌面上的“译”字悬浮窗即可触发或关闭翻译；按住拖动可自由移动位置（拖动结束不会触发翻译）；右键菜单可选择“隐藏悬浮窗”或“打开设置”；翻译进行中悬浮窗会置灰显示“…”并暂时禁用点击，完成后自动恢复。也可在设置面板或托盘菜单中开关“显示悬浮窗”。</p>
        <p>若提示注册失败，先用托盘菜单或悬浮窗翻译，再改用未被系统或其他程序占用的组合。避免用单个常用字母作为全局热键。</p>"""),
    ("捕获模式", """<p><b>前台活动窗口：</b>只截当前活动窗口。阅读网页或文档时，先点一下目标窗口，再按热键。</p>
        <p><b>鼠标框选区域：</b>按热键后拖出一个矩形，松开鼠标开始识别。适合一段字幕或一个表格；Esc 或右键取消。</p>
        <p><b>全屏（含副屏）：</b>截取整个桌面，包括多个显示器。适合跨窗口内容，但识别到的无关文字也可能发给翻译服务。屏幕上有敏感内容时，请用框选模式。</p>"""),
    ("OCR 后端", """<p><b>Windows 内置 OCR：</b>Windows 默认使用系统离线识别，需要对应识别语言；macOS 和 Linux 的默认选项实际使用 Tesseract。</p>
        <p><b>PaddleOCR：</b>可选的本地模型，可用于中、日、韩等文字。</p>""" + GUIDES["paddle"] +
        "<p><b>Tesseract：</b>依赖本机引擎和对应源语言的数据包。源语言为“自动检测”时，此引擎按英语识别。</p>" + GUIDES["tesseract"]),
    ("翻译配置", """<p><b>翻译提供商（provider）：</b>选择密钥所属服务。默认 DeepSeek；也可选择 OpenAI、OpenAI 兼容接口或自定义提供商。后两者需要支持 Chat Completions 接口。</p>
        <p><b>API Base URL（api_base）：</b>填写服务商的基础地址。DeepSeek 示例：<code>https://api.deepseek.com</code>，OpenAI 示例：<code>https://api.openai.com/v1</code>。不要在地址中加入密钥。</p>
        <p><b>模型名称（model）：</b>使用服务商提供的模型 ID，如 DeepSeek 的 <code>deepseek-chat</code>。切换服务后，检查地址、模型和密钥是否对应。</p>
        <p><b>源语言 / 目标语言：</b>前者是原文（也可自动判断），后者是希望看到的译文。若本地 OCR 漏字，试着指定源语言并确保已装对应语言包。</p>"""),
    ("常见问题", """<p><b>热键无反应？</b>先用托盘菜单“开启翻译”。如果菜单可用，检查是否另有实例或其他应用占用了热键；macOS 检查辅助功能权限，Linux Wayland 可改用托盘或切到 X11。</p>
        <p><b>译文位置偏移？</b>译文对应截图时的位置，不会跟随窗口移动。关闭译文后重新触发；若仍偏移，在单个显示器上框选测试，记录捕获模式和各屏缩放比例以便反馈。</p>
        <p><b>API Key 无效？</b>HTTP 401 表示认证失败。确认提供商与 API 地址匹配，重新复制该服务的有效密钥，不要带空格、换行或 Bearer 前缀。HTTP 403 则需检查权限。</p>
        <p><b>凭据库不可用？</b>先解锁系统凭据库。暂时无法解锁时，可输入密钥，点“仅本次使用”；重启后需重新输入。</p>"""),
    ("API Key 安全", """<p>保存的密钥按提供商分别存入系统凭据库：Windows 凭据管理器、macOS 钥匙串或 Linux Secret Service。新保存的 <code>config.json</code> 不含明文密钥。</p>
        <p>打开设置时，密钥框不会回填。状态为“已保存”时，不动该框就会保留原密钥；输入新密钥可替换；点“清除”再保存才会删除。</p>
        <p>“仅本次使用”不会把密钥或本次设置写入磁盘。旧版明文配置只有在密钥迁移、读回核对成功后，才会移除原字段。</p>
        <p>翻译提供商会收到识别出的原文，不会收到截图。请只填写你信任的服务地址。</p>"""),
)


class HelpDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("屏幕实时翻译 - 使用说明")
        self.resize(580, 480)
        layout = QVBoxLayout(self)
        topics = QComboBox(self)
        nav = QFormLayout()
        nav.addRow("跳至章节：", topics)
        layout.addLayout(nav)
        browser = QTextBrowser(self)
        browser.setOpenExternalLinks(True)
        browser.document().setDocumentMargin(14)
        browser.setAccessibleName("使用说明正文")
        browser.setHtml("".join(f'<h2><a name="topic{i}">{title}</a></h2>{body}'
                                for i, (title, body) in enumerate(_SECTIONS)))
        layout.addWidget(browser)
        topics.addItems([title for title, _ in _SECTIONS])
        topics.activated.connect(lambda i: browser.scrollToAnchor(f"topic{i}"))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText("关闭")
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


def show_help(parent: QWidget):
    dialog = parent.findChild(HelpDialog, options=Qt.FindChildOption.FindDirectChildrenOnly)
    if dialog is None:
        dialog = HelpDialog(parent)
    dialog.show()
    dialog.raise_()
    dialog.activateWindow()

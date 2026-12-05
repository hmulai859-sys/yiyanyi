# 移动端（Android / iOS / HarmonyOS NEXT）技术可行性评估报告

> **文档性质**：架构与产品路线决策文档（不涉及业务代码改动）  
> **评估基准**：仓库 `yiyanyi`（[GitHub](https://github.com/hmulai859-sys/yiyanyi)），分支 `task/mobile-port`，提交 `1313db5`  
> **桌面端基线**：Windows（PySide6 + Win32），透明鼠标穿透覆盖层，`99 passed` 测试基线  
> **评估日期**：2026-12-05

---

## 环境限制说明（重要）

本报告基于工作区源码实地统计与各平台官方文档调研完成。**本机未安装 Android SDK、Xcode 及 DevEco Studio，无法进行任何移动端真机或模拟器实机验证**。以下为本机环境核查命令与输出：

```powershell
foreach ($cmd in @('adb','sdkmanager','xcodebuild','hvigorw','flutter')) {
  $found = Get-Command $cmd -ErrorAction SilentlyContinue
  Write-Output ('{0}: {1}' -f $cmd, $(if ($found) { $found.Source } else { 'NOT_FOUND' }))
}
```

```text
adb: NOT_FOUND
sdkmanager: NOT_FOUND
xcodebuild: NOT_FOUND
hvigorw: NOT_FOUND
flutter: NOT_FOUND
```

因此，涉及真机运行表现、国产 Android ROM 后台弹窗限制、应用商店实际审核尺度及 HarmonyOS NEXT 受限权限审批门槛的细节，文中均明确标注「**需实测确认**」。

---

## 0. 现有代码库 `src/` 实地统计与复用率盘点

### 0.1 统计命令与原始输出

在工作区根目录 `F:\deepseek harness\软件开发`（分支 `task/mobile-port`，HEAD `1313db5`）执行以下 PowerShell 脚本，对 `src/` 下全部 38 个 `.py` 文件按平台耦合度分类统计：

```powershell
$root = (Get-Location).Path
$pure = @(
  'src\__init__.py','src\app_controller.py','src\models\__init__.py','src\models\types.py',
  'src\config\__init__.py','src\config\schema.py','src\capture\__init__.py','src\capture\base.py',
  'src\hotkey\__init__.py','src\hotkey\base.py','src\ocr\__init__.py','src\ocr\base.py','src\ocr\merge.py',
  'src\translator\__init__.py','src\translator\base.py','src\translator\cache.py','src\translator\openai_compat.py','src\translator\registry.py'
)
$desktopAdapt = @(
  'src\config\settings.py','src\config\secrets.py','src\platform_factory.py',
  'src\ocr\paddle_ocr.py','src\ocr\tesseract_ocr.py'
)
$all = Get-ChildItem -Path src -Recurse -Filter *.py | Sort-Object FullName
$sumAll = 0; $sumPure = 0; $sumAdapt = 0; $sumCoupled = 0
foreach ($f in $all) {
  $rel = $f.FullName.Substring($root.Length + 1)
  $cnt = @(Get-Content -LiteralPath $f.FullName | Where-Object { $null -ne $_ }).Count
  $sumAll += $cnt
  if ($pure -contains $rel) { $cat = 'PURE_LOGIC'; $sumPure += $cnt }
  elseif ($desktopAdapt -contains $rel) { $cat = 'DESKTOP_ADAPT_OR_LOCAL_OCR'; $sumAdapt += $cnt }
  else { $cat = 'STRONG_PLATFORM_COUPLED'; $sumCoupled += $cnt }
  Write-Output ('{0,-28} {1,4}  {2}' -f $cat, $cnt, $rel)
}
Write-Output ('TOTAL={0} | PURE_LOGIC={1} ({2:N2}%) | DESKTOP_ADAPT={3} ({4:N2}%) | STRONG_COUPLED={5} ({6:N2}%) | NON_PURE={7} ({8:N2}%)' -f $sumAll, $sumPure, (100.0*$sumPure/$sumAll), $sumAdapt, (100.0*$sumAdapt/$sumAll), $sumCoupled, (100.0*$sumCoupled/$sumAll), ($sumAll-$sumPure), (100.0*($sumAll-$sumPure)/$sumAll))
```

**实际输出：**

```text
PURE_LOGIC                      1  src\__init__.py
PURE_LOGIC                    444  src\app_controller.py
PURE_LOGIC                      1  src\capture\__init__.py
PURE_LOGIC                     27  src\capture\base.py
STRONG_PLATFORM_COUPLED        84  src\capture\cross_platform_capture.py
STRONG_PLATFORM_COUPLED        30  src\capture\win32_capture.py
PURE_LOGIC                      1  src\config\__init__.py
PURE_LOGIC                     44  src\config\schema.py
DESKTOP_ADAPT_OR_LOCAL_OCR     93  src\config\secrets.py
DESKTOP_ADAPT_OR_LOCAL_OCR    127  src\config\settings.py
PURE_LOGIC                      1  src\hotkey\__init__.py
PURE_LOGIC                     20  src\hotkey\base.py
STRONG_PLATFORM_COUPLED        42  src\hotkey\cross_platform_hotkey.py
STRONG_PLATFORM_COUPLED        80  src\hotkey\win32_hotkey.py
PURE_LOGIC                      1  src\models\__init__.py
PURE_LOGIC                     75  src\models\types.py
PURE_LOGIC                      1  src\ocr\__init__.py
PURE_LOGIC                     15  src\ocr\base.py
PURE_LOGIC                     48  src\ocr\merge.py
DESKTOP_ADAPT_OR_LOCAL_OCR     44  src\ocr\paddle_ocr.py
DESKTOP_ADAPT_OR_LOCAL_OCR     46  src\ocr\tesseract_ocr.py
STRONG_PLATFORM_COUPLED        70  src\ocr\windows_ocr.py
STRONG_PLATFORM_COUPLED         1  src\overlay\__init__.py
STRONG_PLATFORM_COUPLED       230  src\overlay\overlay_window.py
STRONG_PLATFORM_COUPLED       211  src\overlay\region_selector.py
DESKTOP_ADAPT_OR_LOCAL_OCR     40  src\platform_factory.py
PURE_LOGIC                      1  src\translator\__init__.py
PURE_LOGIC                     17  src\translator\base.py
PURE_LOGIC                     37  src\translator\cache.py
PURE_LOGIC                    108  src\translator\openai_compat.py
PURE_LOGIC                     33  src\translator\registry.py
STRONG_PLATFORM_COUPLED        12  src\ui\__init__.py
STRONG_PLATFORM_COUPLED       217  src\ui\floating_button.py
STRONG_PLATFORM_COUPLED        73  src\ui\help_dialog.py
STRONG_PLATFORM_COUPLED       129  src\ui\hotkey_edit.py
STRONG_PLATFORM_COUPLED        88  src\ui\ocr_guidance.py
STRONG_PLATFORM_COUPLED       515  src\ui\settings_dialog.py
STRONG_PLATFORM_COUPLED       192  src\ui\tray.py
TOTAL=3199 | PURE_LOGIC=875 (27.35%) | DESKTOP_ADAPT=350 (10.94%) | STRONG_COUPLED=1974 (61.71%) | NON_PURE=2324 (72.65%)
```

### 0.2 汇总与强平台耦合文件清单

| 分类 | 文件数 | 行数 | 占比 | 说明 |
| :--- | :---: | :---: | :---: | :--- |
| **无平台依赖纯逻辑** | 18 | **875** | **27.35%** | 状态机 `app_controller.py`（444）、翻译器与缓存 `translator/`（196）、数据模型 `models/types.py`（75）、段落合并 `ocr/merge.py`（48）、配置 Schema（44）及抽象 Protocol |
| **桌面适配与本地 OCR** | 5 | **350** | **10.94%** | 桌面配置路径 `config/settings.py`（127）、`keyring` 凭据库 `config/secrets.py`（93）、`platform_factory.py`（40）、`tesseract_ocr.py`（46）、`paddle_ocr.py`（44） |
| **强平台耦合（PySide6 / Win32 / mss / pynput / WinRT）** | 15 | **1,974** | **61.71%** | 见下表完整清单 |
| **总计（`src/` 全部 `.py`）** | **38** | **3,199** | **100.00%** | 非纯逻辑合计 **2,324 行（72.65%）** |

**强平台耦合文件清单（15 个文件，1,974 行）：**

| 模块 | 文件路径 | 行数 | 主要平台耦合依赖 |
| :--- | :--- | :---: | :--- |
| UI 界面 | `src/ui/settings_dialog.py` | 515 | `PySide6.QtWidgets`、`PySide6.QtCore`、`sys.platform` |
| UI 界面 | `src/ui/floating_button.py` | 217 | `PySide6.QtWidgets` / `QtGui` / `QtCore` |
| UI 界面 | `src/ui/tray.py` | 192 | `PySide6.QtWidgets.QSystemTrayIcon` |
| UI 界面 | `src/ui/hotkey_edit.py` | 129 | `PySide6`、`sys.platform == "darwin"` |
| UI 界面 | `src/ui/ocr_guidance.py` | 88 | `PySide6`、桌面 `pip`/包管理器指引 |
| UI 界面 | `src/ui/help_dialog.py` | 73 | `PySide6.QtWidgets` |
| UI 界面 | `src/ui/__init__.py` | 12 | 导出 `PySide6` UI 组件 |
| 覆盖层 | `src/overlay/overlay_window.py` | 230 | `PySide6` + Win32 `ctypes.windll.user32` 鼠标穿透 |
| 覆盖层 | `src/overlay/region_selector.py` | 211 | `PySide6` 全屏框选窗口 |
| 覆盖层 | `src/overlay/__init__.py` | 1 | 覆盖层包入口 |
| 截屏 | `src/capture/cross_platform_capture.py` | 84 | `mss`、macOS `Quartz`、Linux `Xlib` |
| 截屏 | `src/capture/win32_capture.py` | 30 | Win32 `ctypes.windll.user32` / `dwmapi` |
| 全局热键 | `src/hotkey/win32_hotkey.py` | 80 | Win32 `user32`/`kernel32` 消息循环 |
| 全局热键 | `src/hotkey/cross_platform_hotkey.py` | 42 | `pynput.keyboard`（X11/macOS） |
| 系统 OCR | `src/ocr/windows_ocr.py` | 70 | `winrt` / `winsdk`（`Windows.Media.Ocr`） |

**关键结论**：现有代码中真正无平台依赖的纯逻辑仅有 **875 行（27.35%）**，其中核心业务为状态编排（`src/app_controller.py`）、OCR 行/段合并算法（`src/ocr/merge.py`）和 OpenAI 兼容 HTTP 翻译+缓存（`src/translator/openai_compat.py`、`src/translator/cache.py`）。移动端落地不存在「直接打包复用 80% 代码」的捷径。

---

## 1. 三平台能力矩阵

围绕「一眼译」桌面端的核心能力——**截取其他 App 画面 / 在其他 App 之上绘制覆盖层 / 读取其他 App 文本**——三平台可行性对比如下：

| 核心能力 | Android | iOS | HarmonyOS NEXT |
| :--- | :--- | :--- | :--- |
| **截取其他 App 画面** | **可行（有授权与安全限制）**：`MediaProjection`（每次会话需用户授权，且需前台服务）或 API 30+ `AccessibilityService.takeScreenshot()`；`FLAG_SECURE` 界面为空白/黑屏 | **不可行（用于按需实时翻译）**：`ReplayKit` 仅面向本 App 录制或用户手动开启的 Broadcast Extension；无 `MediaProjection` 等价物；`ScreenCaptureKit` 仅限 macOS | **受限/待确认**：无 Python 运行时，应用层为 ArkTS；`AVScreenCaptureRecorder`（ArkTS）仅支持写 MP4 文件，不支持原始帧流；`ohos.permission.CAPTURE_SCREEN` 及隐私窗口受限（实际开放门槛**需实测确认**） |
| **在其他 App 之上绘制** | **可行（有权限门槛）**：需 `SYSTEM_ALERT_WINDOW` 悬浮窗权限；国产 ROM 通常额外要求「后台弹出界面」与保活设置 | **不可行**：iOS 沙盒严格禁止第三方 App 在其他 App 之上绘制悬浮窗或透明覆盖层 | **受限/待确认**：跨应用全局悬浮窗受系统严格管控，普通三方应用能否稳定覆盖其他 App **需实测确认** |
| **读取其他 App 文本** | **部分可行**：通过 `AccessibilityService` 读取视图树节点，但游戏、Canvas/Flutter 自绘界面及部分 WebView 常取不到，必须降级为截图 OCR；且 Play 审核极严 | **不可行**：无面向第三方 App 的跨应用无障碍视图树读取 API | **受限/待确认**：无障碍/跨应用文本读取权限对普通三方应用开放程度**需实测确认** |
| **综合结论** | **可行**，可完整还原「跨 App 实时屏幕翻译」核心体验 | **走不通**：**「实时翻译屏幕上别人的内容」在 iOS 上不可行**，只能退化为 App 内/分享扩展翻译 | **高成本且能力受限**：现有 Python 代码无法编译进 HAP，只能 ArkTS 重写或服务端化，且跨 App 实时覆盖能力尚**需实测确认** |

### 1.1 Android 详细依据

1. **截取其他 App 画面**：
   - **方案一：`MediaProjection`**：通过 `MediaProjectionManager.createScreenCaptureIntent()` 发起系统弹窗，每次会话必须征得用户一次性授权，并在 `onActivityResult` 后启动声明了 `FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION` 的前台服务（[MediaProjectionManager 官方文档](https://developer.android.com/reference/android/media/projection/MediaProjectionManager?auto_signin=false#1)）。Android 操作系统会在「快捷设置」中展示有效令牌并允许用户随时撤销，应用必须通过 `registerCallback` 监听 `onStop` 及时停止采集，否则只会持续拿到黑屏/静音流（[Android 录制视频和音频播放内容](https://developer.android.com/media/platform/av-capture?hl=zh-cn#1)）。系统同一时刻只允许存在一份活跃的 `MediaProjection` 会话。
   - **方案二：`AccessibilityService.takeScreenshot()`（API 30+）**：在无障碍服务 meta-data 中声明 `android.R.styleable#AccessibilityService_canTakeScreenshot` 后，可通过 `takeScreenshot(displayId, executor, callback)` 捕获指定屏幕并经 `Bitmap.wrapHardwareBuffer` 构建位图（[AccessibilityService API 文档](https://developer.android.com/reference/kotlin/android/accessibilityservice/AccessibilityService#11)）。但该方式高度依赖无障碍权限，在 Google Play 审核中风险极高。
   - **安全窗口限制**：若目标 App 窗口设置了 `WindowManager.LayoutParams.FLAG_SECURE`（银行、支付、密码管理器、DRM 视频等），截屏结果将为空白/黑屏，且设备管理员可通过 `DevicePolicyManager.setScreenCaptureDisabled` 全局禁用工作资料截屏（[保护敏感活动 - FLAG_SECURE](https://developer.android.com/security/fraud-prevention/activities?%3Bhl=ru&authuser=00&hl=zh-cn)、[Android 录制视频和音频播放内容](https://developer.android.com/media/platform/av-capture?hl=zh-cn#1)）。
2. **在其他 App 之上绘制**：
   - 需申请 `SYSTEM_ALERT_WINDOW` 权限并使用 `WindowManager` 叠加透明覆盖层；同时目标敏感窗口可通过 `HIDE_OVERLAY_WINDOWS` 隐藏非系统悬浮窗（[保护敏感活动](https://developer.android.com/security/fraud-prevention/activities?%3Bhl=ru&authuser=00&hl=zh-cn)）。
   - 国产 ROM（如 HyperOS/MIUI、ColorOS、OriginOS、MagicOS 等）往往在标准 `SYSTEM_ALERT_WINDOW` 之外，额外限制「后台弹出界面」和后台存活，需引导用户手动授权（各品牌最新系统具体路径**需实测确认**）。
3. **读取其他 App 文本**：
   - `AccessibilityService` 可遍历标准 Android `View` 节点的文本，但面对游戏引擎（Unity/Unreal）、Flutter/Skia 自绘、图片内文字以及部分自定义 WebView 时经常获取不到或坐标错位，因此**无法替代「截图 + OCR」作为兜底主链路**。

### 1.2 iOS 详细依据

1. **截取其他 App 画面**：
   - `ReplayKit` 主要用于录制或直播本 App 的画面与音频，且不支持受保护的 `AVPlayer` 内容（[Apple ReplayKit 官方文档](https://developer.apple.com/documentation/replaykit.md#1)）。即便使用 ReplayKit Broadcast Upload Extension 进行系统级屏幕广播，也必须由用户手动从控制中心或系统选择器启动、受限于极苛刻的扩展进程内存上限，无法像 Android `MediaProjection` 一样实现按需单帧截屏与无缝交互。
   - `ScreenCaptureKit` 仅适用于 macOS，iOS 无对应框架；iOS 不存在 `MediaProjection` 等价 API。
2. **在其他 App 之上绘制与读取文本**：
   - iOS 沙盒机制与 App Store 审核规则严禁第三方 App 访问容器外数据或在其他 App 画面之上绘制全局覆盖层（[App Store Review Guidelines 2.5.2 / 2.5.3](https://developer.apple.com/jp/app-store/review/guidelines/#3)）。画中画（PiP）仅限视频播放等特定场景，无法在任意 App 文本原位覆盖译文。
3. **明确结论**：**「实时翻译屏幕上别人的内容」这一产品形态在 iOS 上走不通。** iOS 端只能退化为「截屏后通过快捷指令/分享菜单传入 App 翻译」或「App 内图片/剪贴板/内置浏览器翻译」。

### 1.3 HarmonyOS NEXT 详细依据

1. **运行时与代码复用障碍**：
   - HarmonyOS NEXT 彻底剥离 AOSP，无 Python 运行时，应用层为 ArkTS（配合 C/C++ NDK），现有 Python 代码（含 `src/` 全部 3,199 行）无法直接编译进 HAP 包。
2. **截屏与权限限制**：
   - 官方 ArkTS 录屏接口 `AVScreenCaptureRecorder` 仅支持文件输出模式（`OH_CAPTURE_FILE`）并输出 MP4 文件，**无法直接获取原始帧码流**，官方明确指出其适用于对实时性要求不高的文件录制场景，且需申请后台长时任务权限 `ohos.permission.KEEP_BACKGROUND_RUNNING`（[基于 AVScreenCapture 实现屏幕录制（ArkTS）](https://developer.huawei.com/consumer/cn/doc/doccenter-capabilities/avscreencapture-screen-recording-arkts)）。
   - 若要实现实时帧捕获，需考察 Native C 侧接口或受限权限 `ohos.permission.CAPTURE_SCREEN` 的申请条件（普通商业/个人开发者是否可获批 ACL 授权**需实测确认**）；同时系统隐私模式窗口（Privacy Mode）会直接阻止截屏与录屏（[OpenHarmony Screenshot and Privacy Mode](https://github.com/openharmony-rs/openharmony-docs/blob/e42bd18a89ff75e48e3effdf3d58748376c2caec/en/application-dev/windowmanager/screenshot-and-privacy-mode.md)）。
3. **落地路径**：只有两条路——（1）用 ArkTS（+ 必要时 Native C++）彻底重写客户端；（2）将现有 Python 逻辑部署为后端 API，鸿蒙端仅做轻量原生壳。鉴于跨 App 悬浮覆盖能力在 HarmonyOS NEXT 上受限且**需实测确认**，不建议将其作为首期平台。

---

## 2. 四种方案对比与推荐决策

| 维度 | 方案 A：Android 实机版<br>（`MediaProjection` + 悬浮窗 + 可选无障碍） | 方案 B：全端退化为「App 内翻译」<br>（相册/剪贴板/分享扩展） | 方案 C：服务端化<br>（Python 做 API + 三端原生 UI） | 方案 D：分平台务实路线<br>（Android 走 A，iOS 走 B） |
| :--- | :--- | :--- | :--- | :--- |
| **实现难度** | **中高**：需原生处理 `MediaProjection`、前台服务、悬浮窗及端侧 OCR | **低**：三端均无系统级跨 App 权限障碍，常规应用开发 | **高**：除三端原生 UI 外，还需建设 API 网关、鉴权、并发、计费与运维 | **中（分阶段可控）**：先集中攻克 Android 原生核心体验，再低成本补齐 iOS 退化版 |
| **用户体验** | **优（仅 Android）**：最接近桌面端「所见即译、透明覆盖」核心价值 | **差**：每次需切出当前 App 截屏/分享，丧失「实时屏幕翻译」差异化 | **受限于端侧能力**：后端无法突破 iOS 沙盒限制，且增加网络往返与图片上传延迟 | **最佳平衡**：Android 完整保留核心卖点，iOS 提供合规可用的截屏/分享翻译体验 |
| **上架合规风险** | **中**：Play 商店对 `mediaProjection` 前台服务有声明审查；若启用无障碍则风险升为**高** | **低**：完全符合 Google Play / App Store / 华为应用市场常规审核规范 | **中（叠加隐私风险）**：屏幕截图上传云端会触发更严格的数据隐私与合规披露要求 | **可控**：Android 默认走 `MediaProjection`（不强依赖无障碍）+ APK/Play 双轨；iOS 走纯合规形态 |
| **维护成本** | **中低**：聚焦单一移动平台（Kotlin），无服务器常驻运维成本 | **低**：若用跨端框架（如 Flutter）可一套代码覆盖三端 | **高**：后端服务器费用 + 7x24 运维 + 三端 UI 同步维护，对开源/轻量项目负担重 | **中**：Android 与 iOS 两套原生代码，但纯逻辑仅 ~900 行，无重型后端运维负担 |

### 明确推荐：**方案 D（Android 走 A，iOS 走 B）**

**推荐理由：**

1. **不向平台物理限制妥协，也不为此阉割核心产品价值**：iOS 沙盒注定无法实现跨 App 实时覆盖；若为了三端体验一致选择方案 B，Android 端也会失去「一眼译」最核心的「在原画面上直接覆盖译文」卖点，沦为市面上同质化严重的拍照/选图翻译工具。
2. **避免为 875 行纯逻辑引入重型服务端（否决方案 C 作为首期方案）**：实地统计显示，`src/` 中无平台依赖的纯逻辑仅 **875 行（27.35%）**，且现有翻译层（`src/translator/openai_compat.py`）本身就是直接调用外部 OpenAI 兼容 HTTP API（BYOK 模式）。为了复用不到 900 行 Python 代码而引入服务端架构，不仅无法解决 iOS 的系统限制，还会凭空增加图片上传延迟、用户隐私顾虑与服务器运维成本。
3. **分阶段投入产出比最高**：阶段 1 集中火力做透 Android 实机版（方案 A），验证移动端真实需求；阶段 2 再以极低风险补齐 iOS 退化版（方案 B，通过系统截屏快捷指令 + Share Extension 尽量缩短操作路径）；未来若演进为商业化托管服务（统一扣费/云端大模型 OCR），再平滑叠加方案 C 的后端能力。

---

## 3. 权限与上架风险清单

### 3.1 Android（Google Play 与国内分发）

- **必需权限**：
  - `FOREGROUND_SERVICE` 与 `FOREGROUND_SERVICE_MEDIA_PROJECTION`（Android 14+ 启动 `MediaProjection` 强制要求，需在 Manifest 声明前台服务类型，见 [MediaProjectionManager](https://developer.android.com/reference/android/media/projection/MediaProjectionManager?auto_signin=false#1)）。
  - `SYSTEM_ALERT_WINDOW`（悬浮球与译文透明覆盖层）。
  - `INTERNET`（调用翻译 API）。
  - `POST_NOTIFICATIONS`（Android 13+ 展示前台服务常驻通知）。
- **可选高风险权限**：
  - `BIND_ACCESSIBILITY_SERVICE`（仅用于视图树读文本或 `takeScreenshot()` 方案）。
- **Google Play 政策要求与常见被拒原因**：
  1. **前台服务声明审核**：Android 14+ 要求在 Play Console 明确申报前台服务类型及使用场景，通常需提交演示视频证明该能力为用户主动触发的核心功能（[Google Play 前台服务要求](https://support.google.com/googleplay/android-developer/answer/13392821?authuser=0&hl=en#1)）。
  2. **无障碍 API 政策拒审（最高频雷区）**：Google Play 严格限制 `AccessibilityService` 仅用于辅助残障人士的明确场景；将无障碍用作普通屏幕翻译的截屏/取词手段极易触发政策下架或拒审（具体最新审核尺度**需实测确认**）。**规避策略**：MVP 版本**不引入** `AccessibilityService`，完全基于 `MediaProjection` + 端侧 OCR 实现。
  3. **隐私与数据安全声明**：涉及屏幕捕获，必须在隐私政策和 Data Safety 表单中明确声明截图仅在端侧做 OCR（不上传原图），仅将识别出的文本发往用户配置的翻译接口。
- **国内分发补充风险**：国产 ROM 后台杀进程与「后台弹出界面」拦截会导致悬浮窗失效，需内置分品牌权限自检引导页；另可在 GitHub Releases 提供签名 APK 作为无商店限制的开源分发渠道。

### 3.2 iOS（App Store）

- **必需权限（方案 B 退化版）**：
  - 相册读取权限（`NSPhotoLibraryUsageDescription`，用于导入截屏/图片翻译）。
  - 网络权限（调用翻译 API）。
  - App Extensions（Share Extension / Action Extension，用于从系统截屏预览或相册一键分享翻译）。
- **App Store 政策要求与常见被拒原因**：
  1. **Guideline 2.5.1 / 2.5.2 / 2.5.3**：严禁使用私有 API、严禁读写容器外其他 App 数据、严禁动态下发可执行代码、严禁干扰系统或其他 App 正常运行（[App Store Review Guidelines](https://developer.apple.com/jp/app-store/review/guidelines/#3)）。
  2. **滥用后台模式或 PiP 被拒**：试图通过「假视频画中画」强行在其他 App 上方显示翻译字幕，或滥用音频/定位后台保活，均属于常见拒审原因（**需实测确认**，切勿依赖此类灰产技巧）。
  3. **最小功能集（Guideline 4.2）**：若仅做成极简壳页面可能被以功能过于单一拒审，需确保 App 内图片翻译、历史记录、词汇/段落对照等体验完整。

### 3.3 HarmonyOS NEXT（华为应用市场）

- **潜在权限**：
  - `ohos.permission.KEEP_BACKGROUND_RUNNING`（后台长时任务，见 [AVScreenCapture 文档](https://developer.huawei.com/consumer/cn/doc/doccenter-capabilities/avscreencapture-screen-recording-arkts)）。
  - `ohos.permission.CAPTURE_SCREEN`（系统级截屏受限权限，普通应用申请 ACL 审批门槛**需实测确认**）。
  - 全局悬浮窗相关权限（开放范围与审核要求**需实测确认**）。
- **常见被拒/受阻原因**：
  1. 受限权限（ACL）未通过华为资质与场景审核，导致无法打包上架或能力被拒。
  2. 隐私模式窗口（Privacy Mode）截屏受限导致支付/聊天等场景出现空白图，若无友好提示易被判定体验缺陷。
  3. 未采用纯 ArkTS/鸿蒙原生规范或后台保活不合规。

---

## 4. 技术栈建议

### 4.1 明确结论：**PySide6 不支持 Android / iOS 生产级移动端开发**

- **明确写出：PySide6 不支持 Android / iOS。**
- 事实依据：iOS 侧 Qt for Python / PySide6 无官方可用支持；Android 侧虽然 PySide6 6.x 发行说明中存在 `pyside6-android-deploy` 交叉编译打包工具（[PySide6 Release Notes](https://doc.qt.io/qtforpython-6/release_notes/pyside6_release_notes.html)），但其定位为实验性桌面代码移植，不仅缺乏对移动端交互范式、包体积和电池优化的良好支持，更无法顺畅集成 Android `MediaProjection`、`ForegroundService`、`WindowManager` 系统悬浮窗以及端侧 ML Kit OCR。因此**彻底排除用 PySide6 移植移动端的方案**。

### 4.2 Android 技术栈对比与选型

| 技术栈 | 系统底层能力（`MediaProjection` / 悬浮窗） | 端侧 OCR 生态 | 包体积与性能 | 综合评价 |
| :--- | :--- | :--- | :--- | :--- |
| **Kotlin 原生（推荐）**<br>（Jetpack Compose + Coroutines） | **原生直调**：无缝对接 `MediaProjectionManager`、`VirtualDisplay`、`ImageReader`、`WindowManager`、`ForegroundService` | **极佳**：直连 Google ML Kit Text Recognition（离线、轻量）或 PaddleOCR Android SDK | **最优**：冷启动快、内存占用低，APK 可控在 15–30 MB | **强烈推荐**：本项目 90% 复杂度在系统层与悬浮窗，原生最稳 |
| **Flutter** | 仍需编写大量 Kotlin Platform Channel 桥接原生 Service 与悬浮窗，跨引擎渲染悬浮窗坑多 | 需通过插件桥接 ML Kit / Tesseract | 中等（自带 Skia/Impeller 引擎） | 若只做方案 B（App 内翻译）合适；做方案 A（悬浮窗实机版）得不偿失 |
| **React Native** | 同上，需重度依赖原生 Kotlin Module，后台常驻 Service 生命周期管理复杂 | 需桥接原生 SDK | 偏重（JS 运行时 + 桥接开销） | 不适合系统级截屏+悬浮窗工具类应用 |
| **Kivy（Python）** | 需借 `pyjnius` 反射调用 Android Java API，调试困难、Android 14+ 适配滞后 | 桌面 OCR 库在移动端编译困难 | 差（打包 Python 运行时，启动慢、UI 观感非原生） | **不推荐**：维护风险与体验缺陷远大于省下的 875 行代码 |

### 4.3 现有 Python 逻辑：复用还是重写？

- **结论：直接用 Kotlin 参照现有 Python 代码与 99 个单元测试重写，不内嵌 Python 运行时。**
- **取舍依据**：
  1. **代码量极小**：实测 `src/` 纯逻辑仅 **875 行**（其中核心算法 `src/ocr/merge.py` 仅 48 行、`src/translator/cache.py` 37 行、`src/translator/openai_compat.py` 108 行、`src/app_controller.py` 状态编排 444 行）。在 Kotlin 中重写并建立等价 JUnit 单元测试的工作量仅数人日。
  2. **避免嵌入式运行时包袱**：若通过 Chaquopy 等工具在 Android 中塞入 Python 解释器来复用这 875 行逻辑，会带来 30–60 MB 额外包体积、更慢的冷启动、多语言调试成本以及 16 KB 内存页/ABI 兼容维护负担，投入产出比极差。
  3. **协议层保持一致**：Kotlin 端与桌面端共用同一套配置语义（OpenAI 兼容接口、`AppConfig` 字段定义、段落合并阈值与缓存策略），并将 `tests/` 中纯逻辑测试用例迁移为跨端一致性测试集。

---

## 5. 分阶段实施建议

### 阶段 0：可行性评估与技术拍板（当前阶段）

- **目标**：完成三平台能力边界确认、现有代码复用率统计、路线与技术栈决策。
- **可验证交付物**：
  1. 本评估报告 `docs/mobile-feasibility.md`。
  2. 决策确认：采用 **方案 D（Android 走 A + iOS 走 B）**、Android 选用 **Kotlin 原生重写**、MVP 阶段不引入 `AccessibilityService`。

### 阶段 1：最小可用版本 MVP（选定平台：**Android**）

- **选定 Android 的理由**：唯一能完整实现「跨 App 实时屏幕翻译 + 透明覆盖层」核心体验的移动平台，且支持 GitHub Releases 直接分发 APK，快速验证真实用户反馈。
- **核心范围**：
  1. 基础架构：搭建独立 Android Kotlin 工程（不侵入桌面端 `src/`），迁移 `ocr/merge.py`、`translator/openai_compat.py`、`translator/cache.py` 与状态机核心逻辑及对应 JUnit 单测。
  2. 截屏与覆盖层：`ForegroundService (mediaProjection)` + `MediaProjection` 会话管理（含 `onStop` 令牌撤销处理）+ `SYSTEM_ALERT_WINDOW` 悬浮触发球与译文透明覆盖层。
  3. 端侧 OCR：接入 Google ML Kit Text Recognition（拉丁/中文/日文/韩文离线模型，支持回退自定义端点）。
  4. 异常兜底：检测 `FLAG_SECURE` 空白帧并给出明确提示；提供 OpenAI 兼容 API Key 配置页（使用 Android Keystore / EncryptedSharedPreferences 加密存储）。
- **前置条件**：配置具备 Android SDK 与至少 1 台 Android 14+ 真机的开发测试环境（当前本机缺失）。
- **可验证交付物**：
  1. 可安装的 Debug/Release 签名 APK（及 GitHub Releases 预览包）。
  2. 迁移后的核心纯逻辑 JUnit 测试报告（对齐桌面端合并、缓存、OpenAI 协议解析用例）。
  3. 真机实测报告：覆盖 Android 14+ `MediaProjection` 授权/撤销、`SYSTEM_ALERT_WINDOW` 覆盖、主流国产 ROM 权限路径以及 `FLAG_SECURE` 页面降级表现。

### 阶段 2：体验完善、上架合规与 iOS 退化版（及鸿蒙预研）

- **Android 完善与上架**：
  - 补齐区域框选（对应桌面端 `src/overlay/region_selector.py`）、自动/手动刷新节流、国产 ROM「后台弹出界面」引导页。
  - 完成 Google Play Console 前台服务（`mediaProjection`）声明材料与审核演示视频，推进正式上架。
- **iOS 退化版（方案 B）**：
  - 使用 Swift / SwiftUI 开发独立轻量客户端，提供「App 内选图翻译 + Share Extension（截屏预览一键分享翻译）+ iOS 快捷指令（一键截屏并调用翻译）」，完整遵守 App Store 审核规范。
- **HarmonyOS NEXT 评估重启条件**：
  - 仅在 DevEco Studio 与鸿蒙真机环境就绪、且社区对鸿蒙端有明确需求时，实测 `AVScreenCapture` Native 帧流及 `CAPTURE_SCREEN`/悬浮窗权限审批可行性，再决定走纯 ArkTS 原生还是轻量后端方案。
- **可验证交付物**：
  1. Android 区域框选与 ROM 适配版本 + Google Play 合规提审包与演示视频。
  2. iOS TestFlight 内测包（含 Share Extension 与快捷指令工作流）。
  3. （按需）HarmonyOS NEXT 真机 API 权限实测备忘录。

---

## 6. 参考出处汇总

- **工作区代码位置**（分支 `task/mobile-port`，提交 `1313db5`）：
  - 纯逻辑核心：`src/app_controller.py`、`src/models/types.py`、`src/config/schema.py`、`src/ocr/merge.py`、`src/translator/openai_compat.py`、`src/translator/cache.py`、`src/translator/registry.py`
  - 强平台耦合与桌面适配：`src/overlay/overlay_window.py`、`src/overlay/region_selector.py`、`src/capture/win32_capture.py`、`src/capture/cross_platform_capture.py`、`src/hotkey/win32_hotkey.py`、`src/hotkey/cross_platform_hotkey.py`、`src/ocr/windows_ocr.py`、`src/ui/*`、`src/config/secrets.py`、`src/config/settings.py`、`src/platform_factory.py`
- **Android 官方文档**：
  - [录制视频和音频播放内容（MediaProjection 令牌与 onStop / DevicePolicyManager）](https://developer.android.com/media/platform/av-capture?hl=zh-cn#1)
  - [MediaProjectionManager API 参考（FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION）](https://developer.android.com/reference/android/media/projection/MediaProjectionManager?auto_signin=false#1)
  - [AccessibilityService API 参考（takeScreenshot）](https://developer.android.com/reference/kotlin/android/accessibilityservice/AccessibilityService#11)
  - [保护敏感活动（FLAG_SECURE 与 HIDE_OVERLAY_WINDOWS）](https://developer.android.com/security/fraud-prevention/activities?%3Bhl=ru&authuser=00&hl=zh-cn)
  - [Google Play 前台服务与全屏 Intent 政策要求](https://support.google.com/googleplay/android-developer/answer/13392821?authuser=0&hl=en#1)
- **Apple / iOS 官方文档**：
  - [ReplayKit 官方文档](https://developer.apple.com/documentation/replaykit.md#1)
  - [App Store Review Guidelines（2.5 软件要求）](https://developer.apple.com/jp/app-store/review/guidelines/#3)
- **HarmonyOS NEXT / OpenHarmony 文档**：
  - [基于 AVScreenCapture 实现屏幕录制（ArkTS）](https://developer.huawei.com/consumer/cn/doc/doccenter-capabilities/avscreencapture-screen-recording-arkts)
  - [OpenHarmony Screenshot and Privacy Mode（隐私模式窗口）](https://github.com/openharmony-rs/openharmony-docs/blob/e42bd18a89ff75e48e3effdf3d58748376c2caec/en/application-dev/windowmanager/screenshot-and-privacy-mode.md)
- **Qt for Python / PySide6 文档**：
  - [PySide6 Release Notes](https://doc.qt.io/qtforpython-6/release_notes/pyside6_release_notes.html)

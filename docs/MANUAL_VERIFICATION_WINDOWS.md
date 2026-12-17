# Windows 真实后端手动验证清单

> 对应 T5.3「真实后端测试」与 O7.4「发布检查」（任务编号沿用已归档的 TODO 拆解）。
> 最后校验：2026-12-17（tiny_gui 0.22.1；新增 §5「沙箱会话里的 pytest `[WinError 5]`」）。
> 历史基线：2026-10-25（0.8.0，浮层重构后）。
> 适用环境：Windows 10/11 交互式桌面（非服务会话）。CI / 远程终端默认只跑 headless。
>
> 注：下文保留 0.8 时期的历史观测记录与组件名（`Dialog` = 现 `Modal`）。
> 0.11 的真实窗口回归结果见 [CHANGELOG](../CHANGELOG.md) 对应版本条目。

## 1. 自动化部分（可重复执行）

```powershell
# 真实窗口生命周期 / DComp 分层 / 设备丢失注入 / DPI 事件 / 资源释放
$env:TINY_GUI_REAL_WINDOW_TESTS = "1"
.venv\Scripts\python -m pytest tests/platform/test_real_backend.py -q

# 既有真实窗口冒烟（IWindow 契约 + DComp 合成提交）
.venv\Scripts\python -m pytest tests/platform/conformance/test_window_contract.py tests/platform/test_dcomp_renderer.py -q
```

等价开关：`pytest --windows-gui`。未启用时这些用例显示为 skipped，不拉长 headless 回归。

自动化已覆盖：

| 场景 | 用例 |
|:---|:---|
| 创建 → 绘制 → resize → 最小化/恢复 → 关闭 → 重建 | `TestRealWindowLifecycle` |
| DComp 脏层局部重绘、浮层移除后组表面释放 | `TestRealLayeredRendering::test_dirty_overlay_repaints_only_its_layer` |
| DComp `Commit` 注入 `DXGI_ERROR_DEVICE_REMOVED` 后下一帧重建 | `TestRealLayeredRendering::test_device_lost_injection_recovers_next_frame` |
| `WM_DPICHANGED` 事件 → 重布局 → 逻辑尺寸按总缩放换算 | `TestRealDpiSwitch` |
| 窗口销毁后 HWND / 路由表 / 渲染器窗口资源 / 工厂引用计数 | `TestRealResourceLifecycle` |

以下场景依赖真实显示器/桌面/驱动，无法在 CI 自动化，按手动步骤验证。

## 2. 手动验证步骤

### M1. DComp 分层隔离（浮层动画不重绘 base 层）

1. 以 DComp 后端启动示例：`$env:TINY_GUI_RENDERER="dcomp"; .venv\Scripts\python examples\demo_complete.py`；
2. 打开任意浮层（Select / Menu / Dialog / Tooltip），让浮层内动画或输入光标持续闪烁；
3. 使用 GPUView / PresentMon 或渲染器调试日志确认：只有浮层视觉组产生表面更新，base 组提交次数不随浮层动画增长；
4. 关闭浮层：浮层表面释放，base 层内容完整、无残影。

预期：base 层画面稳定，无整窗闪烁；关闭浮层后无残留像素。

### M2. 设备丢失与自动恢复（真实 GPU 重置）

1. 启动示例并保持窗口可见，确认日志出现 `[DComp]` 初始化成功；
2. 按 `Win + Ctrl + Shift + B` 触发显示驱动重置（或使用显卡厂商工具触发 TDR）；
3. 观察窗口：应在 1–2 帧内整窗重绘恢复，内容不丢失；
4. 在 10 秒内重复 4 次以上：日志应出现 `Layered rendering disabled`，渲染器降级 D2D 单层；
5. 重启应用后分层能力恢复（降级只在进程内有效）。

预期：前 3 次自动恢复；超过 3 次降级为单层但画面仍可用；无崩溃、无卡死。

### M3. 逐显示器 DPI 切换（Per-Monitor DPI）

前置：两块缩放比例不同的显示器（例如 100% 与 150%）。

1. 将窗口从 100% 显示器拖到 150% 显示器；
2. 检查：布局尺寸按新 DPI 重算、文本清晰不模糊、边框/圆角不变形、鼠标命中位置偏移为 0；
3. 打开 Input，确认 IME 候选窗口与光标位置对齐（不偏移到屏幕左上角）；
4. 拖回原显示器，重复检查；
5. 切换系统缩放（设置 → 显示 → 缩放）后重启应用，确认首次布局正确。

预期：跨屏拖动无闪烁/错位；IME 候选框跟随光标。

### M4. 多显示器坐标与显示器切换

1. 将窗口拖到副屏（左右/上下排列各测一次）；
2. 触发 `on_monitor_changed`（示例中打印日志），确认 `monitor_id` 变化、工作区坐标正确；
3. 对副屏执行最大化和全屏，确认铺满目标显示器而非主屏；
4. 断开副屏（或切换投影模式），确认窗口回到可用工作区且未消失。

预期：显示器事件只触发一次；全屏/最大化目标正确。

### M5. 窗口生命周期与重建

1. 连续执行 20 次：启动示例 → 最小化 → 恢复 → 关闭；
2. 每次关闭后确认任务栏无残留窗口、托盘图标已移除、进程可正常退出；
3. 在 20 次循环中观察任务管理器：GDI 对象、USER 对象数量不持续增长；
4. 同一进程内关闭窗口后重新创建窗口（示例中的重建路径或测试 `TestRealWindowLifecycle`），确认新窗口可正常绘制。

预期：GDI/USER 对象在 ±10 范围内波动；无“僵尸窗口”。

### M6. D2D 回退路径视觉一致性

1. `$env:TINY_GUI_RENDERER="d2d"; .venv\Scripts\python examples\demo_complete.py`；
2. 对照 DComp 截图检查：文字、圆角、渐变、阴影、浮层层级一致；
3. 检查 resize 时无整窗闪白（D2D 单层整窗重绘属预期）。

预期：两种后端渲染结果一致；D2D 在 Win7 兼容路径可用。

### M7. 资源泄漏（渲染器 / COM）

1. 打开任务管理器 → 详细信息，添加“GPU 专用内存”“句柄数”“线程数”列；
2. 循环创建/关闭窗口 20 次（可用 `tests/platform/test_real_backend.py::TestRealResourceLifecycle` 作为最小复现）；
3. 记录关闭前后的 Direct2D 工厂引用计数（`d2d_renderer._d2d_factory_refcount`）与句柄数；
4. 预期：最后一个渲染器 `shutdown()` 后引用计数回到基线；句柄数不随循环线性增长。

### M8. ComponentToken Phase 3 视觉回归（light / dark / compact）

Phase 3 已完成 headless 组件×主题矩阵（`tests/theme/test_component_tokens_phase3.py`）；
真实后端截图按下面步骤在 Windows 图形会话执行：

1. `uv run python examples\demo_complete.py`，切 light / dark 各截一张全窗图；
2. 按 [GUIDE §6.7](GUIDE_implementation_patterns.md#67-compact-紧凑主题antd-compactalgorithm-等价)
   注册并切紧凑主题（`Theme(SeedTokens(name="light-compact", compact=True))`），再截图；
3. 自定义组件覆盖，确认**默认视觉不变、覆盖生效**：

```python
SeedTokens(components={
    "Checkbox": {"checked_bg": "#722ed1", "border_radius": 6},
    "Tooltip": {"bg": "#1f1f1f", "font_size": 13},
    "Splitter": {"bar": "#d9d9d9", "bar_active": "#722ed1"},
    "Collapse": {"header_bg": "#fafafa", "header_bg_hover": "#f5f5f5"},
})
```

4. 对照检查：表单状态控件（Checkbox / Radio / Switch / Slider / Rate）、展示
   （Avatar / Badge / Collapse / Empty / Skeleton）、导航与反馈（Breadcrumb /
   Dropdown / Tooltip / Popover / Splitter）在三种主题下无颜色 / 圆角 / 字号跳变；
5. raw style 语义色：Table `cell_style={"color": "success"}` 与
   `row_classes={"bg_color": "warning_bg"}` 随主题切换保持一致。

预期：默认值不变；覆盖只影响目标组件；非法 token 在日志出现 warning 但界面不崩。

## 3. 判定与记录

- 任一场景失败：记录 Windows 版本、显卡型号/驱动、DPI 布局、后端（`TINY_GUI_RENDERER`）、日志片段，并在「0.8 浮层发布验证记录」补链接；
- 通过后在提交信息中注明“手动验证清单已执行（日期 / 环境）”；
- 本清单中的命令/类名可用 `grep` 在仓库中定位，文档更新时同步修改“最后校验”。

## 4. 0.8 浮层发布验证记录（2026-10-25）

**环境**：Windows 10 19045 · DComp（`TINY_GUI_RENDERER=dcomp`）· CPython 3.8.10 ·
双显示器（DISPLAY2 主屏 1920×1080 + DISPLAY1 副屏 1920×1080）· 桌面截图可用。

### 4.1 自动等价验证（已执行）

```powershell
uv run ruff check src tests examples     # 0 错误
uv run mypy src                          # 0 错误（202 文件）
uv run pytest -q                         # 5427 passed, 18 skipped
uv run pytest --windows-gui -q           # 5434 passed, 11 skipped（退出码 0）
uv run pytest tests/platform/test_real_backend.py tests/platform/test_dcomp_renderer.py -q  # 18 passed
```

| 场景 | 证据 |
|:---|:---|
| DComp 脏层局部重绘（浮层动画不重绘 base） | `TestRealLayeredRendering::test_dirty_overlay_repaints_only_its_layer` |
| 浮层移除后组表面释放 | 同上（release → token 不在 `comp.layers`）；O7.3 层清空用例 |
| 设备丢失恢复 | `test_device_lost_injection_recovers_next_frame` |
| 窗口 resize / 最小化 / 恢复 / 重建 | `TestRealWindowLifecycle` |
| `WM_DPICHANGED` 重布局 | `TestRealDpiSwitch` |
| 资源释放（HWND / 渲染器 / 工厂引用） | `TestRealResourceLifecycle` |
| 层 / 服务 / 定时器窗口关闭清理 | `tests/ui/services/test_window_services.py`、O7.3 `test_overlay_leak_regressions.py` |
| 路由页面级 / shell 级 owner | O7.3 `TestRouting`、`tests/ui/test_overlay_owner_lifecycle.py` |
| 焦点 / 捕获 / hover 校正 | O7.3 `TestFocusAndCapture`、`tests/ui/overlay/test_hit_focus.py` |

### 4.2 真实窗口像素/截图验证（已执行）

方法：真实 DComp 窗口（红色 `Color(210,40,40)` 全窗内容）→ 显示浮层/对话框 →
`ClientToScreen` 获取客户区原点 → GDI `GetPixel` 采样 + 桌面截图（BitBlt）。

| 检查 | 结果 |
|:---|:---|
| 浮层层级（modal 面板盖住 base） | 面板内 `(40,80,220)`、面板外 `(210,40,40)` → 分层合成正确 |
| release 后层表面移除 | 原面板位置恢复 `(210,40,40)`，无残影 |
| Dialog 遮罩透明度 | 修复后遮罩角 `(115,22,22)`（红色被 45% 黑遮罩压暗），非不透明黑 |
| Dialog 内容/按钮 | 截图可见标题、正文、关闭按钮、确定按钮，居中布局 |
| ESC 关闭 | `SendMessage(WM_KEYDOWN, VK_ESCAPE)` → `dialog.visible is False`，遮罩消失、base 恢复红色 |
| 窗口 resize | 500×350 → 700×450 逻辑（物理 974×629 → 1374×829）：内容铺满新客户区，无白边/残影 |
| 无边框窗口（`title_bar=False`） | 客户区 = 窗口矩形；最大化 = 所在显示器工作区；四边/四角缩放；**客户区任意位置 `WM_NCHITTEST` 不返回 `HTCAPTION`**（拖拽走 `DragArea` 事件期）；圆角最大化时取消 | `tests/platform/windows_gui/test_frameless_window.py`（`--windows-gui`） |
| 无边框窗口拖拽（事件期） | 按住 `DragArea` 拖动跟手；拖到屏幕左右边缘贴边分屏、拖到顶部最大化；拖动已最大化窗口还原；双击最大化 / 还原；拖拽结束后悬停高亮正常 | 手工（真实窗口） |
| 浮层盖住拖拽区 | 标题栏上弹出 Modal / Dropdown / Tooltip 后，浮层内容可正常 hover 与点击，窗口不移动（**0.22 修复的回归**） | headless：`tests/ui/layouts/test_drag_area.py::test_overlay_covering_area_receives_press_instead_of_drag` |
| 无边框窗口任务栏条目 / 图标 | 任务栏出现程序图标（默认 `L` 或 `icon_path` 指定图标），不是 `python.exe` 图标；最小化 / 还原正常 | 同上 + `test_frameless_declares_appwindow_for_taskbar`、`test_window_creation_ensures_taskbar_identity`（`--windows-gui`） |
| 服务视觉 | `notification` / `loading` 在 base 之上绘制白色表面；`window.overlays` 同时包含 Loading/Message/Notification 条目 |
| 示例真实窗口 | `demo_overlay_host` / `demo_dialog` / `demo_message` / `demo_notification` / `demo_select` / `demo_menu` 逐一在 DComp 真实窗口运行 0.9s，无崩溃 |

> 发现并修复的发布阻塞：`Dialog` 单组件化时遮罩 alpha 误乘 255（0.45→不透明黑）。
> 已修复为 `int(mask.a * progress)`，新增 headless 回归
> `test_mask_is_translucent_not_opaque_black`，真实窗口复测 `(115,22,22)`。

**性能复核**：`S15_anchored_scroll_200` 单轮 P99 偶发 +20~45%（绝对 3.5→4.3ms）；
连续 5 轮中位数 avg 3.081ms / p95 3.351ms / p99 3.669ms / wall 3.384ms，
对照 0.8 基线（3.063 / 3.401 / 3.508 / 3.441）无系统性回归，属滚动场景尾噪。
其余 S1/S3/S9/S11/S12/S13/S14 单轮 10% 阈值 0 回归。

### 4.3 仍需人工确认的硬件项（发布前在目标机器执行）

| 项 | 原因 | 步骤 |
|:---|:---|:---|
| 跨显示器 DPI 拖动（100% ↔ 150%） | 本机双屏同为 100%，无真实缩放差 | 按本文件 M3 在两块缩放不同的显示器间拖动窗口 |
| 真实 IME 候选窗位置 | 无交互式 IME 输入会话 | 打开 Input/Dialog 输入框，切换中文 IME，确认候选框跟随光标 |
| 设备丢失视觉恢复（真实 GPU 重置） | 自动化仅注入 `DXGI_ERROR_DEVICE_REMOVED` | 按 M2 触发显示驱动重置并观察 |
| 多显示器最大化/全屏目标 | 自动化未做实机交互 | 按 M4 在副屏最大化/全屏并断开副屏 |

以上 4 项不构成代码阻塞（逻辑/注入路径已有自动化覆盖），但发布说明中应注明
“目标机器上的人工目视项”。

### 4.4 真实窗口测试的已知噪声：第三方 IME 首机会异常

跑 `--windows-gui` 时 stderr 可能打印 `Windows fatal exception: access violation`，
但**用例全绿、退出码 0**。2026-11-27 复现排查结论：第三方输入法 TSF DLL 在窗口
show / 激活时触发 NULL 读（本例：手心输入法 3.3.0.1030，`PalmInputTSF.dll+0x8E24`，
地址 `0xC0000005`、`ExceptionInformation[0]=0`）。该异常被 IME 自身处理，不致命；
pytest 默认启用 `faulthandler`，它以 VEH 方式打印**所有首机会异常**，因此看起来像崩溃。

确认方法（三者任一即可）：

- 不经过 tiny_gui 的最小 Win32 窗口 `ShowWindow` 同样复现（与本框架无关）；
- 创建窗口前 `ImmDisableIME(-1)`，异常消失；
- `uv run pytest ... --windows-gui -q -p no:faulthandler`：噪声消失、结果不变。

处置：升级 / 更换输入法，或本地跑真实窗口用例时加 `-p no:faulthandler`（CI 无此 IME，
不要把它当代码缺陷排查）。

## 5. 沙箱会话里的 pytest `[WinError 5]`

文件沙箱会话（DSH / Codex 等以受限令牌执行命令）跑 pytest 会成批报权限错，**属环境限制，
不是代码缺陷**。2026-12-12 实测于 tiny_gui 0.21.0 / Python 3.8.20 / pytest 8.3.5。

典型表现：收集阶段 `Interrupted: N errors during collection`（点名仓库根的 `tmp*` 残留目录）、
`tmp_path` / `tmpdir` 夹具全部 ERROR、`.pytest_cache` 写不进。

**根因**：CRT 对 `mkdir(mode=0o700)` 写 owner-only 安全描述符，目录不再继承父目录的 workspace
授权项；受限令牌需要那条继承授权才能通过访问检查，于是连自建目录也读不了。pytest 全程用
`0o700`（`_pytest/tmpdir.py:134/153/163`、`tempfile.mkdtemp`），故临时目录、`--basetemp`、
`tmp_path`、`.pytest_cache` 全部命中。

判据（与目录名无关）：

| 创建方式 | 结果 |
|:---|:---|
| `os.mkdir(p, 0o700)` / `tempfile.mkdtemp()` / `Path.mkdir(mode=0o700)` | ❌ `WinError 5` |
| 模式为 `0600` / `0500` / `0701` / `0750` / `0777` | ✅ 正常 |
| 先普通建目录、再 `os.chmod(p, 0o700)`（chmod 不改 DACL） | ✅ 正常 |

> 该目录一旦建成，本进程也读不了，故 DACL 无法直接读出（`Get-Acl` / `icacls` 均拒绝）；
> 上表是行为对照的结论，不是读 DACL 的结果。

### 5.1 处置

权威基线以 **CI 或非沙箱终端**为准（`ci.yml` 在 `windows-latest` 上直接 `uv run pytest`）。
沙箱内可先按下面绕过自查，**不要改测试或断言适配**。

```powershell
# 收窄收集面（避开根目录残留目录）+ 关掉写不进的缓存
.venv\Scripts\python.exe -m pytest -o testpaths=tests -p no:cacheprovider
```

`tmp_path` / `tmpdir` 夹具还需把建目录模式补成非 `0700`。存成 `$env:TEMP\aclfix.py`（本机临时
文件，不进仓库）：

```python
import pathlib

_orig = pathlib.Path.mkdir


def _mkdir(self, mode=0o777, parents=False, exist_ok=False):
    if mode & 0o007 == 0:      # 0o700 / 0o750 等会触发 owner-only 安全描述符
        mode |= 0o007
    return _orig(self, mode=mode, parents=parents, exist_ok=exist_ok)


pathlib.Path.mkdir = _mkdir
```

```powershell
$env:PYTHONPATH = "$env:TEMP"
$bt = Join-Path $env:TEMP ("tg_bt_" + [guid]::NewGuid().ToString('N').Substring(0,8))
.venv\Scripts\python.exe -m pytest -o testpaths=tests -p no:cacheprovider -p aclfix --basetemp $bt
```

两个必踩的坑：

- `aclfix.py` 必须真的在 `$env:TEMP` 里——受限会话常把它重定向到子目录，放错位置报
  `ImportError: No module named 'aclfix'`。
- 默认 basetemp `$env:TEMP\pytest-of-<user>` 若已被 `0700` 目录污染并锁定，插件救不回来，
  必须换全新的 `--basetemp`（同一路径连跑两次没问题）。

实测：`1 failed, 11818 passed, 99 skipped, 30 errors` → `11848 passed, 99 skipped, 1 failed`。

### 5.2 无法消除的噪声：命名管道

`test_demo_clicks[examples.core.demo_background]` 必然失败：`multiprocessing.Pipe` 需要命名管道，
受限令牌不允许（栈顶 `_winapi.CreateFile` → `PermissionError`）。CI 下正常通过，本地跳过即可：

```powershell
.venv\Scripts\python.exe -m pytest -o testpaths=tests -p no:cacheprovider -p aclfix --basetemp $bt `
  --deselect "tests/example_smoke/test_demo_clicks.py::test_every_button_click_is_safe[examples.core.demo_background]"
```

得 `11848 passed, 99 skipped, 1 deselected`（退出码 0）。

### 5.3 残留目录清理

`0700` 建出的目录在受限会话里删不掉。切「完全权限」后按**不可读**筛选清理（别按名字猜）：

```powershell
$bad = Get-ChildItem -Force -Directory | Where-Object {
    $null = cmd /c "icacls `"$($_.FullName)`" 2>&1"
    $LASTEXITCODE -ne 0
}
$bad | Select-Object -ExpandProperty Name   # 先看清楚将删除什么
$bad | Remove-Item -Recurse -Force
```

这些目录从未被跟踪，清理后 `git status` 与 `.gitignore` 均无需变动。

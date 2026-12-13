# 迁移到 0.18：无边框窗口系统集成

> 适用范围：使用 `Window(title_bar=False)` 自绘标题栏，并在应用侧通过
> `SetWindowLongPtrW(GWLP_WNDPROC, ...)` 子类化窗口过程补齐
> `WM_NCCALCSIZE` / `WM_GETMINMAXINFO` / `WM_NCHITTEST` / 圆角的应用
>（例如 hc_tools 的 `gui/chrome.py`）。

0.18 起这些行为由 Windows 平台层负责，`Window(title_bar=False)` 即生效：
应用侧不再需要 `ctypes` / `hwnd` / 窗口过程子类化。

## 1. 删除应用侧的窗口过程子类化

删除类似文件（hc_tools：`gui/chrome.py`）以及在窗口挂载时调用
`WindowChrome.install()` / 卸载时 `uninstall()` 的代码。

迁移后由平台自动完成：

| 原来的自实现 | 0.18 平台行为 |
|:---|:---|
| `WM_NCCALCSIZE` 客户区铺满 | `set_title_bar_visible(False)` 自动启用 |
| `WM_GETMINMAXINFO` 最大化贴工作区 | 按窗口所在显示器 `MonitorFromWindow` + `rcWork` 计算（多屏正确） |
| `WM_NCHITTEST` 四边/四角缩放 | DPI 感知热区；最大化时自动关闭缩放、保留标题栏拖拽 |
| `WM_LBUTTONDOWN` 手动拖拽 | 改用 `set_drag_region()`：系统拖拽，带 Aero Snap / 拖到顶部最大化 |
| 双击标题栏最大化 | 窗口类启用 `CS_DBLCLKS`，`HTCAPTION` 区域由系统双击最大化 / 还原 |
| `SetWindowRgn` 圆角 | `Window(corner_radius=...)` 或 `window.corner_radius = ...` |
| 退出时恢复原窗口过程 | 不需要（平台自己持有） |

## 2. 声明标题栏拖拽区（含排除区）

> **0.22 已删除**：`set_drag_region()` / `clear_drag_region()` 在 0.22 移除，
> 静态 `HTCAPTION` 区域会吞掉盖在标题栏上的浮层事件。改用 `DragArea` 组件
> （事件期拖拽），见 [MIGRATION_0.22.md](MIGRATION_0.22.md)。本节仅作历史记录。

```python
from tiny_gui.core import Rect

# 静态矩形（逻辑像素，客户区坐标）
win.set_drag_region([Rect(0, 0, 960, 40)])

# 随布局变化：传回调，命中测试时求值
win.set_drag_region(
    lambda: [Rect(0, 0, win.width, 40)],
    exclude=titlebar.interactive_rects,   # 返回 List[Rect]：按钮 / 搜索框
)
```

- 命中拖拽区 → `WM_NCHITTEST` 返回 `HTCAPTION`，系统接管拖拽、双击最大化、
  贴边分屏；不再向 UI 派发鼠标事件。
- `exclude` 内的点保持客户区语义，标题栏按钮 / 输入框照常接收事件。
- 没有设置拖拽区时，仍可用组件级 `MOUSE_DOWN → window.start_drag()`（无 Aero Snap）。

## 3. 圆角

```python
win = Window(title="App", width=1200, height=800, title_bar=False, corner_radius=10)

win.corner_radius = 12     # 运行期修改
win.corner_radius = 0      # 直角
```

- 单位逻辑像素，按窗口 DPI 换算成物理像素；仅无边框窗口可见生效。
- 最大化 / 最小化 / 全屏时自动取消裁切，恢复普通状态后重新应用。

## 3.1 标题栏与系统边框正交（`title_bar` + `frame`）

0.18 之后 `title_bar` 只控制**系统标题栏（caption）**，系统边框独立由
`frame` 控制（对齐 Electron `frame` + `thickFrame`）。两个维度正交：

| `title_bar` | `frame` | 结果 |
|:---|:---|:---|
| `True` | `True` | 标准窗口（默认） |
| `True` | `False` | 固定尺寸对话框：有 caption，无粗边框 |
| `False` | `True` | 自绘标题栏，但保留系统缩放 / 投影 / Aero Snap（**推荐给自定义标题栏应用**） |
| `False` | `False` | 完全无装饰，客户区铺满且固定尺寸 |

```python
# 自绘标题栏但保留系统边框（无边框应用的常见形态）
win = Window(title="App", title_bar=False, frame=True, corner_radius=10)

win.frame = False          # 运行期移除系统边框 → 固定尺寸、无投影
win.set_frame_visible(True)
win.is_frame_visible()     # True
```

- **兼容性**：`frame` 默认 `True`，而 `title_bar=False` 时代码仍保留
  `WS_THICKFRAME`，因此既有 `Window(title_bar=False)` 的观感与行为**不变**。
- **能力位**：`get_capabilities().frame_control`（Windows `True` / headless `False`）。
- 无 caption 时客户区铺满由平台接管，缩放热区由 `WM_NCHITTEST` 自绘补回；
  `frame=False` 时窗口按设计变为固定尺寸，不再提供缩放。

## 4. 行为变化与注意

- `set_title_bar_visible(False)` 现在保留 `WS_MINIMIZEBOX` / `WS_MAXIMIZEBOX`，
  移除 `WS_CAPTION` / `WS_SYSMENU`；`Win+↑`、标题栏双击恢复可用。
- 窗口类启用 `CS_DBLCLKS`（进程级）：`WM_LBUTTONDBLCLK` 仍按 `MOUSE_DOWN` 处理，
  组件级双击继续由 `ClickSynthesizer` 合成，无需改代码。
- 能力位：`tiny_gui.platform.get_capabilities().frameless_chrome`
  （Windows `True` / headless `False`）。
- 旧的自实现若仍在运行，会覆盖平台处理（`SetWindowLongPtrW` 在外层），
  **升级后必须删除**，否则 `WM_GETMINMAXINFO` 等多显示器修复会被旧逻辑覆盖。

## 5. 任务栏条目与图标

无边框窗口不需要应用侧补样式，库已内置：

- **任务栏条目**：`set_title_bar_visible(False)` 自动补 `WS_EX_APPWINDOW`，
  任务栏按钮不再依赖 `WS_CAPTION` / `WS_SYSMENU` 等标题栏样式推断；恢复标题栏时
  只撤销库补的那一份（应用自行声明的 `WS_EX_APPWINDOW` 保持不变）。
- **任务栏图标**：首次创建窗口前自动补 `AppUserModelID`（按入口路径派生；应用已
  显式设置的值不覆盖）。未显式设置时 Windows 以解释器（`python.exe` /
  `pythonw.exe`）的身份给任务栏按钮取图标，窗口图标（`icon_path` / `set_icon`）不
  生效——表现为任务栏显示 Python 图标而不是程序图标。

迁移：

- 删除应用侧的 `WS_EX_APPWINDOW` 补丁（hc_tools 的
  `gui/interface.py::_ensure_taskbar_button()` 整段可删）。
- 需要固定应用身份（JumpList / 固定到任务栏的稳定分组）时，在创建窗口前调用
  `shell32.SetCurrentProcessExplicitAppUserModelID("MyCorp.MyApp")` 即可，库不会覆盖。

## 6. 验证

```bash
uv run pytest tests/platform/windows_gui/test_frameless_window.py --windows-gui
```

真实窗口用例覆盖：客户区铺满、最大化贴工作区、边框/拖拽区命中、圆角生命周期、
标题栏双击最大化、无边框窗口的 `WS_EX_APPWINDOW` 生命周期、窗口创建补
`AppUserModelID`。手工确认：任务栏出现程序图标（而不是 Python 图标），最小化 /
还原正常。

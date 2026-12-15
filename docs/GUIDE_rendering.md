# Tiny GUI 渲染流程文档

> 最后校验：2026-10-25（tiny_gui 0.7.0）
> 对应代码：`src/tiny_gui/ui/window/window_pipeline.py`、`src/tiny_gui/ui/window/window.py`、
> `src/tiny_gui/platform/rendering.py`、`src/tiny_gui/platform/windows/{renderer_factory,d2d_renderer_impl,dcomp_renderer_impl}.py`
> 架构规则见 [AGENTS.md §7 / §8](../agents.md)；动画教程见 [GUIDE_animation.md](GUIDE_animation.md)。

---

## 目录

- [1. 概述](#1-概述)
- [2. 端到端流程](#2-端到端流程)
- [3. 帧内阶段](#3-帧内阶段)
- [4. 单层渲染路径](#4-单层渲染路径)
- [5. 分层渲染路径](#5-分层渲染路径)
- [6. 设备丢失恢复与降级](#6-设备丢失恢复与降级)
- [7. 性能统计](#7-性能统计)
- [8. 常见问题](#8-常见问题)
- [9. 关键文件与符号](#9-关键文件与符号)

---

## 1. 概述

Tiny GUI 的渲染由 **逻辑像素 + 帧级批处理 + 单一渲染管线** 三部分构成：

- **逻辑像素**：组件的 `offset_x/offset_y`、`x/y`、`width/height` 全部是逻辑像素。
  渲染器在创建绘制上下文时按 `final_scale = 系统 DPI 缩放 × 窗口自定义缩放`
  把逻辑坐标换算为物理像素（`D2DGraphicsContext` 内部完成，组件无感知）。
- **帧级批处理**：同一帧内任意多次失效请求合并为一次 `WM_PAINT`；布局只在
  `Window._needs_layout` 为 True 时从根组件单次遍历。
- **单一渲染管线**：`Window` 把帧绘制委托给 `WindowRenderPipeline`
  （`src/tiny_gui/ui/window/window_pipeline.py`）。`Window` 只保留
  `_on_paint` / `request_repaint_from` / `request_layout_from` / `_layer_dirty_reports`
  等薄委托入口，帧调度标志与脏标记仍存放在窗口上。

### 1.1 两个渲染后端

| 后端 | 实现 | 绘制模型 | 选择条件 |
|:---|:---|:---|:---|
| **Direct2D（D2D）** | `D2DRenderer`（`d2d_renderer_impl.py`） | DC Render Target，单层整窗重绘 | `TINY_GUI_RENDERER=d2d`，或 DComp 不可用/初始化失败回退 |
| **DirectComposition（DComp）** | `DCompRenderer`（`dcomp_renderer_impl.py`，继承 `D2DRenderer`） | 每个视觉组一个合成表面，按脏层局部重绘 | `TINY_GUI_RENDERER=auto`（默认，Win8.1+ 且设备探测成功）或 `dcomp` |

后端由 `platform/windows/renderer_factory.py` 的 `WindowsRendererFactory` 惰性选择，
环境变量须在创建 `Window` 之前设置。两个后端共享同一套 Direct2D 文本测量、
图像解码、字体格式缓存与进程级 DComp 设备链，输出效果一致。

`IRenderer.supports_layers` 是后端能力开关：DComp 返回 True（设备丢失降级后返回
False），D2D 与 headless 默认 False。`WindowRenderPipeline` 只依据该属性选择
`paint_layers` 或 `paint_single_layer`，不直接判断后端类型。

---

## 2. 端到端流程

属性变化与动画帧走**两条不同的入帧通道**，最终都汇入同一个 `WM_PAINT`。

### 2.1 数据/交互通道（无定时器）

```
用户输入事件 / Signal 变化
    ↓
property setter（或事件回调）
    ↓
Component.request_layout() / Component.request_repaint()
    ↓
Window.request_layout_from(component) / Window.request_repaint_from(component)
    ↓
WindowRenderPipeline.request_layout_from / request_repaint_from
    ├─ supports_layers：layer_dirty_reports(component) → renderer.mark_layer_dirty(...)
    └─ 若 _painting 为 True：只挂起 _pending_repaint / _pending_needs_layout，直接返回
    ↓
Window.invalidate() → 平台窗口 invalidate_rect() → user32.InvalidateRect(hwnd, ...)
    ↓
（消息队列空闲时）WM_PAINT
    ↓
WindowsWindow 消息处理 → IRootHost.on_paint_requested(hwnd)
    ↓
Window._on_paint(hwnd) → WindowRenderPipeline.on_paint(hwnd)
```

关键点：

- `request_repaint()` **不设置** `_needs_layout`，只请求重绘；`request_layout()`
  额外把窗口 `_needs_layout` 置 True。
- 一次或多次 `InvalidateRect` 由 Windows 合并为一次 `WM_PAINT`，这是天然的帧边界。
- 绘制周期内（`Window._painting=True`）的失效请求不会立即 `InvalidateRect`
  （否则会形成 `WM_PAINT` 紧循环），而是挂起到 `_pending_repaint` /
  `_pending_needs_layout`，由帧末 `finally` 统一消费。
- 组件级入口先经 `WindowRenderPipeline.layer_dirty_reports()` 把组件归因到视觉组，
  再调用 `renderer.mark_layer_dirty()`；单层渲染器不实现 `mark_layer_dirty`，跳过。

### 2.2 动画通道（帧节拍）

```
AnimationController.forward() / AnimationManager.register(animatable)
    ↓
AnimationManager 帧循环请求失效（request_repaint / 动画 ticker）
    ↓
WindowRenderPipeline.on_paint 末尾：has_active_animations 且未挂起
    ↓
_frame_scheduled = True → IWindow.schedule_repaint()（WindowsWindow.schedule_repaint()）
    ↓
FrameClock.request()（core/frame_clock.py，首选）
    ↓
节拍线程：DwmFlush()（对齐显示器垂直同步）
    ↓
IRootHost.post_frame_callback → event_loop.post_event（线程安全，自带 wake）
    ↓
UI 事件队列：WindowsWindow._deliver_frame → _frame_timer_active = False
    ↓
Window.on_animation_timer() → _frame_scheduled = False → invalidate_rect()
    ↓
UpdateWindow → WM_PAINT
```

关键点：

- `schedule_repaint()` **无 hwnd 参数**，是 `IWindow` 的每窗口方法。
- **首选 `FrameClock`**（`core/frame_clock.py`）：请求 / 合并 / 取消 / 线程 / 状态机
  平台无关；Windows 只提供 `wait_vsync` 钩子（`platform/windows/frame_pacer.py`
  的 `DwmFlush`）与投递钩子（`IRootHost.post_frame_callback` →
  `event_loop.post_event`）。帧交付经事件队列回到 UI 线程后复位守卫、请求重绘并
  `UpdateWindow` 同步出帧；**不再使用私有窗口消息**。帧间隔与刷新率一致（实测
  60Hz 下 16.5~16.8ms），**绘制耗时不再叠加到帧周期**（只要落在刷新周期内）。
  线程空闲时阻塞在条件变量上，零 CPU；窗口销毁时 `stop()`。
- **回退路径**：`DwmFlush` 不可用或 `TINY_GUI_FRAME_CLOCK=timer` 时退回
  `SetTimer` + `WM_TIMER`：帧间隔由 `GetDeviceCaps(VREFRESH)` 计算（0/1 回退 60Hz）。
  该路径受系统时钟节拍（默认 15.6ms）量化，16ms 定时器实际在 15.6/31.2ms 跳变，
  只作降级兜底。
- `WindowsWindow.schedule_repaint()` 内部用 `_frame_timer_active` 防重复：
  已有帧在途时直接返回；节拍器按「请求 → 待 vsync → 投递」状态机合并重复请求，
  `cancel()` 可撤销尚未投递的一帧（动画结束/最小化）；`stop_animation_timer()`
  之后残留的帧交付按 `_frame_timer_active` 丢弃。
- `Window._frame_scheduled` 是窗口级防重入标志（对齐 Flutter `_hasScheduledFrame`）；
  帧交付到达后由 `Window.on_animation_timer()` 复位并请求重绘。
- 没有活跃动画时 `on_paint` 调用 `IWindow.stop_animation_timer()` 停止帧调度。
- 最小化时 `WindowRenderPipeline.suspend_frame_loop()` 停止帧循环，恢复/最大化时
  `resume_frame_loop()` 在仍有活跃动画且无在途帧时重新调度。
- 性能调试开关（`platform/hints.py`，程序化覆盖 > 环境变量）：
  `TINY_GUI_FRAME_CLOCK=auto|vsync|timer` 切换帧时钟；`TINY_GUI_BITMAP_CACHE=0|1`
  关闭离屏位图缓存（阴影 / SVG 回退逐层直绘）。

---

## 3. 帧内阶段

`WindowRenderPipeline.on_paint(hwnd)` 按 Flutter `SchedulerBinding` 的三阶段组织：

```
TRANSIENT   ：AnimationManager 作为 transient callback 推进动画
              scheduler.handle_begin_frame(delta)
PERSISTENT  ：布局 + 绘制
              scheduler.set_persistent_phase()
              └─ paint_single_layer / paint_layers
POST_FRAME  ：scheduler.handle_end_frame()
```

完整步骤：

1. **重入保护**：`if window._painting: return`，随后置 `_painting = True`。
2. **delta 计算**：用 `time.perf_counter()` 计算帧间隔，默认 0.016s；该调用不受
   性能统计开关门控（动画推进必需），并写入 `AnimationManager._last_frame_time`。
3. **TRANSIENT**：`scheduler.handle_begin_frame(delta)` 执行 transient 回调
   （`AnimationManager._process_frame` 已注册为 transient callback）。
4. **强制重测**：`_force_remeasure` 为 True 时清空组件测量缓存
   （DPI / 主题 / 自定义缩放变化后由相关入口置位）。
5. **客户区与逻辑尺寸**：`renderer.get_client_rect(hwnd)` 得到物理客户区，
   除以 `dpi_scale × window._scale_factor` 得到逻辑宽高；尺寸变化时更新
   `window.width/height`、置 `_needs_layout=True`、调用 `_notify_resize`。
6. **绘制分支**：`renderer_supports_layers()` 为 True 走 `paint_layers`，
   否则走 `paint_single_layer`。
7. **续帧/停帧**：有活跃动画且未挂起时按 §2.2 调度下一帧；否则复位
   `_frame_scheduled=False` 并停止动画定时器。
8. **性能统计**（仅 `_enable_perf_stats=True`）：记录各阶段耗时与组件绘制耗时，
   `perf_stats.record_render_frame(...)` / `print_frame_report(...)`。
9. **finally**：复位 `_painting` 与 `_paint_clip_size`；消费挂起的重布局/重绘标记。
   若 `_frame_scheduled` 仍为 True，不再补 `invalidate`（下一帧已由 `WM_TIMER`
   排定）；只有动画结束帧与非动画场景才补 `invalidate_rect()`，保证终值上屏。

`Window._paint_clip_size` 在绘制前写入逻辑窗口尺寸，作为 `Component.paint()`
视口剔除的可见区；绘制结束后清空。

---

## 4. 单层渲染路径

`WindowRenderPipeline.paint_single_layer(hwnd, enable_perf, timings, render_times)`
用于 `renderer.supports_layers == False`（D2D、headless、DComp 降级后）。

```
context = renderer.begin_paint(hwnd)          # D2D：DC Render Target 绑定客户区 DC
context.clear(window._get_bg_color())         # 窗口背景色（主题 token 缓存为 Color）
if window._needs_layout:
    window.layout(BoxConstraints.tight(window.width, window.height))
    window._needs_layout = False
    window.update_absolute_position(force=True)
window._paint_clip_size = (window.width, window.height)
for child in window._children:                # 唯一直接子组件是 OverlayHost
    child.paint(context)
renderer.end_paint(hwnd, context)             # 结束绘制并提交
```

要点：

- **布局**：`Window.layout(constraints)` 是唯一入口，根约束为
  `BoxConstraints.tight(逻辑窗口宽, 逻辑窗口高)`；布局后必须
  `update_absolute_position(force=True)` 强制刷新整棵树的绝对坐标
  （`set_bounds_internal` 的脏标记覆盖不了"父组件移动、子 offset 未变"的场景）。
- **绘制顺序**：`OverlayHost` 自己是唯一内容根，按
  `BaseLayer → 条目插入序` 绘制；窗口只遍历这一层。
- **清屏**：背景色来自 `window._get_bg_color()`（`theme_manager.current_theme.bg_container`，
  按 `Color` 相等性缓存，主题切换自动失效）。
- **异常隔离**：绘制异常被捕获并记录，随后尝试恢复背景色，`finally` 中始终
  `end_paint`，避免 `WM_PAINT` 反复触发。
- **D2D 细节**：`begin_paint` 内 `BeginPaint` + `BindDC`；客户区尺寸/系统 DPI
  变化会重建 Render Target，并同步释放旧画刷与位图缓存（资源域绑定）。
- **端绘制**：`end_paint` 调用 `EndDraw`；`D2DERR_RECREATE_TARGET` /
  `D2DERR_WRONG_RESOURCE_DOMAIN`（resize/DPI 变化的预期状态）或设备丢失错误会
  释放 RT、清空位图缓存并 `InvalidateRect`，下一帧重建后重绘。

---

## 5. 分层渲染路径

`WindowRenderPipeline.paint_layers(hwnd, enable_perf, timings, render_times)` 用于
`renderer.supports_layers == True`（DComp）。窗口层只负责**布局、视觉组声明、
逐组绘制循环与清屏色选择**；表面生命周期、脏状态、脏区合并、部分更新与
合成提交全部由渲染器内部管理。

### 5.1 视觉组声明

`OverlayHost._visual_layers()`（宿主内部查询）返回自底向上的列表
（ADR 0005：视觉组 = 条目）：

```
[(BASE_LAYER, base_layer), (entry_1, entry_1), (entry_2, entry_2), ...]
```

- `BASE_LAYER` 恒为第一个，承载内容区；
- 每个**可见条目**对应一个 token（条目根组件自身），顺序 = 条目插入序；
  条目内多个子组件共享同一 token，按条目内树序绘制；
- 隐藏条目（组件级 hide / release 保留实例）**不在**本帧列表中，其表面由渲染器
  回收（再次显示时重建）；
- **嵌套宿主不是独立视觉组**：其内容与条目都随外层内容绘制，归因到外层条目根；
  嵌套宿主位于根内容区时归 `BASE_LAYER`。归因不按嵌套 `BaseLayer` 截断——它是
  命中/遮挡语义的边界，不是绘制归因边界。

### 5.2 布局与失效范围（条目级布局根）

分层渲染下布局分两类（ADR 0008）：

**整窗布局**（`window._needs_layout`）——结构性变化：窗口 resize、DPI/缩放、主题切换、
新建命名层、宿主/窗口自身请求布局、归因不可靠（绘制期变换路径 / 自定义根）时：

```
window.layout(BoxConstraints.tight(window.width, window.height))
window._needs_layout = False
window.update_absolute_position(force=True)
renderer.mark_all_layers_dirty(hwnd)      # 布局可能移动任意组内容
```

**条目级部分布局**（`window._layout_dirty_tokens`，token = `BASE_LAYER` / 条目根）：

```
# token 级脏组，通常来自 request_layout() 的视觉组归因
host.layout_base()                         # BASE_LAYER：只重排内容区
host.layout_entry(entry)                   # 条目：只测量该条目并解析 placement
host.relayout_anchored_entries()           # 锚点几何变化后重定位 anchored 条目
renderer.mark_layer_dirty(hwnd, token, None)  # 只标脏实际重排的组
```

- 隐藏条目的布局请求**保留**在 `_layout_dirty_tokens` 中，待再次可见时重排（重绘语义下
  隐藏条目无组可标脏，但布局请求不能丢）。
- 条目已被 release / dispose 时其 token 直接丢弃。
- 单层渲染器（`supports_layers=False`）保持整窗布局 + 整窗重绘，行为不变。
- 部分布局只对受影响的子树根调用 `update_absolute_position(force=True)`，其余子树继续
  依赖 `_position_dirty` 惰性重算（与整窗布局后的几何一致，见
  `tests/ui/test_window_layers.py::TestEntryLevelLayoutRoot`）。

### 5.3 帧协议

```
renderer.begin_layered_frame(hwnd, [token for token, _component in visual_layers])
    # 帧级 BeginPaint + 尺寸检查 + 视觉组 diff（建/毁/重排表面与视觉节点）
    # + 脏状态快照：dirty → pending，绘制期间的新脏标记留到下一帧
renderer.should_paint_layer(hwnd, token)      # 干净组直接跳过
context = renderer.begin_paint_layer(hwnd, token)
context.clear(clear_color)                    # base 用窗口背景色，浮层用透明色
child.paint(context)
renderer.end_paint_layer(hwnd, token, context)
renderer.end_layered_frame(hwnd)              # 本帧唯一一次 Commit + EndPaint
```

- **base 组**：清屏色为窗口背景色，绘制 `BaseLayer`。
- **条目组**：清屏色为 `Color(0, 0, 0, 0)`（透明底，预乘 alpha 由渲染器负责格式匹配），
  绘制该条目根组件。
- **隐藏条目**：不进入声明列表，`_reconcile_layers` 直接销毁其表面，无残留；
  淡出结束帧无需额外绘制"清空帧"。
- **单组异常隔离**：`_paint_one_layer` 捕获异常并尝试用清屏色恢复，
  `finally` 中始终 `end_paint_layer`，单组失败不影响其他组。

### 5.4 分层脏区机制

| 接口 | 调用方 | 语义 |
|:---|:---|:---|
| `mark_layer_dirty(hwnd, token, rect=None)` | 窗口层（`request_*_from` / 条目级布局） | `rect=None` 整组失效；提供 `Rect` 时按并集累计脏区（逻辑像素、窗口客户区坐标） |
| `mark_all_layers_dirty(hwnd)` | 窗口层（整窗布局） | 全部视觉组整组失效 |
| `begin_layered_frame(hwnd, tokens)` | 窗口层（帧首） | 声明组列表、diff 表面、快照脏状态（dirty→pending） |
| `should_paint_layer(hwnd, token)` | 窗口层（逐组） | 该组本帧是否重绘 |
| `begin_paint_layer` / `end_paint_layer` | 窗口层（逐组） | 开启/结束该组表面绘制；首次完整更新后才 `SetContent` |
| `end_layered_frame(hwnd)` | 窗口层（帧末） | 单帧单次 `IDCompositionDevice::Commit` + `EndPaint` |

**组件 → 视觉组归因**（`WindowRenderPipeline.layer_dirty_reports` /
`_attribute_visual_group`）：

- 沿父链找到最近的**条目根**（父节点是根宿主 `OverlayLayer` 的祖先）→ 归该条目组；
  没有浮层祖先 → `BASE_LAYER`；`Window` 自身 → `BASE_LAYER`。
- **嵌套宿主**（`OverlayHost` 位于浮层条目内或根内容区内）随外层内容绘制：其内容与
  条目都继续上溯到外层条目根；嵌套 `BaseLayer` 不截断归因（只有**根宿主**的
  `BaseLayer` 才归 `BASE_LAYER`）。
- 归因到隐藏 / 已出栈条目（不在本帧视觉组集合中）时返回空列表，无组可标脏。
- 脏区提示 = 条目根到此组件的 offset 链 + `component.paint_bounds()`（逻辑像素）。
  路径上存在绘制期变换（`_allows_subtree_culling=False`，如 `Transform`）或绘制范围
  为空时，提示为 `None`（整组）。提示**必须保守**：无法保证覆盖时回退整组；
  合并、裁剪、部分更新与"脏区过大退化整组"全部由渲染器决定。

**渲染器内部的脏区处理**（DComp）：

- `mark_layer_dirty` 只累计 `dirty/dirty_full/dirty_rect`；`begin_layered_frame`
  把它们快照成 `pending/pending_full/pending_rect`，因此绘制期间产生的新脏
  标记天然进入下一帧。
- 部分更新：`pending_rect` 逻辑坐标 → 表面物理 `updateRect`（外扩
  `_DAMAGE_PAD_PX = 3` 物理像素抗锯齿边缘；覆盖 ≥ `_DAMAGE_FULL_THRESHOLD = 0.6`
  时退化为整表面）。`IDCompositionSurface::BeginDraw(updateRect)` 返回的
  `updateOffset` 会被预置成 RT 变换，之后一律用**表面绝对坐标**绘制。
  `updateRect` 只限定写回区域、**不裁剪绘制**，因此渲染器还会把上下文显式裁剪到
  `updateRect`（`save_clip` + `clip_rect`，按缩放换算回逻辑坐标），
  `end_paint_layer` 对称 `restore_clip`。缺少这层裁剪时，整树的半透明绘制会叠到
  更新区域外的旧表面像素上逐帧变深。
- 整组失效（`pending_full`）或新建表面首绘 → 整表面更新。

### 5.5 隐藏条目表面回收

- 隐藏条目（组件级 hide / release 保留实例）不进入 `_visual_layers()`，
  `_reconcile_layers` 会销毁其表面/视觉节点/画刷缓存；再次显示时按声明重建，
  新建组天然首绘。
- 窗口尺寸变化时 `_check_size_change` 丢弃全部组表面，下一帧按新尺寸重建；
  重建与结构变更只入队，由 `end_layered_frame` 的 Commit 原子生效，避免
  "空树/无内容树"中间态闪白。
- `cleanup(hwnd)` / 窗口销毁时释放该窗口全部分层资源；`shutdown()` 释放所有窗口，
  进程级共享设备链由 `shutdown_dcomp_shared()` 在进程退出时统一释放。

---

## 6. 设备丢失恢复与降级

### 6.1 DComp

`DCompRenderer` 在 `EndDraw`（`end_paint_layer`）与 `Commit`（`end_layered_frame`）
返回设备丢失 HRESULT 时调用 `_handle_device_lost(hwnd, source)`：

1. 丢弃全部窗口的合成资源（当前帧保留其 paint 状态，让 `end_layered_frame` 正常收尾）；
2. 清空位图缓存（绑定已失效资源域）；
3. 释放并失效共享设备链（`invalidate_shared_device_bundle`），下一帧
   `_ensure_device_bundle` 重新获取/重建；
4. 记录 `time.monotonic()` 时间戳，只保留最近
   `_DEVICE_LOST_RECOVERY_WINDOW = 10.0` 秒内的记录；
5. 10 秒内丢失次数 **> `_DEVICE_LOST_MAX_RECOVERIES = 3`** 时调用
   `_disable_layers(...)` 永久降级：`supports_layers` 返回 False，
   `Window` 下一帧自动改走 `begin_paint`/`end_paint` 的 D2D 单层路径；
6. 异步 `InvalidateRect(hwnd, None, False)` 请求整窗重绘（避免绘制期间重入 WM_PAINT）。

`_disable_layers` 也会在设备链重建失败时触发，日志为
`[DComp] Layered rendering disabled (...); falling back to D2D single-layer rendering`。

### 6.2 D2D

`D2DRenderer.end_paint` 在 `EndDraw` 返回错误时先恢复资源（清空位图缓存、
释放 RT 与画刷），再区分处理：

- `D2DERR_RECREATE_TARGET`（0x8899000C）/ `D2DERR_WRONG_RESOURCE_DOMAIN`（0x88990015）：
  resize/DPI 变化的预期状态，`debug` 记录并 `InvalidateRect`，下一帧重建 RT 重绘；
- 其它设备丢失 HRESULT：`error` 记录，丢弃 RT 并请求整窗重绘。

`begin_paint` 在 `BindDC` 失败时会在硬件 / WARP 之间切换一次并重试，成功后
记录新的渲染类型；仍失败则记录错误并返回空上下文（绘制为安全 no-op）。

---

## 7. 性能统计

### 7.1 窗口级帧统计

```python
window.run(enable_perf_stats=True)     # 便捷入口，内部调用 enable_perf_stats(True)
window.enable_perf_stats(True)         # 无头基准 / 嵌入式渲染场景直接启用
```

- `Window._enable_perf_stats` 为 False 时，`on_paint` 不做 `perf_counter`
  采样、不构造 `timings`/`render_times` 字典（避免每帧热点开销）。
- 启用后记录：`get_window_size`、`layout`、`begin_paint`、`clear_background`、
  `render_components`、`end_paint`、`total` 等阶段耗时，以及按组件类名聚合的
  `render_times`（`count` / `total`）。
- `window.perf_stats`（`PerfStats`）还记录事件处理
  （`record_event`）与动画帧（`record_animation_frame`）；窗口 `run()` 退出时
  调用 `print_full_report()`。
- 绘制帧一次记录：`perf_stats.record_render_frame(frame_total, timings, render_times)`，
  并按间隔 `print_frame_report(timings, render_times)` 打印摘要。

### 7.2 渲染器级统计

`IRenderer.get_performance_stats()` 返回后端自报数据：

- D2D / DComp：`{"fps": float, "frame_time_ms": float, "draw_calls": int}`；
- headless：返回记录到的绘制调用等模拟统计。

`draw_calls` 由后端在绘制上下文中累计，`fps` / `frame_time_ms` 依据
`begin_paint` → `end_paint`（DComp 为 `begin_layered_frame` → `end_layered_frame`）
的墙钟耗时计算，适合定位"帧耗时高但组件耗时低"的合成/提呈瓶颈。

> 性能统计只用于诊断，默认关闭；不要在生产常驻开启，也不要用它作为业务逻辑输入。

---

## 8. 常见问题

### 8.1 文本测量与缓存

- 测量在 **layout 阶段**通过 `IRenderer.measure_text()`（内部走
  `create_measure_context` / `release_measure_context`）完成，不要在 `render()`
  里测量。
- D2D 侧有进程级 LRU 测量缓存（`_MEASURE_CACHE_MAX`）与按 RT 资源域复用的
  文本格式/布局缓存；Render Target 重建、DPI/自定义缩放变化时必须使缓存失效。
- `Text` 的 `text` setter 负责清空自己的 `_measured_size` / `_lines` 等分行缓存；
  DPI / 主题 / 自定义缩放变化由 `Window._force_remeasure` 触发
  `_clear_measure_caches()` 递归清理（在下一帧布局前执行）。
- 组件自定义测量缓存必须能在**主题切换、DPI 变化、字体变化**时失效；
  否则会出现"切换主题后旧字号"的脏读。

### 8.2 区间内重复请求绘制

- 同一帧内多次 `request_repaint()` 是廉价的：单层路径只合并为一次
  `InvalidateRect`，分层路径只累计脏标记；不要为了"省一次重绘"引入复杂缓存。
- 但在 `render()` / `on_animation_frame()` 等绘制周期内**不要**调用
  `window.update()`（同步 `UpdateWindow`，会重入 `WM_PAINT`）；`update()` 仅用于
  调试/测试。
- 绘制周期内的 `request_repaint()` 已被 `_painting` 守卫挂起，帧末统一补帧；
  如果发现界面"卡在上一帧"，优先检查是否存在绘制期同步调用/递归绘制。

### 8.3 刷新率与帧间隔

- 帧间隔来自显示器 `VREFRESH`，`60Hz → 16ms`、`120Hz → 8ms`、`144Hz → 7ms`
  （整数除法）；查询失败或返回 0/1 时回退 60Hz。
- 动画 delta 由 `AnimationManager` 钳制（`_MAX_DELTA = 1/15`，约 67ms），
  防止窗口拖拽/挂起恢复后的大跳跃；不要在组件侧重复实现钳制。
- 窗口最小化会挂起帧循环；隐藏窗口不应持续渲染。恢复时只有仍有活跃动画
  才重新 `schedule_repaint()`。

### 8.4 分层渲染下"内容不更新"

DComp 下绘制由脏标记驱动：帧循环只驱动 `WM_PAINT`，**不驱动脏标记**。
直接实现 `Animatable` 的组件必须在 `on_animation_frame`（或 controller listener）
中对本帧变化的可视区域调用 `self.request_repaint()`；属性 setter 驱动的动画
（`AnimatedProps` 等）由子组件 setter 自动失效，无需额外处理。
详见 [GUIDE_animation.md §5](GUIDE_animation.md#5-直接-animatable-的逐帧失效义务分层渲染)。

### 8.5 脏区提示不是精确裁剪

`mark_layer_dirty` 的 `rect` 只是**保守提示**：渲染器可以合并、外扩（3px 抗锯齿
补偿）、裁剪，或在脏区过大时退化整表面。组件不要依赖"只重绘我给的矩形"来
实现正确性——任何会影响视觉的逻辑都必须通过 setter/`request_repaint()` 标脏。

### 8.6 几何蒙版层会吞掉 ClearType 文本

`IGraphicsContext.clip_path()` 在 D2D 后端用 `ID2D1Layer` + `geometricMask`
实现：层内容先画进独立透明表面，再按路径掩码合成回目标。该层必须带
`D2D1_LAYER_OPTIONS_INITIALIZE_FOR_CLEARTYPE`（`D2DGraphicsContext.clip_path`
已固化），否则层内**所有 ClearType 文本消失**——图元、线条、底色照常绘制，
只有文字不见。

症状极具迷惑性：组件看起来"画了一半"。已知触发面是 Table 默认圆角表面
（把表头与数据行整体裁进层里，于是只剩底色和分割线）、Avatar 首字母、
Image 占位文字、Skeleton、以及 ClipPath / Wave 子树内的任何文本。

诊断要点：**headless 后端复现不了**（它只记录 `clip_path` 调用，不做 alpha
合成），必须用真实 D2D 后端截图，或在代码层锁住推层参数
（回归：`tests/platform/test_d2d_clip_path_layer.py`）。

---

## 9. 关键文件与符号

| 文件 | 关键符号 | 职责 |
|:---|:---|:---|
| `ui/window/window_pipeline.py` | `WindowRenderPipeline`、`on_paint`、`paint_single_layer`、`paint_layers`、`request_repaint_from`、`request_layout_from`、`layer_dirty_reports` | 帧绘制主流程、视觉组归因、脏区提示 |
| `ui/window/window.py` | `_on_paint`、`request_repaint_from`、`request_layout_from`、`_layer_dirty_reports`、`_needs_layout`、`_painting`、`_frame_scheduled`、`enable_perf_stats`、`on_animation_timer` | 窗口级入口与帧调度标志 |
| `platform/rendering.py` | `IRenderer`、`IGraphicsContext`、`ImageDrawResult`、`begin_paint`/`end_paint`、`mark_layer_dirty`、`begin_layered_frame`/`end_layered_frame`、`get_performance_stats` | 渲染抽象与分层协议 |
| `platform/windows/renderer_factory.py` | `WindowsRendererFactory` | `TINY_GUI_RENDERER` 选择与回退 |
| `platform/windows/d2d_renderer_impl.py` | `D2DRenderer`、`begin_paint`/`end_paint`、`create_measure_context` | DC Render Target 单层路径 |
| `platform/windows/dcomp_renderer_impl.py` | `DCompRenderer`、`begin_layered_frame`、`begin_paint_layer`/`end_paint_layer`、`end_layered_frame`、`_handle_device_lost` | 分层表面、脏区、Commit、设备丢失降级 |
| `ui/window/window_platform.py` | `WindowPlatformFacade.invalidate`、`update` | 平台窗口失效入口 |
| `platform/windows/window.py` | `WindowsWindow.schedule_repaint`、`stop_animation_timer`、`invalidate_rect`、`get_monitor_refresh_rate` | 帧定时器与平台重绘 |
| `core/perf_stats.py` | `PerfStats` | 渲染/布局/事件/动画统计 |

> `IGraphicsContext.draw_image` 返回 `ImageDrawResult(ok, reason)`：解码 / 位图创建 /
> 渲染目标不可用时组件可回退占位；忽略返回值的既有调用方无需改动。Avatar 已接入该
> 通道（首次失败后缓存并落占位，不逐帧重试）。

---

**最后校验：** 2026-10-25（tiny_gui 0.7.0）

## 10. 帧循环生命周期与 Delta 钳制（补充）

- **最小化挂起**：`Window._suspend_frame_loop()` / `_resume_frame_loop()`；不可见窗口不持续
  渲染，恢复后由下一次动画请求重新调度。
- **防重复**：`_frame_scheduled` / `_frame_timer_active` 保证当前帧未完成时不重复调度
  （对齐 Flutter `_hasScheduledFrame`）；`FrameClock.cancel()` 可撤销尚未投递的一帧；
  `stop_animation_timer()` 之后残留的帧交付按 `_frame_timer_active` 丢弃。
- **Delta 钳制**：`AnimationManager._MAX_DELTA = 1/15`（~67ms），防止拖拽 / 挂起恢复后的
  大跳跃把动画一步推完。
- **回退开关**：`TINY_GUI_FRAME_CLOCK=auto|vsync|timer` 可强制回退 `SetTimer`（远程桌面
  逃生口）；`WM_TIMER` 路径受 15.6ms 节拍量化，只作兜底，不得作为新平台默认帧时钟。

# 动画系统完整教程

> 最后校验：2026-10-25（lyncui 0.7.0）
> 本文档是 AGENTS.md §8 的教程补充，包含代码示例、Flutter 对照和隐式动画内部原理。
> 架构约束和禁止事项见 AGENTS.md §8。
> 时间单位：本文所有 `duration` 均为**秒**（`float`）；`TimerManager` 的毫秒参数在调度边界转换（AGENTS.md §8.6）。

---

## 1. 显式动画使用示例

显式动画需要手动管理 `AnimationController`、实现 `Animatable` 接口。

```python
from lyncui.core.animation import AnimationController, CurvedAnimation, Curves, Tween

class Spin(Component, Animatable):
    def __init__(self):
        self.controller = AnimationController(duration=1.0)
        self.curved = CurvedAnimation(self.controller, Curves.linear)
        self.controller.repeat(times=0, auto_reverse=False)

    def on_mount(self):
        window = self.get_root_window()
        if window:
            window.animation_manager.register(self)
        self.controller.forward()

    def is_animation_active(self) -> bool:
        return self.controller.is_animation_active()

    def on_animation_frame(self, frame):
        self.controller.on_animation_frame(frame)
        self.request_repaint()

    def render(self, ctx):
        progress = self.curved.value
        angle = progress * 360
```

---

## 2. 隐式动画使用示例

隐式动画只需修改组件属性（或调用 `update()`），动画自动触发，子组件对动画零感知。
统一由 `AnimatedProps` 组件实现：包裹任意组件，逐帧把目标属性写入子组件。

```python
from lyncui.core import Color
from lyncui.ui.display.animated_props import AnimatedProps
from lyncui.ui.effects import Opacity, Transform
from lyncui.ui.layouts.align import Alignment, Align

# 透明度动画：构造 kwargs 为初始快照，update() 触发动画
anim_opacity = AnimatedProps(
    opacity=1.0, duration=0.5,
    child=Opacity(child=Text("Hello")),
)
anim_opacity.update(opacity=0.3)

# 位移动画（Transform dx/dy）
anim_position = AnimatedProps(
    dx=0, dy=0, duration=0.5,
    child=Transform(child=Text("World")),
)
anim_position.update(dx=80)

# 缩放动画（Transform scale_x/scale_y）
anim_scale = AnimatedProps(
    scale_x=1.0, scale_y=1.0, duration=0.5,
    child=Transform(child=Text("Scale")),
)
anim_scale.update(scale_x=1.5, scale_y=1.5)

# 尺寸/颜色动画（Container preferred_width/height + bg_color）
anim_container = AnimatedProps(
    preferred_width=100, preferred_height=40,
    bg_color=Color(64, 158, 255), duration=0.5,
    child=Container(width=100, height=40, bg_color=Color(64, 158, 255), child=Text("Container")),
)
anim_container.update(preferred_width=200, preferred_height=60, bg_color=Color(230, 162, 60))

# 对齐动画（Align.alignment，Alignment 逐分量插值）
anim_align = AnimatedProps(
    alignment=Alignment(-1.0, -1.0), duration=0.5,
    child=Align(alignment=Alignment(-1.0, -1.0), child=box),
)
anim_align.update(alignment=Alignment(1.0, 1.0))
```

**支持的目标值类型：**

| 目标值 | 插值方式 | 典型属性 |
|:---|:---|:---|
| 数值 | `Tween` | `opacity`, `rotation`, `scale_x/y`, `dx/dy`, `reveal`, `preferred_width/height` |
| `Color` / 颜色字符串 / rgb 元组 | `ColorTween`（→ `Color.lerp`，**预乘 alpha**） | `bg_color`, `border_color`, `shadow_color` |
| 数值元组 | 逐分量 | `padding`, `margin` |
| `Alignment(x, y)` | 逐分量 | `Align.alignment` |

**触发时机：**

| 参数 | 默认 | 说明 |
|:---|:---|:---|
| `animate_on_mount` | `False` | 挂载时从子组件初值动画到目标（播放一次）；`False` 时构造 kwargs 直接快照 |
| `repeat` | `None` | 循环次数：`None` 不循环 / `0` 无限 / `N` 重复 N 次。非 `None` 时隐含挂载启动 |
| `auto_reverse` | `False` | 循环时往返（呼吸）；仅配合 `repeat` |
| `keep_repeat_on_update` | `True` | `update()` 时是否保留循环配置 |

```python
# 挂载播放一次（fade-in）
fade_in = AnimatedProps(opacity=0.0, duration=0.5, animate_on_mount=True, child=box)

# 无限呼吸：挂载即播放，1.0 ↔ 0.2 往返
breath = AnimatedProps(
    opacity=0.2, duration=1.2, repeat=0, auto_reverse=True,
    child=Opacity(opacity=1.0, child=box),
)
breath.stop()  # 停止呼吸，保留当前值
```

---

## 3. 隐式动画内部工作原理

```
AnimatedProps.update(opacity=0.3)
       ↓
比较新旧目标值，不同则：
  1. 获取当前动画插值作为 Tween.begin（未在动画中的属性取子组件当前值）
  2. 新目标值作为 Tween.end
  3. 创建新 Tween，绑定到 CurvedAnimation
  4. AnimationController.reset() + forward()
  5. AnimationManager 接管帧调度
       ↓
每帧 AnimationManager._process_frame(delta)：
  → AnimationController 推进进度
  → Tween 计算当前插值
  → controller 通知 _on_animation_changed()（每帧无条件通知）
       ↓
┌──────────────────────────────────────────────┐
│ _on_animation_changed():                     │
│                                              │
│  逐属性 setattr(child, name, anim.value)     │
│  失效由子组件 setter 自行处理：               │
│    Opacity/Transform  → request_repaint()    │
│    Container/Align/Padding → request_layout()│
│                                              │
│  帧循环只驱动 WM_PAINT；分层渲染的脏标记     │
│  由子组件 setter 上报（直接 Animatable §5）   │
└──────────────────────────────────────────────┘
```

关键点：
- listener 挂在 **controller** 上（每帧无条件通知），而非各 Animation——Animation 仅值变化时通知，完成帧可能因缓存值相同而静默，导致终值不写入子组件
- 子组件属性就是当前动画值（单状态语义），`find_component_at` 命中测试天然一致，无需读取插值
- 动画作用于"配置型"属性（`preferred_width` 等），布局引擎在下一帧按新配置重新布局，无需 `_layout_flag` 保护
- **分层渲染（DComp）下帧循环只驱动 WM_PAINT，不驱动脏标记**：AnimatedProps 路径的失效由子组件 setter 上报；直接实现 `Animatable` 的组件必须在 `on_animation_frame` 中调用 `request_repaint()`（见 §5）

---

## 4. 与 Flutter 对照

### 4.1 帧调度对照

| Flutter 概念 | lyncui 实现 | 作用 |
|---|---|---|
| `SchedulerBinding.scheduleFrame()` | `IWindow.schedule_repaint()`（Windows 实现：`WindowsWindow.schedule_repaint()`） | 请求下一帧 |
| `_hasScheduledFrame` | `Window._frame_scheduled` | 防止重复调度 |
| VSync 信号 | `SetTimer` + `WM_TIMER` | 模拟 VSync 时序 |
| `handleBeginFrame()` | `WM_TIMER` → `InvalidateRect` → `WM_PAINT` | 帧回调 |
| 显示器刷新率 | `GetDeviceCaps(VREFRESH)` | 动态帧间隔 |
| `Ticker` | `Animatable` | 动画驱动接口 |
| `AnimationController` | `AnimationController` | 进度控制器 |

### 4.2 隐式动画对照

| 概念 | Flutter | lyncui |
|------|---------|----------|
| 动画触发 | `didUpdateWidget` 比较新旧属性 | `AnimatedProps.update()` 比较新旧目标 |
| 值插值 | `Tween` / `ColorTween` / `AlignmentTween` | `Tween` / `ColorTween` / 元组·Alignment 逐分量 |
| 每帧更新 | `setState` → `build` → `layout` | 逐帧 `setattr` 子组件属性，setter 自行失效 |
| 子组件感知 | 零感知 | 零感知 |
| 布局期间防触发 | Widget 不可变，重建时自然区分 | 动画作用于配置属性（`preferred_width`），天然无冲突 |
| 容器尺寸动画 | `Container` 用新约束 rebuild | `request_layout()` 重新布局子组件 |

---

## 5. 直接 Animatable 的逐帧失效义务（分层渲染）

`AnimationManager` 帧循环（`schedule_repaint` → WM_TIMER → `invalidate_rect`）只驱动 WM_PAINT。**DComp 分层渲染下绘制完全由脏标记驱动**：渲染器经 `should_paint_layer` 跳过干净视觉组，脏标记只能由组件调用 `request_repaint()` / `request_layout()` 上报（`mark_layer_dirty`）。因此：

- **直接实现 `Animatable` 的组件**（`Spin` / `SimpleLoading` / `DotLoading` / `Progress(indeterminate)` 等）：必须在 `on_animation_frame` 中对变化的可视区域调用 `self.request_repaint()`。
- **controller + listener 模式**（`Message` 入场动画 / `Collapse` 等）：在 listener 中调用 `request_repaint()`（或经子组件 setter 间接失效）。
- **`AnimatedProps` 路径**：无需额外处理——逐帧 `setattr` 子组件属性，子组件 setter 已自动失效。

```python
# ✅ 直接 Animatable：推进 + 逐帧失效
def on_animation_frame(self, frame: AnimationFrame):
    self._angle = (self._angle - 360 * frame.delta_time) % 360
    self.request_repaint()

# ✅ controller listener：入场/过渡动画
ctrl.add_listener(self._on_anim_frame)   # def _on_anim_frame(self): self.request_repaint()

# ❌ 依赖"帧循环会自动重绘"的假设：分层渲染下所在层永远干净 → 视觉冻结
#    （历史症状：demo_loading 的指示器仅在滚动 ListView 时转动）
def on_animation_frame(self, frame: AnimationFrame):
    self._angle = (self._angle - 360 * frame.delta_time) % 360
```

为什么不会造成双通道自激循环：

1. `on_animation_frame` 在 `_on_paint` 的 TRANSIENT 阶段执行，此时 `_painting=True`：`request_repaint_from` 只上报 `mark_layer_dirty` + 挂起 `_pending_repaint`，**不**立即 `invalidate`；
2. 同帧 `begin_layered_frame` 快照脏状态 → 按脏区重绘（DComp 享受部分更新，只重绘动画组件所在脏区）；
3. 帧末 `_frame_scheduled=True` 时跳过补 invalidate，下一帧仍由 WM_TIMER 单通道驱动。

单层渲染（D2D）/headless 后端零额外开销：整窗重绘语义下 `request_repaint` 只挂起补帧标记。

> 回归测试：`tests/ui/test_window_layers.py::TestAnimationFrameInvalidation`（`LayeredHeadlessRenderer` 断言动画帧标脏并重绘所在视觉组，覆盖 Loading 三件套 / Progress / Message 入场）。

### 5.1 暂停协议：隐藏浮层内的循环动画

隐藏条目（组件级 `hide()` / `release` 保留实例）内的 loading 指示器不应继续驱动帧循环。
需要"隐藏即暂停、显示续播"的**循环动画**可实现 `Animatable.is_animation_paused()`：

- `_LoadingBase`（`Spin` / `SimpleLoading` / `DotLoading`）按**有效可见性**判断：自身及全部
  祖先（含所属浮层条目）均可见才推进；
- `AnimationManager` 跳过暂停项、**保留注册**（不剪枝）：隐藏期间其他动画驱动帧后，
  再次显示仍从当前进度续播，不需要重新 `register()`；
- 暂停项不计入 `has_active_animations()`：只有隐藏 loading 时窗口帧循环保持空闲
  （最小化恢复也不会重新调度）。

```python
# ✅ 循环动画：实现暂停协议（仅 _LoadingBase 这类可安全恢复的动画）
def is_animation_paused(self) -> bool:
    return not self._is_effectively_visible()   # 父链可见性

# ❌ 退场动画不要实现：依赖 on_end 完成移除，暂停后永远无法清理
#    _AnimatedOverlayBase 淡出 / Message / Notification 退场
```

> 回归测试：`tests/core/test_animation.py::TestAnimationPauseProtocol`、
> `tests/ui/services/test_loading_service.py::TestHiddenAnimationPause`。


### 5.2 帧节拍单通道与淡出收尾帧

- **时序保证（无自激循环）**：TRANSIENT 阶段 `_painting=True`，`request_repaint_from` 只
  `mark_layer_dirty` + 挂起 `_pending_repaint`，不立即 invalidate；下一帧仍由帧节拍单通道驱动
  （`FrameClock` 优先，`WM_TIMER` 仅回退）。
- **淡出收尾帧**：最后一帧 `visible` 已转 False，但 `paint_layers` 对「隐藏但
  `should_paint_layer` 为真」的浮层组仍绘制一次——这是清空表面、避免残影的收尾帧，不能跳过。

## 6. 浮层动画：绘制期属性优先与条目级布局根

浮层（Modal / Drawer / Message / Notification / Popover / 选择器面板）的动画分两类，
选择错误的机制会带来**整窗布局 + 全层重绘**：

| 动画 | 允许的机制 | 禁止 |
|:---|:---|:---|
| 显隐、淡入淡出、堆叠让位、hover 展开 | 绘制期属性：opacity / transform / scale / clip / 内部绘制几何（如 `Message` 的上边距在 render/命中时平移） | 动画帧 `request_layout()` |
| 滚动吸附、`Collapse`、`AnimatedProps` 改布局属性 | `request_layout()`，但必须落在**条目级布局根**内（ADR 0008）：只重排该条目、只标脏该条目视觉组 | 触发整窗布局 / `mark_all_layers_dirty` |

### 6.1 正反例

```python
# ✅ 显隐动画：进度只影响绘制（Modal / Drawer / Message 入场）
ctrl.add_listener(self._on_anim_changed)
def _on_anim_changed(self):
    self.request_repaint()          # 只重绘所属条目，不重排

def render(self, context):
    progress = self._anim_tween.value
    context.push_opacity(progress)  # 绘制期属性
    ...

# ✅ 布局动画：滚动吸附在浮层条目内（TimePanel 列）
def _on_scroll_anim(self):
    self._list.scroll_offset = self._scroll_anim.value   # setter 内部 request_layout
    # 动画帧只重排选择器条目；frame tokens 只含选择器条目层

# ❌ 动画帧改布局属性：每帧整窗布局 + mark_all_layers_dirty
def _on_anim_changed(self):
    self.padding = int(20 * self._anim_tween.value)      # 触发 request_layout
    self.request_layout()

# ❌ 为滚动动画新增绘制期平移（与 AGENTS §18 冲突）
def render(self, context):
    context.translate(0, -self.scroll_offset)            # 命中/裁剪会与视觉脱节
```

### 6.2 测试写法（分层渲染帧 token）

使用 `tests/ui/_layered.py` 的分层测试桩断言「动画帧只重绘条目层」：

```python
from tests.ui._layered import BASE_LAYER, make_layered_window

def test_picker_snap_only_repaints_picker_layer(layered_window):
    win, runner, renderer = make_layered_window(layered_window)  # 或 layered_window(...)
    panel = TimePanel(value=time(8, 0, 0))
    win.show_overlay(panel, layer="popover")
    runner.pump_frame()              # 打开面板：结构性变化 → 整窗布局一次

    renderer.reset_recording()
    all_dirty_before = renderer.all_dirty_calls
    panel.value = time(11, 0, 0)     # 公开 API 触发吸附动画

    for _ in range(40):
        runner.pump_frame()
        win.animation_manager._process_frame(1 / 60)
        if not win.animation_manager.has_active_animations():
            break

    assert renderer.frames
    assert all(BASE_LAYER not in frame for frame in renderer.frames)  # base 不参与
    assert renderer.all_dirty_calls == all_dirty_before               # 无整窗布局
    assert any(frame == [panel] for frame in renderer.frames)
```

要点：

- **用公开组件路径触发**（`TimePanel.value` / `TimePicker` 面板点选），不要直接构造私有
  `_TimeColumn`；
- 首帧/结构变化帧允许整窗布局；断言「动画稳定帧」时先 `reset_recording()` 并跳过首帧；
- 单层渲染器（D2D/headless 默认）整窗重绘，帧 token 断言只对 `supports_layers=True` 有意义。

> 存量例外已删除：条目级布局根落地后，时间滚轮吸附按上述验收，不再登记例外。

## 7. 核心能力优先（组件实现约束）

组件实现机制性能力时必须使用核心层设施，禁止手写等价机制（AGENTS §8.4 的完整对照表）：

| 能力 | 核心模块 | 标准接入 |
|:---|:---|:---|
| 逐帧连续变化 | `core/animation.py` | `AnimationController` + `Tween` / `CurvedAnimation`，或 `AnimatedProps` |
| 动效策略 / 令牌 | `ui/motion.py` | `should_animate()` / `motion_duration()` / `motion_curve()` / `MotionValue` |
| 浮层统一 pose | `ui/overlay/_motion.py` | `OverlayMotion` + `OverlayPose`（可中断 reverse + `on_settled`） |
| 定时点触发 | `core/timer_manager.py` | `set_timer` / `set_interval`，用毕 `kill_timer`，`on_unmount` 兜底 |
| 焦点 / 鼠标捕获 | `core/focus_manager.py` | `request_focus` / `request_mouse_capture` / `release_mouse_capture` |
| 浮层展示 | `ui/overlay/` | `layer=` / `OverlayComponent` / `Overlay` / `Window.show_overlay()` |
| 主线程 / 后台 | `core/event_loop.py` / `scheduler.py` / `background.py` | `event_loop.post_event` / `run_in_background` |
| 属性绑定 | `core/reactive.py` + `binding.py` | 直接赋值，由 `_wrap_property_setter` 处理 |

**禁止**：`time.time()` / `time.monotonic()` 手工插值；`set_interval(cb, 16)` 充当帧循环；
`threading.Timer` / 自建线程做 UI 定时；自建 easing / lerp（用 `Curves` / `Tween` /
`ColorTween`）。`time.*` 仅允许用于性能统计与平台输入时序守卫（如 IME）。

> 颜色插值只有一套算法：`Color.lerp`（**预乘 alpha**，对齐 CSS Color 4 / Blink /
> egui）。`ColorTween` 与组件层的 `lerp_color` 都委托它 —— 两端不透明时与逐分量
> 插值逐位相同；含半透明端点时预乘是唯一不会产生"比两端更深中间色"的算法
> （直通插值与线性光插值都会凹陷，见 `Color.lerp` 文档）。**不要在组件里另写插值。**

> "能力未用 ≠ 违规"：组件缺过渡动画是功能缺口，补齐时必须用核心能力实现。

---

## 8. 全局动效策略与 motion token 消费（审计批次 0 底座）

> 对应 docs/AUDIT_animation_2026-11-29.md §3.1/§3.2/§3.3/§7.2/§9。所有动画启动点
> **必须**先经本节入口判定，禁止逐组件自建关闭开关或手写时长/曲线。

### 8.1 MotionTier：三档动效策略

`ui/motion.py` 定义 `MotionTier`（字符串枚举，接受 `"full"` / `"reduced"` / `"off"`）：

| 档位 | 装饰动效（过渡 / 入场 / 离场） | 状态反馈循环（loading / Progress indeterminate / Skeleton） |
|:---|:---|:---|
| `full` | 全部播放（默认） | 播放 |
| `reduced` | 关闭；状态变化直接跳终值 | **继续播放**（`should_animate_status()` 为 True） |
| `off` | 关闭 | 停止：静态指示器、零注册、零动画帧 |

**两个判定入口，不可混用**：

| 函数 | 语义 | 典型调用点 |
|:---|:---|:---|
| `should_animate()` | 装饰动效是否播放（`reduced` / `off` 均为 False） | 过渡 / 淡入淡出 / 波纹 / 高亮 |
| `should_animate_status()` | 状态反馈循环是否播放（仅 `off` 为 False） | `_LoadingBase` / `Progress(indeterminate)` / `_SkeletonScan` |

**为什么 `reduced` 不冻结加载指示器**：停转会让用户无法区分"加载中"与"已卡死"，
代价高于旋转动效本身。对齐基线：antd v6 的 `genNoMotionStyle` 只接入 Button /
Switch / Checkbox，Spin / Skeleton / Progress **未接入**（`prefers-reduced-motion`
下仍保留 `antRotate` 循环）；Flutter 的 `AnimationBehavior.preserve` 是**重复动画
的默认值**（官方理由是"避免快速闪烁"）；WCAG / MDN 的 `prefers-reduced-motion`
针对的是 **non-essential** motion。只有显式 `off` 档（低端机 / 远程桌面 / 测试）
才连状态指示器一并停止。

来源优先级（高 → 低）：程序化 `set_motion_tier()` > 环境变量 / hint
`LYNCUI_MOTION`（`full` / `reduced` / `off`，走 `platform/hints.py`）>
主题 `SeedTokens(motion=...)` / `Theme.motion` > 系统「减少动态效果」
（Windows `SPI_GETCLIENTAREAANIMATION`，`ISystemTheme.is_reduced_motion()`）> `full`。

```python
from lyncui.ui import set_motion_tier, motion_tier, should_animate, should_animate_status

set_motion_tier("reduced")      # 程序化关闭装饰动效（优先级最高）
assert should_animate() is False
assert should_animate_status() is True   # 加载指示器仍旋转
set_motion_tier("off")
assert should_animate_status() is False  # 连指示器也停（省电档）
set_motion_tier(None)           # 清除覆盖，回到自动判定
```

- **档位确定性（必须）**：系统偏好必须**在挂载组件树之前**读取。`App.run()` 与
  `Window.open()` 都调用 `refresh_system_motion_preference()` 固化缓存；惰性读取
  会在 platform system 初始化前后给出不同答案，导致同一窗口内"先挂载的循环动画
  在转、点击后才启动的那个不转"（历史 bug：`demo_loading` 第 5 节）。
- **应用启动**：真实 `App.run()` 会读取系统偏好并缓存；纯单测 / 无窗口环境不主动
  拉起平台后端（`try_get_system()`）。
- **运行时切换**：切到 `reduced` / `off` 时经 `AnimationManager.finish_all()` 立即收尾
  所有活跃动画（controller 走 `complete_immediately()`：置终值 + 通知 listener +
  触发 `on_end`；非 controller 的循环 Animatable 走 `stop()`）；`off → full` **不**
  自动补播。
- 核心层兜底门禁：`core.animation.set_motion_gate()` 由 `ui/motion.py` 导入时安装。

### 8.2 motion token 消费（禁止构造器快照）

```python
from lyncui.ui import motion_duration, motion_curve, resolve_curve, lerp_color

duration = motion_duration("base")     # 秒；主题切换即时生效；动效关闭返回 0.0
curve = motion_curve("enter")          # 主题 easing_enter → Curve 实例（带缓存）
curve = resolve_curve("ease_out_circ") # Curve / CSS 声明 / antd 曲线名均可
mid = lerp_color(color_a, color_b, 0.5)
```

- **动态读取**：时长 / 曲线在**动画启动期**读取（render / `_start_*`），不得在
  `__init__` 里快照 `theme.duration_*`。
- **动效关闭**：`motion_duration()` 返回 `0.0`，调用方据此直接跳变终值。
- **CSS 转换层**：`core.curve_from_css("cubic-bezier(...)")`（也接受 `Curve` 实例），
  主题 `easing_*` 的消费入口；`Theme.easing_default_curve` / `easing_enter_curve` /
  `easing_leave_curve` 为其便捷属性。
- **antd 曲线**：`Curves` 已补齐 `ease_out_circ` / `ease_in_out_circ` /
  `ease_out_back` / `ease_in_back` / `ease_out_quint` / `ease_in_quint`（参数见
  AUDIT §4.1）。回弹曲线中段越界，需 `Tween(begin, end, clamp=False)` 才保留回弹。

### 8.3 状态过渡基元：MotionValue

驱动组件**内部状态**（hover / focus / checked / selected 等 0↔1 进度），逐帧只
`request_repaint()`（绘制期属性优先，禁止动画帧 `request_layout()`）：

```python
from lyncui.ui import MotionValue, lerp_color

def __init__(self, ...):
    ...
    self._hover = MotionValue(self, duration="base", curve="ease_in_out")

def on_mount(self):
    super().on_mount()
    self.on(EventType.MOUSE_ENTER, lambda _e: self._hover.set_target(1.0))
    self.on(EventType.MOUSE_LEAVE, lambda _e: self._hover.set_target(0.0))
    # 复用同一实例再挂载（Card / Alert 主题重建换 root）：接回过渡基元
    self._hover.revive()

def on_unmount(self):
    self._hover.dispose()
    super().on_unmount()

def render(self, ctx):
    bg = lerp_color(self._normal_bg, self._hover_bg, self._hover.value)
    ...
```

语义：`set_target()` 从当前值中断续播；`snap_to()` 直接跳变；动效关闭 / 时长 0 /
未挂载 / 无 `animation_manager` 时自动跳终值。

**生命周期必须成对**：`dispose()`（`on_unmount`，停表 + 注销 controller，**保留**
listener）与 `revive()`（`on_mount`，重新接回）。多实例批量走
`dispose_motion_values(owner)` / `revive_motion_values(owner)`（读 `_motion_values`）。

> 为什么不能只在 unmount 里 `dispose()`：`CurvedAnimation` 在父 controller 上注册了
> `_on_parent_changed`。若 `dispose()` 顺手把它摘掉，controller 仍逐帧推进
> （`is_animation_active()` 为真、帧循环空转），但进度永不更新。Card / Alert 在
> 主题切换时 `replace_child` 换 root 会 **unmount → mount 复用同一子组件实例**，
> 于是开关「点了没反应、日志却正常」（历史 bug：demo_complete 切暗色后 Switch 只
> 变色不滑动）。`OverlayMotion` / `Presence`（`Show`）同理：漏掉 `revive()` 会让
> 退场动画永不收尾，或让过渡静默退化为瞬时跳变。

### 8.4 浮层统一 pose 基座：OverlayMotion

`ui/overlay/_motion.py` 提供唯一浮层显隐 pose（替代 4 套并行实现），显隐 / 淡入淡出 /
缩放 / 让位只用绘制期属性：

```python
from lyncui.ui.overlay._motion import OverlayMotion, OverlayPose

self._motion = OverlayMotion(
    self,
    hidden=OverlayPose(opacity=0.0, scale=0.8, dy=8.0),  # 起点（退场终点）
    duration="fast",                                      # token 或显式秒数
    on_settled=self._on_motion_settled,                   # 退场后 release 等
)

def show(self):
    super().show()
    self._motion.set_open(True)   # adopt 之后调用

def hide(self):
    super().hide()
    self._motion.set_open(False)  # settled 回调里再 release

def render(self, ctx):
    pose = self._motion.pose
    ctx.save()
    ctx.set_opacity(pose.opacity)
    ... 按 pose.scale / pose.dx / pose.dy / pose.clip 绘制 ...
    ctx.restore()
```

- `visible` 代理：退场动画期间仍为 True（收尾帧渲染 + 事件拦截）；
- 可中断：显示中途隐藏从当前进度续播；
- 无窗口 / 动效关闭：同步跳终值并触发 `on_settled`；
- 退场动画**不得**实现 `is_animation_paused()`（依赖完成回调清理）；
- `dispose()` / `revive()` 同样成对（`on_unmount` / `on_mount`）：`dispose` 会摘掉
  `on_settled`，`revive` 从构造期快照恢复，保证复挂载后退场仍能收尾。

### 8.5 降级路径矩阵（新增动画必须自测）

| 环境 | 期望行为 |
|:---|:---|
| 无 `animation_manager` / 未挂载 | 直接跳终值 + 触发完成回调，不注册动画 |
| `reduced` | 同左（跳过动画） |
| `off` | 同左，且 `register()` 门禁兜底拒绝注册（零动画帧） |
| 时长为 0（`motion_duration()` 返回 0） | 同左 |
| 运行中切到 `reduced` / `off` | `finish_all()` 终值落位（含 `on_end` 清理） |

### 8.6 组件动效矩阵（2026-11-30 落地状态）

对照 [AUDIT_animation_2026-11-29.md](AUDIT_animation_2026-11-29.md) §2/§4 的 antd v6 规格，
本仓当前已落地的组件级动效如下（时长/曲线全部来自主题 token 或 `ui/motion.py`；
「机制」列为绘制期属性来源）：

| 组件 | 动效 | 参数（时长 / 曲线） | 机制 |
|:---|:---|:---|:---|
| Button | hover / pressed / disabled 颜色过渡；loading 图标占位宽度 + opacity；点击 wave 光晕（同尺寸透明层 + `box-shadow` spread 0→6px + opacity 0.2→0；antd 在 `click` 播放，非 mousedown） | 0.2s `base` / 主题 default；0.3s `slow`；wave 扩散 0.4s `slower` + 主题 easing / `ease_out_circ`，淡出 2s（antd 硬编码） | `MotionValue` + `lerp_color`；`ui/_wave.py` |
| Tag | checkable hover 底色过渡；关闭图标颜色；关闭离场 fade+clip | 0.2s `base` | `MotionValue`；`OverlayMotion`（离场） |
| Input | hover/focus 边框色过渡；focus 外发光环（antd `activeShadow`：2px / 10% alpha） | 0.2s `base` / 主题 default | `MotionValue` + `lerp_color`；`paint_bounds` 外扩 |
| InputNumber | stepper 固定槽位 + 绘制期 fade（消除布局跳动）；热区不变 | 0.2s `base` | `MotionValue` |
| Select | 下拉面板 slide-up；触发器箭头 rotate 0→180°；选项行 hover 底色（`lerp_color` 走**预乘 alpha** 插值：同一面板内「不透明行底色 → 半透明 hover 底」过渡不得出现更深的中间色，否则跨选项边界时两行会同时闪深） | 面板 0.2s `base`（enter `ease_out_quint` / leave `ease_in_quint`，scale 0.8 + dy 8，原点顶边中点）；箭头 / 行 0.2s | `OverlayMotion`（`AnchoredPanel`）；`MotionValue` |
| Dropdown / Cascader / TreeSelect / RangePicker | 下拉面板 slide-up（复用 `AnchoredPanel`） | 同 Select 面板 | `OverlayMotion` |
| DatePicker / TimePicker | 浮层 fade + slide（opacity / dy 8→0 / scale 0.98→1） | 0.2s `base`（enter `ease_out_circ` / leave `ease_in_out_circ`） | `_PickerOverlay` 自管 controller |
| Switch | thumb 平移 + 轨道颜色 + hover；loading 复用 `Spin` | 0.2s `base` / `ease_in_out` | `MotionValue` |
| Checkbox | 勾选 mark scale(0→1)（0.1s delay + 0.1s 回弹）；框底色过渡 | 0.2s 总长（`ease_in_back`）；0.3s `slow` | `MotionValue` + 复合曲线 |
| Radio | dot scale + 边框颜色 | 0.3s `slow`（`ease_in_out_circ`）；0.2s | `MotionValue` |
| Slider | handle 光圈 + 颜色过渡（paint_bounds 外扩，热区不变） | 0.2s `base` | `MotionValue` |
| Rate | hover 星 scale(1.1) + 颜色过渡 | 0.2s `base` | `MotionValue` |
| FormItem | 校验 help 绘制期 opacity+clip 揭示/收起（出现布局一次、收尾折叠一次） | 0.2s `base` / 主题 default | `AnimationController` + `_HelpReveal` |
| Tabs | ink bar 位置/宽高过渡；tab hover 文字色 / 关闭图标 | 0.3s `slow` / 主题 default | 绘制期 `Tween` + `MotionValue` |
| Menu（inline） | 子菜单展开/收起（clip + opacity + 箭头 rotate 90°；展开布局一次，收起绘制期上移、settled 后布局一次） | 0.2s `base` / 主题 default | `MotionValue` + 绘制期 clip |
| Segmented | 滑块 x/w 过渡；选中项底色 / 文字色过渡（`transition: color .2s`）；未选中项 hover 文字色 | 滑块 0.2s `base`；文字色 0.2s `base` | `Tween`（滑块）+ 按项当前色插值（文字） |
| Collapse | 内容高度动画（既有，ADR 0008 合法布局动画）+ 箭头 rotate 0→90° | 0.3s `slow` / 主题 default | 既有 controller + 绘制期 rotate |
| Modal / ModalMask | 遮罩 fade + 面板 zoom（scale 0.2→1）；命中按 zoom 逆变换 | 0.3s `slow`（enter `ease_out_circ` / leave `ease_in_out_circ`） | `_AnimatedOverlayBase` |
| Drawer | 边缘 slide + 遮罩 fade；命中与绘制期偏移同源 | 0.3s `slow`（enter `ease_out_circ` / leave `ease_in_out_circ`） | `_AnimatedOverlayBase` + 逆变换 |
| Tooltip / Popover / Popconfirm | zoom-big-fast：scale 0.8→1 + fade，缩放原点 = 箭头尖端；退场 settled 后 release | 0.1s `fast`（enter `ease_out_circ` / leave `ease_in_out_circ`） | `OverlayMotion` |
| MenuPanel / ContextMenu | 入场 zoom+fade；**整体关闭逐面板退场**（收尾后才出层，退场帧继续绘制） | 0.1s `fast`（enter `ease_out_circ` / leave `ease_in_out_circ`；hidden = opacity 0 + scale 0.85，原点面板左上角） | `Presence`（基于 `OverlayMotion`）+ `MenuPanelController.close_all(animate=True)` |
| Message | 滑入/滑出 + 让位（距离 64 = v6 `notificationMotionOffset`）；可选 stack 折叠（默认关闭）；列表高度绘制期过渡 | 0.2s `base`（`motionDurationMid`）/ `ease_in_out_cubic`；列表高度 0.6s + 0.2s delay | `NoticeMotion` + `NoticeListHeight` |
| Notification | 边缘滑入（位移固定 64 = v6 `notificationMotionOffset`，不再按卡片宽/高）+ 堆叠折叠（0.06/层）+ 列表高度过渡（0.2s delay + 0.6s） | 0.2s `base`（`motionDurationMid`）/ `ease_in_out_cubic` | `NoticeMotion` + `stack_fold_pose` |
| Badge | 数字/圆点 zoom（回弹 1.11）；processing 呼吸环 | 0.3s `slow`（`ease_out_back` + `Tween(clamp=False)`）；1.2s 循环 | 绘制期 `Tween` / `Curves`；直接 `Animatable`（含暂停协议） |
| Progress | 确定态 percent 过渡；不确定态循环（reduced/off 静态） | 0.3s `slow`（`ease_in_out_circ`） | 绘制期 `Tween` |
| Card | hoverable 阴影/边框过渡 | 0.2s `base` | `MotionValue` + `lerp_color` |
| Upload | 进度条过渡 | 0.3s `slow`（`ease_in_out_circ`） | 绘制期 `Tween` |
| Carousel | 切项平移 + clip | 0.5s（antd react-slick `speed`，命名常量）/ 主题 default | 绘制期 `Tween` + clip |
| Skeleton | 渐变扫光（替代旧透明度脉冲） | 1.4s 循环（antd `loading`，装饰常量）/ `linear` | 直接 `Animatable`（含暂停协议；`should_animate_status`） |
| Spin / SimpleLoading / DotLoading | 旋转 / 呼吸循环（既有） | 既有 | `_LoadingBase`（`should_animate_status`：reduced 仍转、off 静态） |
| Alert | 关闭 fade 离场 | 0.2s `base` | `OverlayMotion` |
| Fullscreen | 显隐 fade（服务语义即时生效） | 0.2s `base` | `OverlayMotion` |
| Show / 列表项（appear-leave） | 通用「退出中」机制 `ui/_presence.py`：`Show(transition=True)` 可选开启（默认 False 保持立即卸载）——退场期间保留挂载 / 占布局 / 不可命中，收尾后卸载；可中断、on_exit_done 恰好一次；可复用于 For / 路由 / display 列表项 | Show 0.2s `base`（enter/leave 主题 easing token）；其他调用方传 token | `Presence`（基于 `OverlayMotion`） |

**动效关闭行为**（两档语义不同，见 §8.1）：

- **`reduced`**：装饰动效（过渡 / 入场 / 离场 / 波纹 / 高亮）直接跳变终值、不注册
  controller；**状态反馈循环继续播放**（loading 三件套 / Progress indeterminate /
  Skeleton 扫光 / Badge processing），因为它们回答的是"还在进行还是卡死了"。
- **`off`**：以上状态循环一并停止 → 静态形态 + 零注册 + 零动画帧。
- 两档都依赖完成回调的退场（浮层淡出、Message 移除、菜单关闭）由
  `AnimationManager.finish_all()` → `complete_immediately()` 落终值并触发清理；
  `AnimatedProps` 在 `update()` / 挂载动画时直接写入终值。

**未落地（自增强级 / 低优先）**：`Tree` / `Table` 展开箭头旋转
（antd 无内置动效，审计判定为非差距）、antd v6 Wave 的 `triggerType` / `colorSource`
组件级配置、`Progress` `status=active` 2.4s 流光。

### 8.7 组件级验收清单（新增动效必须自测）

每补一个组件动效必须同时补：

1. **降级路径**：无 `animation_manager` 直接跳终值、零注册；装饰动效在 `reduced` /
   `off` 都不播放；状态反馈循环只在 `off` 停止（`should_animate_status()`）；
2. **逐帧失效**：动画帧 `request_repaint()` 次数 > 0，`request_layout()` 次数 = 0
   （布局动画除外，且必须落在条目级布局根内）；
3. **分层验收**：动画稳定帧 token 只含条目层（浮层）或 `BASE_LAYER`（页面级状态过渡），
   `mark_all_layers_dirty` 不增加；
4. **收尾清理**：退场动画完成后 controller 注销、引用 / 定时器清理，
   依赖完成回调的路径在动效关闭时也执行回调；
5. **中断语义**：显隐 / 状态过渡可中断续播（从当前 pose/值继续），不跳回起点。

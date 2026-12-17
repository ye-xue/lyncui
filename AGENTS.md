# Tiny GUI 开发要求

> 契约分三层：**根契约**（本文，通用禁令）→ **目录级契约**（`src/**/AGENTS.md`，按路径自动注入）
> → **docs 教程**（细则 / 示例 / 验收）。冲突时**更具体者优先**；与代码冲突**以代码为准**，
> 把差异写进 PR / issue，**不要自行修改本文或目录级契约**。

## 开工前

### 三条门禁（每次改动后必跑，全绿才算完成）

```bash
.venv/Scripts/python.exe -m ruff check src tests examples   # 1. lint
.venv/Scripts/python.exe -m mypy src                        # 2. 类型
.venv/Scripts/python.exe -m pytest                          # 3. 测试（headless 默认）
```

与 [.github/workflows/ci.yml](.github/workflows/ci.yml) 同源；`uv run <tool>` 等价，若 `uv` 报
`Could not acquire lock` 就用上面的形式。基线 ruff 0 / mypy 0（仅 D2D / DComp 渲染器 override）/
pytest 全绿；真实后端需 `--windows-gui` 或 `TINY_GUI_REAL_WINDOW_TESTS=1`。

回归 bug **必须带用例**。新增 / 删除演示必须同步 `tests/example_smoke/demo_manifest.py`，窗口型演示
提供 `create_demo_window()`，会拉真实对话框的登记 `CLICK_EXCLUDED_DEMOS`（见 CHECKLIST §5）。

> **沙箱会话里 pytest 报 `[WinError 5]`**：先判环境，勿改断言。收集阶段被根目录 `tmp*` 残留目录
> 打断、`tmp_path` / `tmpdir` 夹具报错、`.pytest_cache` 写不进 —— 均是受限令牌限制，改用
> `pytest -o testpaths=tests -p no:cacheprovider` 重跑；权威基线以 CI 或非沙箱终端为准。机制与
> 完整绕过（含 `tmp_path`）见 [MANUAL_VERIFICATION_WINDOWS §5](docs/MANUAL_VERIFICATION_WINDOWS.md)。

### 停手条款

- 契约未覆盖的设计取舍、跨模块重构、删除公开 API —— **先问**，不要自行扩大改动范围。
- 规则与代码不一致时**以代码为准**，记录差异到 PR / issue，**不要改契约文件**。

### 收尾自检三问

交付前逐条自答，任一为「否」就不算完成：

1. **我读过该目录的契约了吗？** 改动 `src/tiny_gui/<pkg>/` 时，对应目录级 AGENTS.md 是否已注入并遵守？
2. **三条门禁跑了吗？** ruff / mypy / pytest 是否全绿，而不是「应该没问题」？
3. **我碰红线了吗？** 12 条红线逐条过一遍——尤其是布局出口、`paint_bounds`、`capture=False`、硬编码令牌。

### 任务路由

| 我要… | 先读 | 配套 |
|:---|:---|:---|
| 写 / 改组件 | §5 §6 §10–§12 §17–§19 + 红线 | [ui/AGENTS.md](src/tiny_gui/ui/AGENTS.md) · [CHECKLIST](docs/CHECKLIST_component.md) |
| 视觉设计 / 评审 | §6 §17 | [ui/AGENTS.md](src/tiny_gui/ui/AGENTS.md) · [GUIDE_design](docs/GUIDE_design.md) |
| 布局 / 尺寸 | §5 §19 | [layouts/AGENTS.md](src/tiny_gui/ui/layouts/AGENTS.md) · [GUIDE_layout](docs/GUIDE_layout.md) |
| 效果器 / 包装组件 | §8.3 §18 | [effects/AGENTS.md](src/tiny_gui/ui/effects/AGENTS.md) |
| 主题 / 颜色 / 令牌 | §6 §17 | [theme/AGENTS.md](src/tiny_gui/theme/AGENTS.md) |
| 事件 / 命中 / 光标 | §9 §18 | [window/AGENTS.md](src/tiny_gui/ui/window/AGENTS.md) · [GUIDE_event](docs/GUIDE_event.md) |
| 浮层 / 弹窗 / 服务 | §13 | [overlay/AGENTS.md](src/tiny_gui/ui/overlay/AGENTS.md) |
| 动画 / 定时 / 响应式 | §8 §4 | [core/AGENTS.md](src/tiny_gui/core/AGENTS.md) · [GUIDE_animation](docs/GUIDE_animation.md) |
| 表单类组件 | §10 §11 §17 | [form/AGENTS.md](src/tiny_gui/ui/form/AGENTS.md) |
| 平台 / 渲染后端 | §7 | [platform/AGENTS.md](src/tiny_gui/platform/AGENTS.md) · [GUIDE_rendering](docs/GUIDE_rendering.md) · [ADR 0003](docs/adr/0003-renderer-interface.md) |
| 多窗口 / App | §24 | [window/AGENTS.md](src/tiny_gui/ui/window/AGENTS.md) · [GUIDE_lifecycle](docs/GUIDE_lifecycle.md) |
| 发布版本 X.Y.Z | 收到「发布版本 X.Y.Z」后读并执行 [docs/RELEASE.md](docs/RELEASE.md) | [release.yml](.github/workflows/release.yml) |

### 组件红线 12 条（违反即返工）

1. 布局只走 `layout(constraints)`，出口 `constraints.constrain()`；子组件必须 `layout()` → `set_bounds_internal(x, y, w, h)`（§5 / §19）。
2. 渲染用局部 (0,0) 坐标；绘制范围超出布局矩形必须重写 `paint_bounds()`（§18）。
3. 视觉矩形与命中矩形分离（`_icon_rect()` / `_hit_rect()`）；命中前先做区域守卫，负局部坐标不得 `int()` 截断（§18）。
4. 颜色 / 字号 / 间距 / 圆角只读主题 token 或 `ui/_metrics.py`，禁止硬编码（§6 / §17）。
5. 枚举参数 `Union[Enum, str]` + `convert_enum`；内部只比枚举，不预留未实现成员（§15）。
6. 样式 / 尺寸参数默认 `None`，经 `effective_xxx` 统一出口，具体值优先（§17）。
7. 所有构造参数都有 property；机械样板用 `reactive_attr`（§11 / §12）。
8. 便捷事件回调接收原生 `Event`；容器悬停 / 移出**必须** `capture=False`，**禁止** `capture=True`（会收到子组件 LEAVE，误判整体移出）（§9.2 / §22）。
9. 沿 `logical_parent` 冒泡的面板事件先判 `event.target is not self`（§9.4）。
10. 动画用核心设施；直接 `Animatable` 每帧 `request_repaint()`；浮层显隐只用绘制期属性（§8.4 / §8.5 / §8.7）。
11. 包装 / 效果组件布局透明代理：父约束原样下传，自身尺寸取子组件 `layout()` 返回值（§8.3）。
12. `disabled` 只禁交互，不覆盖语义色（§6 / §10）。

## 架构契约

### 1. 分层架构与职责分离

三层严格分离，**严禁反向依赖与跨层业务逻辑**：**平台层**只做「OS API → 统一 `Event` → `Window`」
翻译转发，**窗口层**负责生命周期 / 渲染循环 / 焦点 / 浮层宿主，**组件层**自治布局与渲染。

- 平台层**不感知焦点**：键盘事件交给 `Window`，由 `FocusManager` 定接收者。
- **一棵声明树、两种父链**：布局 / 绘制 / 命中跟 `parent`，声明 / 事件 / context 跟 `logical_parent`（§13）。
- **z 序唯一来源**：条目插入序；层名不参与。

### 2. 逻辑像素与 DPI 缩放

全面使用**逻辑像素**（浮点）；渲染层按窗口 DPI 转物理像素。**严禁**用物理像素做组件布局计算。

### 3. 组件自治与生命周期

- `render` 自包含；`before_mount` / `on_mount` / `on_unmount` 管理资源。
- `unmount()` 只清订阅、保留绑定 getter，再 `mount()` 可重建；生命周期 effect 是销毁语义，需在 `on_mount` 重建。
- 事件三阶段（Web DOM）：`on()` 走目标 + 冒泡，`on(capture=True)` 只走捕获，任何阶段可 `stop_propagation()`。

### 4. 响应式数据驱动

用 `Signal` / `Memo` 管理状态；property setter 由 `_wrap_property_setter` 自动包装，赋值时识别响应式值
并建订阅，触发 `request_layout()` / `request_repaint()`。`request_layout()` 归因到布局脏组，下一帧只重排
该组；结构性变化回退整窗布局；`request_repaint()` 只标重绘。

- **组件不解析 callable**：属性只接收静态值或响应式对象，不接受普通 `lambda`；组件内**不得**判 `callable()`。
- **严禁自行处理订阅**：不得导入 `is_reactive`、不得用 `create_effect` 做属性绑定；绑定只由
  `_wrap_property_setter` → `bind()` 完成。控制流组件豁免。
- `create_effect()` 只用于**生命周期副作用**（`on_mount` 监听外部数据，卸载自动清理）。

> 细则见 [core/AGENTS.md](src/tiny_gui/core/AGENTS.md)。

### 5. Flutter 风格单次约束驱动布局

> **Constraints go down. Sizes go up. Parent sets position.**

唯一入口 `layout(constraints)`；约束向下、尺寸向上、父决定位置、每帧每子只算一次、出口
`constraints.constrain(w, h)`。语义词汇为 `Row` / `Column` / `Flexible` / `Expanded` / `Spacer` /
`Wrap` / `Stack` / `Align` / `Padding` / `SizedBox` / `Container`；AntD 栅格与 CSS 参数已删除。

- **必须**：flex STRETCH 首遍即传 tight 交叉轴；固定尺寸容器用 `additional.enforce(constraints)` 取交集；
  用户尺寸经 `effective_xxx` 在 `get_preferred_size()` 返回。
- **严禁**：`render()` 里算尺寸；忽略父约束；`layout()` 里遍历父链；同子每帧 `layout()` 超过一次；改写父分配尺寸。
- **尺寸先测内容**：内容驱动容器先 `get_preferred_size()` 量宽，**不得**用可用宽均分（两字标签会被拉到 250px）。

### 6. 主题与令牌契约

四层：`SeedTokens` → Map → Alias → Component。组件只读 Alias + Component；**Map 可覆盖不可读**。

- 颜色走 resolver（`button_colors` / `tag_colors` / `alert_colors`），尺寸 / 间距走 `_metrics.py`；
  **禁止**拼 Map token 名、**禁止**硬编码色值 / 字号 / 行高 / 间距 / 圆角。
- ComponentToken 经 `resolve_component_tokens()`；`TOKEN_META` 覆盖每个 schema key，新增 key 补测试。
- 优先级 **实例参数 > 组件覆盖 > size 档位 / schema 默认 > Alias 默认**；`overrides` 未知 key 抛 `ValueError`；
  切换一律 `set_theme(注册名)`。
- **动态读取**：render / layout 时读 `current_theme`；**禁止**在类属性 / 模块常量 / `__init__` 默认参数缓存主题值；
  `effective_xxx` 默认参数一律 `Optional = None`。
- `disabled` **只禁交互、不覆盖语义色**；compact 尺寸只读 `theme.*` / `_metrics.py`。

> 视觉细则以 [GUIDE_design](docs/GUIDE_design.md) §2/§3 为唯一来源；令牌架构细则见
> [theme/AGENTS.md](src/tiny_gui/theme/AGENTS.md) 与 [ADR 0006](docs/adr/0006-theme-token-layers.md)。

### 7. 平台无关性目标

平台抽象边界必须保留；**去 hwnd 化的渲染目标抽象按 ADR 0003 暂缓**（由第二个真实后端驱动，不预先设计）。

- 平台功能只经 `ISystem` / `IWindow` / `IMessageLoop` / `IRenderer` / `IGraphicsContext`；`WindowManager` 是后端内部助手。
- `window_handle` 是**不透明 token**，渲染器之外不得解释；UI 层不得新增 `Window.hwnd` 读取（两个受限逃逸口由 `Window` 持有）。
- 输入法、拖拽选择等复杂交互放组件层 / 窗口层。
- 生产后端仅 Windows（DComp 分层 / D2D 单层，按 `TINY_GUI_RENDERER`）；新增后端必须实现四个接口 +
  `get_backend_capabilities()` 并接入 `tests/platform/conformance/`。

> 能力表见 [GUIDE_implementation_patterns §7](docs/GUIDE_implementation_patterns.md#7-平台后端现状)。

### 8. 帧调度与动画系统

**核心能力优先，禁止自造轮子**：逐帧变化 → `AnimationController` + `Tween` / `CurvedAnimation` 或
`AnimatedProps`；定时点 → `window.timer_manager`；焦点 / 捕获 → `focus_manager`；浮层 → `ui/overlay/`；
主线程 / 后台 → `event_loop.post_event` / `run_in_background`；属性绑定 → `_wrap_property_setter`（§4）。

**禁止**：`time.time()` / `time.monotonic()` 手工插值；`set_interval(cb, 16)` 当帧循环；`threading.Timer`
做 UI 定时；自建 easing / lerp。`time.*` 仅允许性能统计与平台输入时序守卫（如 IME）。

#### 8.1 帧调度

Flutter VSync 模型：空闲自动停帧、节拍单通道。首选 `FrameClock`（`DwmFlush` 对齐垂直同步）；不可用时退
`SetTimer` + `WM_TIMER`（15.6ms 量化，**只作兜底**，不得作新平台默认）。`_frame_scheduled` /
`_frame_timer_active` 防重复；不可见窗口 `_suspend_frame_loop()` / `_resume_frame_loop()`；
`AnimationManager._MAX_DELTA = 1/15`。

#### 8.2 定时任务与动画的边界

| 变化性质 | 机制 | 空闲开销 |
|:---|:---|:---|
| 每帧连续变化（透明度 / 位移 / 旋转） | 动画系统 | 动画期 60fps（合理） |
| 定时点触发（N 秒后隐藏 / 切换 / 闪烁） | `timer_manager.set_timer` / `set_interval` | **零渲染** |
| 事件驱动瞬时（hover / 拖拽 / 滚动） | 单次 `request_repaint()` | 零渲染 |

UI 更新必须在主线程（`set_scheduler()`）。**严禁**借动画帧循环做定时，**严禁**让 `is_animation_active()` 恒 True。

#### 8.3 隐式动画：AnimatedProps

唯一属性驱动隐式动画组件（`ui/display/animated_props.py`）：逐帧 `setattr`，子组件零感知、**失效职责在子组件**。
**布局透明代理**：父约束原样下传，自身尺寸取子组件 `layout()` 返回值（按自身收缩会让填充型子组件没有动画余量）。
目标属性必须存在且可插值，否则构造 / `update()` 抛 `ValueError`；构造 kwargs 只是默认快照，只有 `update()` 启动动画。
动画目标是配置型属性（`preferred_width` / `preferred_height`），不是布局结果 `width` / `height`。

#### 8.4 核心能力优先（禁止自造轮子）

见本节开头禁令。**动效策略与令牌统一走 `ui/motion.py`**（`should_animate` / `should_animate_status` /
`motion_duration` / `motion_curve` / `MotionValue`），浮层显隐用 `ui/overlay/_motion.py`；**禁止**自建动效
开关或快照时长。装饰动效判 `should_animate()`（`reduced` 停），状态循环（loading / Progress / Skeleton）判
`should_animate_status()`（仅 `off` 停）；偏好须挂载前读取。`dispose()` / `revive()` 须成对。

#### 8.5 直接 Animatable 的逐帧失效义务

**直接实现 `Animatable`（注册到 `AnimationManager`）的组件，必须在 `on_animation_frame`（或 controller
listener）里对本帧变化区域调 `request_repaint()`。** 分层渲染下 `paint_layers` 经 `should_paint_layer`
跳过干净视觉组，脏标记只能由 `request_repaint()` / `request_layout()` 上报；不逐帧失效 → 帧循环空转、
该层永不重绘。

- **无需额外处理**：单层 / headless 整窗重绘；setter 驱动的动画（`AnimatedProps` / `Collapse`）由子组件失效。
- **暂停协议白名单**：只有「恢复可见后可续播」的循环动画（`_LoadingBase`）实现 `is_animation_paused()`；
  依赖 `on_end` 清理的退场动画**不得**实现。
- **收尾帧**：淡出最后一帧虽已 `visible=False`，仍对「隐藏但 `should_paint_layer` 为真」的浮层组绘制一次。

#### 8.6 时间单位约定

| 场景 | 单位 | 命名 | 示例 |
|:---|:---|:---|:---|
| UI 组件 / 服务公开参数 | 秒（`float`） | 无后缀，docstring 标注「秒」 | `duration=0.3` / `interval=3.0` |
| `TimerManager`、平台 / OS 接口 | 毫秒（`int`） | `_ms` 后缀 | `set_timer(cb, interval_ms=...)` |
| 内部毫秒常量 | 毫秒 | 大写 `_MS` 后缀 | `_BLINK_INTERVAL_MS` |

边界转换显式 `int(seconds * 1000)`；`duration=0` 表示不自动关闭，新增时间参数必须定义零值行为；
**禁止**同一语义混用秒与毫秒。

#### 8.7 浮层动画：绘制期属性优先

浮层显隐 / 堆叠让位 / 淡入淡出**只用绘制期属性**（opacity / transform / scale / clip / 内部几何），
**动画帧禁止 `request_layout()`**。布局动画（滚动吸附 / `Collapse` / `AnimatedProps` 改布局属性）允许
`request_layout()`，但必须落在**条目级布局根**内（ADR 0008）：只重排该条目、只标脏该条目视觉组，
**不得**触发整窗布局或 `mark_all_layers_dirty`。滚动偏移必须按 §18 在 layout 中烤进子组件 offset。

> 验收：稳定帧 tokens 只含条目层、不含 `BASE_LAYER`。机制见 [GUIDE_animation](docs/GUIDE_animation.md) §5。

### 9. 事件处理

#### 9.1 消息到事件

优先级：用户输入 > 事件队列帧交付 > `WM_PAINT` > `WM_TIMER`（无 DWM 时兼作帧回退）。`WM_PAINT` 必须
立即处理并 `EndPaint`；`WM_DESTROY` 必须清理资源、释放窗口并发送 `WindowEvent.CLOSED`。

> 完整流转图与消息表见 [window/AGENTS.md](src/tiny_gui/ui/window/AGENTS.md) · [GUIDE_event_priority](docs/GUIDE_event_priority.md)。

#### 9.2 三阶段事件流

| API | 阶段 | 方向 | 用途 |
|:---|:---|:---|:---|
| `on(type, cb)` | 目标 + 冒泡 | 内 → 外 | 组件处理、事件委托 |
| `on(type, cb, capture=True)` | 捕获 | 外 → 内 | 拦截事件 |
| `off(type, capture=False)` | — | — | 移除对应阶段 |

- 任何阶段 `stop_propagation()` 都停止后续传播。
- **拦截子组件交互用 hit-testing**（重写 `find_component_at` 返回自身），不是 `capture=True`。
- **ENTER / LEAVE 沿公共祖先链分发且不冒泡**（对齐 DOM `mouseenter` / `mouseleave`）；但**合成事件仍走捕获阶段**，
  所以祖先的 `capture=True` 会收到子组件 LEAVE —— 故**容器 hover 必须用目标阶段**，自行维护 `_hovered`。
- `CLICK` 仅按下 / 释放命中同一目标时合成；双击按目标隔离。
- `request_mouse_capture()` 必须与平台 `SetCapture` 联动。
- 同组件同事件可注册多个监听器：`on()` 追加不覆盖，`off(type, callback)` 移除单个。

#### 9.3 坐标系与事件对象

`event.mouse.x/y` 是窗口客户区逻辑像素；handler 内用 `event.local_x` / `event.local_y`。
**禁止**手写 `event.mouse.x - self.x`、**禁止**调 `get_absolute_position()` 换算、**禁止**修改 `event.mouse`。
`event.target` 固定、`event.current_target` 是当前处理者；测试直调 handler 必须设 `evt.current_target = comp`。

#### 9.4 树的双重身份（宿主父 vs 逻辑父）

| 关注点 | 跟随 |
|:---|:---|
| 布局 / 绘制 / 命中 / 绝对坐标 / ENTER-LEAVE | `parent`（宿主层） |
| 捕获冒泡 / `use_context` / owner 级联 / 生命周期归属 | `logical_parent`（声明处） |

- `logical_children` 是**只读投影**，绝不驱动 layout / mount / unmount。
- 外点关闭由宿主处理；**锚点触发器矩形内不算外部**；是否消费由 `consume_outside_press` 决定（默认 `False`）。
- **面板 / 级联菜单**：沿 `logical_parent` 冒泡的面板事件处理前必须判 `event.target is not self`。
- **触发器守卫**：面板开关判定要检查点击是否落在触发器矩形内，否则首击关闭或选完重开。

### 10. 参数三层分类原则

判断标准：**框架是否读取该属性**。框架读 → 基类；多组件共享 → 通用规范；组件独有 → 私有参数。

- **Layer 1 基类**：`key` / `id` / `renderer` / `offset_x, offset_y` / `x, y` / `width, height` / `visible` /
  `disabled` / `parent, _children` / `_position_dirty` / `on_click` 等。基类必须精简。
- **Layer 2 通用**：样式覆盖 `type` / `size` / `color` / `font_size` / `border_radius` / `height` 默认 `None`；
  行为参数 `on_change` / `on_close` / `child` / `children` / `items` 有默认值且运行期可替换 / 置 `None`。
- **Layer 3 私有**：布局（`padding` / `spacing` / `margin` / 对齐）、内容（`text` / `placeholder` / `checked` / `value`）、
  外观（`only_text` / `round` / `plain`）。

`padding` / `spacing` 不属于基类；`super().__init__(**kwargs)` **禁止传业务参数**；构造器顺序 = 基类 → 通用 →
样式覆盖 → 私有 → 行为 → 子组件；样式默认一律 `None`；`disabled` 用基类属性（`enabled` 只读反），不重复定义。

**命名**：值绑定 `value`；布尔勾选 `checked`；展示文本 `text`；语义子集可自描述（`target_keys` / `percent` / `count`）。

### 11. 属性赋值规范

属性分两类：**声明式**（`reactive_attr`，首选）与**手写 property**（含额外逻辑）；都由框架统一处理响应式绑定，
构造器直接赋值。

- **声明式**：`reactive_attr` 封装「相等守卫 / 枚举转换 / 失效通知 / 响应式绑定」；`super().__init__()` 后直接赋值。
- **手写保留场景**：缓存清理、子组件重建、钳制 / 校验、多字段联动、计算默认值 / 只读派生（`effective_xxx`、`Modal.visible`）。
- **依赖字段初始化**：setter 相等守卫里读的私有字段必须在首次 setter 调用前初始化，且**不得**在 `super()` 之前；
  统一放 `super()` 之后并注释。**唯一例外**：基类 kwargs 循环会在 `super()` 期间回调同名 setter
  （`Window.title/width/height`、`Modal.visible`、picker 虚拟钩子），须前置初始化并注释。
- **赋值顺序**：① 按依赖顺序；② init 阶段 setter 条件不满足直接赋私有字段；③ 内建同名参数（`max` / `min`）不作
  property 名；④ `width` / `height` 是布局结果，用户尺寸走 `preferred_width` / `preferred_height` / `effective_xxx`；
  ⑤ 非 property 状态直接赋私有字段；⑥ 控制流组件的 `create_effect` / `_is_reactive` 不受本规范约束。

### 12. Property 定义规范

所有 `__init__` 参数都要有**声明式属性**或**手写 property**。

- **`reactive_attr`**：`default`（惰性默认值）、`invalidates`、`enum`（经 `convert_enum`）。
- **invalidates**：尺寸 / 文本 / 内边距 / 换行 / 行列数 / 对齐 / 布局参与项 → `"layout"`；颜色 / 边框 / 透明度 /
  纯视觉状态 → `"repaint"`；无渲染影响 → `None`。
- **类型注解**（mypy 0 基线）：Optional 具体值与 int 默认值赋 float 必须显式注解；构造器保留 `convert_enum`。
- **手写 property 必须**：相等守卫；`request_repaint()` / `request_layout()`；枚举走 `convert_enum`；缓存清理在 setter 内。
- **计算默认值走 `effective_xxx`**（§17），render / layout 只读 `effective_xxx`。
- **构造期依赖**：新增 property 前确认子组件是否在构造 / setter 中读它（如 `preferred_height` 必须先于
  `options` / `value` 赋值），被依赖者先赋值并注释。

### 13. 浮层宿主（OverlayHost）与浮层组件

模型：**一棵声明树 + `OverlayHost` 组件 + 有序命名层**（ADR 0004）。浮层是组件树里的真实节点，不是栈里的特殊对象。

```
Window
└── OverlayHost                      # 唯一直接子组件（tight 窗口）
    ├── BaseLayer                    # 内容区
    └── OverlayLayer "loading" / "modal" / "popover" / ...
```

- **z 序唯一来源**：条目插入序（底 → 顶）；**层名与层顺序不参与** z 序，调整只用 `to_front` / `to_back`。
- **层是语义预设**：`layers=` 只决定默认 barrier / focus_trap 与容器归属；`dropdown` / `fixed` / `sticky` 归一为 `popover`。
- **命中三态**：按插入序反向 —— 命中浮层组件 → 该组件；barrier 未命中 → `None`（不穿透）；其余 → `BaseLayer`。
- **视觉组**：内容区 → `BASE_LAYER`，每个可见条目一个 token；嵌套宿主不是独立视觉组。
- **`hide()` ≠ `close()`**：前者只切可见性（条目仍在层内），后者 release 出层但保留实例；**dispose 是终态**
  （再次 adopt 抛 `RuntimeError`）。
- **惰性采用**：挂载不建层，首次 `show()` 才 adopt；`show()` / 重复 adopt / 服务新增条目都置顶。
- **焦点**：barrier + `focus_trap` 条目打开时移入焦点，关闭 / release / dispose 归还；Modal / Drawer / Fullscreen
  走 `sync_focus_trap()`，Picker 用 `set_focus_scope()` 限制 Tab。
- **禁止**：旧栈 / 管理器 API（`content_stack` / `overlay_manager` / `push` / `pop`，0.8 已删）；依赖层名推导 z 序；
  在浮层内读 `get_root_window()` 手工定位（用 `placement=`）；把服务当全局单例。

> 完整 API 表、生命周期契约、服务族返回规则见 [overlay/AGENTS.md](src/tiny_gui/ui/overlay/AGENTS.md) 与
> [GUIDE_overlay](docs/GUIDE_overlay.md)。

### 14. 数据节点类的 children 默认值规范

`MenuItem`、`TreeNode` 等数据节点类的 `children` 默认值应为 `None` 而非 `[]`（`None` = 未传入，避免可变默认
参数陷阱）；`if item.children:` 对两者都是 falsy。

### 15. `convert_enum` 字符串转换规则

`convert_enum` 匹配前统一规范化（小写、去 `_` / `-`），故 `"topRight"` / `"top_right"` / `"TOPRIGHT"` 均可。
枚举成员仍用 Python 大写命名，**不在组件里各写一套转换**。

### 16. 颜色转换工具方法

统一 `Color.from_hex()` / `Color.to_rgb()`，**禁止**重复定义 `_hex_to_rgb`；主题 token 已是 `Color` 实例，
**禁止** `from_hex` / `to_rgb` 往返。

### 17. effective_xxx 属性优先级规范

同时支持**枚举语义值**（`type` / `size`）与**具体值**（`color` / `height` / `font_size`）时，必须**具体值优先**，
并经 `effective_xxx` 只读 property 统一暴露。

**优先级链**：具体值 → 组件覆盖 → `type` / `size` 档位 / schema 默认 → 主题 Alias 默认。

- 布局 / 渲染**只读 `effective_xxx`**，不访问 `_xxx` 或档位映射表。
- 构造器具体值默认 `None`（枚举值与具体值分开存）；getter 返回 `Optional`，`effective_xxx` 返回确定类型。
- **禁止**定义与基类同名的 `height` / `width` property。`size` 三档 = `ComponentSize.SMALL/MEDIUM/LARGE`，默认 `MEDIUM`。

> 完整示例见 [GUIDE_implementation_patterns §17](docs/GUIDE_implementation_patterns.md#17-effective_xxx-完整示例)。

### 18. 坐标计算与渲染分离原则

**坐标在 layout 阶段算完；组件在局部 (0,0) 渲染，平移由框架 `paint()` 统一处理。**

- `offset_x/offset_y` 由 `set_bounds_internal()` 在 layout 中设；`x/y` 是绝对坐标惰性缓存，仅 hit-test /
  弹层定位 / 事件换算消费。
- **只覆写 `render()`，不覆写 `paint()`**；`paint()` 负责可见性、视口剔除、`save → translate(offset) → render → restore`。
- **超出布局矩形绘制必须重写 `paint_bounds()`** 返回保守边界（Shadow / Transform / Badge / 值文本）；对子树施加
  绘制期变换的组件置 `_allows_subtree_culling = False`。
- **严禁** `render` 里 `save/translate(offset)/restore` 或直接 `child.render(context)`；容器用 `child.paint(context)`。
- **滚动容器**：偏移烤进子组件 offset，不得新增 `get_child_offset()`，不得在 `find_component_at` 重复减偏移；
  效果组件必须同步覆写 `find_component_at()` 保证视觉与命中同源。
- **视觉矩形与命中矩形分离**：小热区拆 `_icon_rect()` 与 `_hit_rect()`；命中矩形不得反向挤压布局。
- **命中前先做区域守卫**；负偏移 / 输入区内坐标**不得被 `int()` 向零取整**。
- **树外绘制对象**：绘制前 `update_absolute_position(force=True)`。

### 19. 子组件布局完整性原则

**`layout()` 中必须用 `child.set_bounds_internal(x, y, w, h)` 设置完整位置与尺寸**；只设 `offset_x` / `offset_y`
会让依赖父指定尺寸的组件以 0×0 渲染。

- 标准流程：建子约束 → `child.layout(child_constraints)` → `child.set_bounds_internal(...)` → 更新自身尺寸 → 返回尺寸。
- **虚拟滚动例外（仅视口外）**：只更新主轴 `offset`、尺寸沿用上一帧；视口内或需重新测量必须走标准流程。
- **窄宽内容**：放不下可见文本的元素不绘制，剩余数量计入溢出提示（`+N`），禁止画空白块。

### 20. 模块依赖与导入源原则

`core < theme < platform < ui`，**严禁反向依赖**，统一资源从核心层导入。

- 纯值类型（`Rect` / `Color` / `Font`）定义在 `core/graphics.py`，必须 `from ..core import ...`。
- 平台抽象接口（`IGraphicsContext` / `IRenderer` / `Path`）在 `platform/rendering.py`，必须
  `from ..platform.rendering import ...`；该模块运行时**不持有**值类型，`Rect` 从此导入抛 `ImportError`。
- **禁止**：`core/` 反向 `from ..platform.rendering`；`theme/` 导入值类型；新代码 `from ..platform.rendering import Rect`；
  导入已删除的 `ContentStack` / `OverlayManager` / `content_stack`。
- **新增图形值类型**：`core/graphics.py` 定义 → `core/__init__.py` 的 `__all__` 导出 →
  `platform/rendering.py` 的 `TYPE_CHECKING` 补导入 → 更新文档。

### 21. store 使用规范

1. **store 不是 getter**：`Text(text=store.x)` 是构造时快照；响应式展示用 `create_memo(lambda: store.x.y)`。
2. **禁止**不可变更新 + `set_store` 混写；除 reconcile 外优先就地更新（路径级通知）。
3. `For(each=store_list, key=..., builder=...)` 支持 store 列表；行内字段突变不重建行，细粒度更新交给 builder 内 memo。
4. 整体替换产生新代理身份，字段突变保持身份；**`unwrap` 不产生订阅 / 通知**，禁止把结果传回属性。
5. **主线程独占**：store 读写含主线程断言；后台写值须经 `run_in_background` 回主线程。

**ErrorBoundary**：捕获子树 effect 异常与 builder 构造异常，`reset()` 恢复；**不捕获**用户事件回调异常。

### 22. `on` 双语义与事件注册

| 名称 | 位置 | 签名 | 用途 |
|:---|:---|:---|:---|
| 模块函数 `on` | `core/reactive.py` | `on(deps, fn, *, defer=False)` | 响应式依赖包装 |
| `Component.on` | `ui/core.py` | `on(event_type, callback, *, capture=False)` | DOM 事件注册 |

1. 事件注册优先用构造参数（`on_click=` / `on_change=`）或 `component.on(EventType.X, cb)`；捕获拦截用 `capture=True`。
2. **便捷回调统一接收原生 `Event`**；业务回调载荷是**值**（不回传 `event.target.value`）。
3. 回调**运行期可更新**；未识别的 `on_*` 参数**必须报错**，不得静默忽略。
4. 响应式监听用模块函数：`self.create_effect(on(count, self._on_count_changed, defer=True))`。
5. 两者互不影响；注释写清指代哪个；事件回调异常**不**被 `ErrorBoundary` 捕获。

### 23. Context 注入与 create_selector 规范

**Context**：

1. `use_context` 只在 setup 阶段调用（`on_mount` 内 / builder 内），返回值一次性捕获；作用域外返回 `default`。
2. `value` 传 getter 会被解析为当时纯值；要细粒度响应就把 store 代理 / 含 getter 的容器放进值里，消费侧在 memo 中读。
3. 作用域基于「挂载遍历 + builder 执行期作用域链」；新增控制流 / 动态挂载组件**必须**走 `_run_builder` / `_mount_child`。

**create_selector**：

1. 列表选中态优先用它，**禁止**全表 memo / 全表重跑。
2. `key_of(item)` 是 **key 提取器**（可哈希），不是比较器；不可哈希抛 `TypeError`。
3. `None` = 未选中；返回谓词只订阅该 key 的布尔节点（O(1) 更新）；无 owner 场景 `dispose()`。

### 24. 多窗口与 App 运行时

- **循环上提**：`App` 独占唯一 `EventLoop` 与线程级 `IMessageLoop`；`Window` **不得**创建 / 启动 / 停止进程循环，
  `Window.close()` 只注销与清理自身。
- **单 UI 线程**：所有窗口同线程创建 / 布局 / 绘制 / 收发事件；跨线程统一 `event_loop.post_event`。
- **注册表与退出**：`App.create_window()` 默认 `open()`；默认最后窗口关闭退出，托盘 / 后台用
  `App(quit_on_last_window_closed=False)` + `app.quit()`。
- **单活动 App**：一个进程 / 线程只允许一个未 shutdown 的 `App`（第二个抛 `RuntimeError`）。
- **归属**：`get_root_window()` 只走 mount 缓存 + 父链；**禁止**读 active / current window 全局；已挂载组件跨窗口
  `add_child` / `insert_child` 抛 `ValueError`。
- **兼容 API**：`get_current_window()` / `set_current_window()` 已于 0.10 删除。

> 测试约定（headless 多窗口用 `HeadlessRunner` + `App.attach_window()` + `pump_frame()`）与运行时细节见
> [window/AGENTS.md](src/tiny_gui/ui/window/AGENTS.md) · [GUIDE_lifecycle](docs/GUIDE_lifecycle.md)。

## 附录

### Enum 使用规范

枚举统一在 `tiny_gui.ui.enums`，经 `tiny_gui.ui` re-export。顶层 `tiny_gui.Switch` 是**表单开关**，控制流
`Switch` / `Match` 只从 `tiny_gui.ui.control_flow` 成对导入。组件接受 `Union[Enum, str]`，构造器 / setter 用
`convert_enum()`，内部**只比枚举**。按领域拆分（`ButtonType` / `TagVariant` / `TextType` / `AlertType` /
`ProgressType` / `InputVariant` / `ModalType` / `MessageType` / `NotificationType` / `ConsoleType` /
`NotificationPosition` / `SortOrder` 等）；`ComponentType` 已废弃；**只对应已实现能力，不预留成员**。

扩展流程：`ui/enums.py` 定义 → `from ..enums import` → 签名 `Union[新枚举, str]` → `convert_enum` →
`ui/__init__.py` 导出。尺寸走 `ui/_metrics.py`，颜色走 resolver；禁止 `_SIZE_CONFIG` / `_TYPE_PREFIX`。

### 属性 setter 中的缓存清理

setter 只管业务逻辑：相等守卫、`request_repaint()` / `request_layout()`、缓存清理都在 setter 内完成。

### 日志使用规范

所有日志必须通过 `tiny_gui.core.logger` 的统一 `logger` 实例；**禁止** `print`、`logging.getLogger(__name__)` /
`basicConfig`、模块级 `logging.*`。级别 `debug` < `info` < `warning` < `error` < `exception`
（`except` 中记录，自动附堆栈）。

### 文档索引

| 文档 | 内容 |
|:---|:---|
| [README.md](README.md) | 使用指南、组件库、快速开始 |
| [docs/CHECKLIST_component.md](docs/CHECKLIST_component.md) | 组件检查清单、陷阱速查、交付协议、历史事故回归 |
| [docs/GUIDE_design.md](docs/GUIDE_design.md) | 视觉设计规范（antd v6 基准）：状态契约、逐项规范、验收矩阵 |
| [docs/GUIDE_implementation_patterns.md](docs/GUIDE_implementation_patterns.md) | 代码示例、实现细节、Enum / 令牌对照表 |
| [GUIDE_layout](docs/GUIDE_layout.md) · [GUIDE_rendering](docs/GUIDE_rendering.md) · [GUIDE_animation](docs/GUIDE_animation.md) · [GUIDE_event](docs/GUIDE_event.md) · [GUIDE_event_priority](docs/GUIDE_event_priority.md) · [GUIDE_overlay](docs/GUIDE_overlay.md) · [GUIDE_perf_overlay](docs/GUIDE_perf_overlay.md) · [GUIDE_reactive](docs/GUIDE_reactive.md) · [GUIDE_lifecycle](docs/GUIDE_lifecycle.md) · [GUIDE_cursor](docs/GUIDE_cursor.md) · [GUIDE_control_flow](docs/GUIDE_control_flow.md) | 各主题教程 |
| [CHEATSHEET_*.md](docs/) · [MIGRATION_*.md](docs/) · [adr/](docs/adr/) | 速查表 / 迁移对照 / ADR |

### 目录级契约（按路径自动注入）

`src/` 下的 AGENTS.md 会在工具触达该目录后的下一个请求自动注入，只对**该目录及其子目录**生效；
与根契约冲突时以**更具体者**为准。

| 目录 | 覆盖内容 |
|:---|:---|
| [src/tiny_gui/ui/AGENTS.md](src/tiny_gui/ui/AGENTS.md) | 组件编写：布局、坐标、命中矩形、属性、事件、交付清单 |
| [src/tiny_gui/ui/form/AGENTS.md](src/tiny_gui/ui/form/AGENTS.md) | 表单：受控值、校验双通道、IME、数字步进、弹层型控件 |
| [src/tiny_gui/ui/layouts/AGENTS.md](src/tiny_gui/ui/layouts/AGENTS.md) | 布局容器：单次约束驱动、交叉轴收紧、内容测量、虚拟滚动、滚动偏移 |
| [src/tiny_gui/ui/effects/AGENTS.md](src/tiny_gui/ui/effects/AGENTS.md) | 效果器：透明代理、paint_bounds、子树剔除、命中反变换 |
| [src/tiny_gui/ui/overlay/AGENTS.md](src/tiny_gui/ui/overlay/AGENTS.md) | 浮层：层模型、公开 API、生命周期、命中三态、焦点、服务 |
| [src/tiny_gui/ui/window/AGENTS.md](src/tiny_gui/ui/window/AGENTS.md) | 窗口：消息流、分发双路径、事件对象、点击合成、帧交付、多窗口 |
| [src/tiny_gui/core/AGENTS.md](src/tiny_gui/core/AGENTS.md) | 核心：依赖方向、响应式、脏标记、动画、帧时钟、定时、store、context |
| [src/tiny_gui/theme/AGENTS.md](src/tiny_gui/theme/AGENTS.md) | 主题：四层模型、消费纪律、ComponentToken、覆盖与切换、动态读取 |
| [src/tiny_gui/platform/AGENTS.md](src/tiny_gui/platform/AGENTS.md) | 平台层：职责边界、抽象接口、句柄不透明、值类型导入方向、后端候选链 |

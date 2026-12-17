# Tiny GUI 开发要求

> 契约分三层：**根契约**（本文，全仓通用底线与路由）→ **目录级契约**（`src/**/AGENTS.md`，按路径自动注入，承接该目录的实施细则）→ **docs 教程**（示例、验收与背景）。
> 规则冲突时，该目录适用的**更具体契约优先**；与代码不一致时**以代码为准**，把差异记入 PR / issue，不因实现偏差自行修改契约。完整细则只在负责它的契约里展开，本文只保留通用底线、索引与必要摘要。

## 开工前

### 三条门禁

**每次改动后必跑，全绿才算完成：**

```bash
.venv/Scripts/python.exe -m ruff check src tests examples   # 1. lint
.venv/Scripts/python.exe -m mypy src                        # 2. 类型
.venv/Scripts/python.exe -m pytest                          # 3. 测试（headless 默认）
```

与 [.github/workflows/ci.yml](.github/workflows/ci.yml) 同源；`uv run <tool>` 等价，若 `uv` 报 `Could not acquire lock` 就用上面的形式。基线 ruff 0 / mypy 0（仅 D2D / DComp 渲染器 override）/ pytest 全绿；真实后端需 `--windows-gui` 或 `TINY_GUI_REAL_WINDOW_TESTS=1`。

回归 bug **必须带用例**。新增 / 删除演示必须同步 `tests/example_smoke/demo_manifest.py`，窗口型演示提供 `create_demo_window()`，会拉真实对话框的登记 `CLICK_EXCLUDED_DEMOS`（见 [CHECKLIST §5](docs/CHECKLIST_component.md)）。

> 沙箱 pytest 报 `[WinError 5]` 先判环境、勿改断言：收集被根目录 `tmp*` 残留打断、`tmp_path` / `tmpdir` 夹具报错、`.pytest_cache` 写不进，均为受限令牌限制，可改用 `pytest -o testpaths=tests -p no:cacheprovider`；权威基线以 CI 或非沙箱终端为准，机制与含 `tmp_path` 的绕过见 [MANUAL_VERIFICATION_WINDOWS §5](docs/MANUAL_VERIFICATION_WINDOWS.md)。

### 停手条款

契约未覆盖的设计取舍、跨模块重构、删除公开 API —— **先问**，不要自行扩大改动范围。

### 收尾自检三问

交付前逐条自答，任一为「否」就不算完成：① 对应目录的 AGENTS.md 是否已读并遵守？② 三条门禁是否真的全绿？③ 12 条红线是否逐条过了——尤其是布局出口、`paint_bounds`、`capture=False`、硬编码令牌？

### 任务路由

| 我要… | 先读（通用底线见编号节，细则见目录契约） | 配套 |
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

> 以下是全仓通用底线与索引；每节的完整规范以链接的目录契约或教程为准，本文不再全文复述。

### 1. 分层架构与职责分离

平台层只做「OS API → 统一 `Event` → `Window`」的翻译转发，不感知焦点、不写 UI 业务；窗口层负责生命周期 / 渲染循环 / 焦点 / 浮层宿主；组件层自治布局与渲染。三层严格分离，**严禁反向依赖与跨层业务逻辑**。

- **一棵声明树、两种父链**：布局 / 绘制 / 命中 / 绝对坐标 / ENTER-LEAVE 跟 `parent`；事件捕获冒泡 / `use_context` / owner 级联 / 生命周期归属跟 `logical_parent`。
- **z 序唯一来源**：条目插入序；层名不参与。

> 细则：[window/AGENTS.md](src/tiny_gui/ui/window/AGENTS.md) · [overlay/AGENTS.md](src/tiny_gui/ui/overlay/AGENTS.md) · [core/AGENTS.md](src/tiny_gui/core/AGENTS.md)。

### 2. 逻辑像素与 DPI 缩放

全面使用**逻辑像素**（浮点）；渲染层按窗口 DPI 转物理像素。**严禁**用物理像素做组件布局计算。

### 3. 组件自治与生命周期

组件 `render` 自包含；资源在 `before_mount` / `on_mount` / `on_unmount` 管理。`unmount()` 只清订阅并保留绑定 getter，再次 `mount()` 可重建；生命周期 effect 是销毁语义，需在 `on_mount` 重建。事件传播见 §9.2。

> 运行时细则：[window/AGENTS.md](src/tiny_gui/ui/window/AGENTS.md) §7 · [GUIDE_lifecycle](docs/GUIDE_lifecycle.md)。

### 4. 响应式数据驱动

状态用 `Signal` / `Memo`，property setter 由 `_wrap_property_setter` 统一完成响应式绑定与失效：`request_layout()` 只标对应布局脏组，结构性变化才回退整窗；`request_repaint()` 只标重绘。**组件不解析 callable，不自行导入 `is_reactive` 或建立属性订阅**；`create_effect()` 仅用于生命周期副作用（控制流组件豁免）。

> 完整约束：[core/AGENTS.md](src/tiny_gui/core/AGENTS.md) §2–3。

### 5. Flutter 风格单次约束驱动布局

> **Constraints go down. Sizes go up. Parent sets position.**

唯一入口 `layout(constraints)`：约束向下、尺寸向上、父定位置，每子每帧只算一次，出口 `constraints.constrain(w, h)`；内容驱动容器先测内容再分配。**严禁**在 `render()` 算尺寸、忽略父约束、在 `layout()` 遍历父链、同子多次 `layout()` 或改写父已分配尺寸。

> 完整约束（STRETCH、固定尺寸交集、虚拟滚动等）：[layouts/AGENTS.md](src/tiny_gui/ui/layouts/AGENTS.md) · [ui/AGENTS.md](src/tiny_gui/ui/AGENTS.md) §1。

### 6. 主题与令牌契约

四层 `SeedTokens` → Map → Alias → Component：组件只读 Alias / Component，**Map 可覆盖不可读**。颜色走 resolver、尺寸 / 间距走 `ui/_metrics.py`，禁止硬编码；主题值在 `render` / `layout` 动态读取，**禁止缓存快照**；`disabled` 只禁交互、不覆盖语义色。

> 令牌架构、优先级、ComponentToken 与实例颜色：[theme/AGENTS.md](src/tiny_gui/theme/AGENTS.md) · [ADR 0006](docs/adr/0006-theme-token-layers.md)。视觉规范唯一来源：[GUIDE_design](docs/GUIDE_design.md) §2/§3。

### 7. 平台无关性目标

保留平台抽象边界：平台能力只经 `ISystem` / `IWindow` / `IMessageLoop` / `IRenderer` / `IGraphicsContext` 访问；`window_handle` 是**不透明 token**，UI 不得新增 `Window.hwnd` 读取。生产后端仅 Windows，新后端须实现统一接口、声明 `get_backend_capabilities()` 并通过 `tests/platform/conformance/`。渲染目标去 hwnd 化按 [ADR 0003](docs/adr/0003-renderer-interface.md) 暂缓，由第二个真实后端驱动。

> 职责边界、导入方向与 headless：[platform/AGENTS.md](src/tiny_gui/platform/AGENTS.md)。

### 8. 帧调度与动画系统

**核心能力优先，禁止自造轮子**：逐帧连续变化用 `AnimationController` + `Tween` / `CurvedAnimation` 或 `AnimatedProps`；定时点用 `window.timer_manager`；焦点 / 捕获用 `focus_manager`；主线程 / 后台用 `event_loop.post_event` / `run_in_background`；属性绑定只走 `_wrap_property_setter`。**禁止** `time.time()` / `time.monotonic()` 手工插值、`set_interval(cb, 16)` 当帧循环、`threading.Timer` 做 UI 定时、自建 easing / lerp；`time.*` 仅用于性能统计与平台输入时序守卫。

#### 8.1 帧调度

VSync 模型：空闲自动停帧、节拍单通道。首选 `FrameClock`；不可用时才退 `SetTimer` + `WM_TIMER`（15.6ms 量化，仅兜底）。内部调度标志、挂起协议与 Delta 钳制见 [core/AGENTS.md](src/tiny_gui/core/AGENTS.md) §4–5、[window/AGENTS.md](src/tiny_gui/ui/window/AGENTS.md) §6。

#### 8.2 定时任务与动画的边界

每帧连续变化用动画系统；定时点用 `timer_manager`；事件驱动瞬时只 `request_repaint()`。**严禁**借动画帧循环做定时或让 `is_animation_active()` 恒 `True`；时间参数单位与零值行为见 §8.6。

#### 8.3 隐式动画：AnimatedProps

隐式动画统一用 `AnimatedProps`：目标是可插值的**配置型属性**（非布局结果），构造 kwargs 只是默认快照，只有 `update()` 启动动画；布局透明代理且失效归子组件。完整契约见 [ui/AGENTS.md](src/tiny_gui/ui/AGENTS.md) §8、[effects/AGENTS.md](src/tiny_gui/ui/effects/AGENTS.md) §6。

#### 8.4 核心能力优先（禁止自造轮子）

动效策略、开关、时长、曲线统一走 `ui/motion.py`（`should_animate` / `should_animate_status` / `motion_duration` / `motion_curve` / `MotionValue`），浮层用 `overlay/_motion.py`。**禁止**自建动效开关或快照时长；装饰动效 `reduced` 停，状态循环仅 `off` 停，偏好须挂载前读取。`dispose()` / `revive()` 须成对。细则见 [ui/AGENTS.md](src/tiny_gui/ui/AGENTS.md) §8、[core/AGENTS.md](src/tiny_gui/core/AGENTS.md) §4。

#### 8.5 直接 Animatable 的逐帧失效义务

**直接实现 `Animatable` 的组件必须对每帧变化区域 `request_repaint()`。** setter 驱动的 `AnimatedProps` / `Collapse` 由子组件失效；暂停协议白名单、单层 / headless 例外与收尾帧规则统一见 [core/AGENTS.md](src/tiny_gui/core/AGENTS.md) §4。

#### 8.6 时间单位约定

UI 组件 / 服务公开时间参数用**秒**（`float`，无后缀）；`TimerManager` / 平台接口用**毫秒**（`int`，`_ms` 后缀）；边界显式 `int(seconds * 1000)`，`duration=0` 表示不自动关闭。命名、内部常量与零值规则见 [core/AGENTS.md](src/tiny_gui/core/AGENTS.md) §6。

#### 8.7 浮层动画：绘制期属性优先

浮层显隐 / 让位 / 淡入淡出只用**绘制期属性**，动画帧禁止 `request_layout()`。布局动画允许 `request_layout()`，但必须落在**条目级布局根**内，不得触发整窗布局或 `mark_all_layers_dirty`。滚动偏移按 §18 烤进子组件 offset；验收与实现见 [overlay/AGENTS.md](src/tiny_gui/ui/overlay/AGENTS.md) §7、[ADR 0008](docs/adr/0008-overlay-entry-layout-root.md)。

### 9. 事件处理

#### 9.1 消息到事件

优先级：用户输入 > 事件队列帧交付 > `WM_PAINT` > `WM_TIMER`（无 DWM 时兼作帧回退）。`WM_PAINT` 必须立即处理并 `EndPaint`；`WM_DESTROY` 必须清理资源、释放窗口并发送 `WindowEvent.CLOSED`。完整消息流见 [window/AGENTS.md](src/tiny_gui/ui/window/AGENTS.md) §1。

#### 9.2 三阶段事件流

`on(type, cb)` 走目标 + 冒泡，`on(type, cb, capture=True)` 只走捕获，任何阶段可 `stop_propagation()`。**拦截子组件交互用 hit-testing，不靠 `capture=True`**；容器悬停 / 移出**必须 `capture=False`**，因为子组件 LEAVE 仍走捕获阶段；ENTER / LEAVE 沿公共祖先链分发且不冒泡。事件注册、坐标与点击合成细则见 [window/AGENTS.md](src/tiny_gui/ui/window/AGENTS.md) §2–4、[ui/AGENTS.md](src/tiny_gui/ui/AGENTS.md) §5。

#### 9.3 坐标系与事件对象

`event.mouse.x/y` 是窗口客户区逻辑像素，handler 内用 `event.local_x` / `event.local_y`；`event.target` 固定、`event.current_target` 为当前处理者。**禁止**手写 `event.mouse.x - self.x`、调 `get_absolute_position()` 换算或修改事件鼠标数据。细则见 [window/AGENTS.md](src/tiny_gui/ui/window/AGENTS.md) §3。

#### 9.4 树的双重身份（宿主父 vs 逻辑父）

表格与完整规则见 [overlay/AGENTS.md](src/tiny_gui/ui/overlay/AGENTS.md) §6。要点：布局 / 绘制 / 命中 / 绝对坐标跟 `parent`，事件捕获冒泡 / context / 生命周期跟 `logical_parent`；`logical_children` 是只读投影，不驱动 layout / mount / unmount；沿 `logical_parent` 冒泡的面板事件必须判 `event.target is not self`。

### 10. 参数三层分类原则

按**框架是否读取该属性**分层：框架读 → 基类；多组件共享 → 通用规范；组件独有 → 私有。样式 / 尺寸覆盖默认 `None`；构造器顺序固定为基类 → 通用 → 样式覆盖 → 私有 → 行为 → 子组件；`super().__init__(**kwargs)` 禁止传业务参数；`disabled` 用基类属性。完整分层、覆盖参数表与命名规则见 [ui/AGENTS.md](src/tiny_gui/ui/AGENTS.md) §4。

### 11. 属性赋值规范

属性用 `reactive_attr`（首选）或手写 property，构造器直接赋值，响应式包装与失效由框架统一处理。手写只保留给缓存清理、子组件重建、钳制校验、多字段联动、计算默认 / 派生值；**依赖字段**必须在首次 setter 调用前初始化并注释，构造器按依赖顺序赋值。完整规则见 [ui/AGENTS.md](src/tiny_gui/ui/AGENTS.md) §4。

### 12. Property 定义规范

所有 `__init__` 参数都要有 property；`reactive_attr` 封装默认值、枚举转换与 `invalidates`（布局 `"layout"` / 视觉 `"repaint"` / 无影响 `None`）；手写 setter 必须带相等守卫、失效通知与缓存清理。`render` / `layout` 只读 `effective_xxx`，类型注解保持 mypy 0。细则见 [ui/AGENTS.md](src/tiny_gui/ui/AGENTS.md) §4。

### 13. 浮层宿主（OverlayHost）与浮层组件

浮层是**组件树里的真实节点**：`Window` 唯一直接子组件是 `OverlayHost`，下有 `BaseLayer` 与有序命名层。**z 序只由条目插入序决定**，调整只用 `to_front` / `to_back`；层名只是 barrier / focus_trap 的语义预设。`hide()` 只切可见性，`close()` / `release()` 出层但保留实例，`dispose()` 是终态；`show()` / 重复 adopt 置顶。旧栈 / 管理器 API 已删除，禁止依赖层名推导 z 序、手工读 `get_root_window()` 定位或把窗口服务当全局单例。

> 生命周期、命中三态、外点关闭、焦点与服务：[overlay/AGENTS.md](src/tiny_gui/ui/overlay/AGENTS.md) · [GUIDE_overlay](docs/GUIDE_overlay.md)。

### 14. 数据节点类的 children 默认值规范

`MenuItem`、`TreeNode` 等数据节点类的 `children` 默认值应为 `None` 而非 `[]`（`None` = 未传入，避免可变默认参数陷阱）；`if item.children:` 对两者都是 falsy。

### 15. `convert_enum` 字符串转换规则

`convert_enum` 匹配前统一规范化（小写、去 `_` / `-`），组件内不各写一套转换；参数签名、枚举定义源与扩展流程见 [ui/AGENTS.md](src/tiny_gui/ui/AGENTS.md) §6。

### 16. 颜色转换工具方法

统一 `Color.from_hex()` / `Color.to_rgb()`；**禁止**重复定义 `_hex_to_rgb`，主题 token 已是 `Color`，禁止 `from_hex` / `to_rgb` 往返。见 [ui/AGENTS.md](src/tiny_gui/ui/AGENTS.md) §6。

### 17. effective_xxx 属性优先级规范

同时支持枚举档位与具体值时，必须**具体值优先**：具体值 → 组件覆盖 → `type` / `size` 档位 / schema 默认 → 主题 Alias 默认，并由只读 `effective_xxx` 统一出口；`render` / `layout` 只读它。`None` 默认、尺寸三档、构造器存值与颜色返回类型见 [ui/AGENTS.md](src/tiny_gui/ui/AGENTS.md) §4/§7、[theme/AGENTS.md](src/tiny_gui/theme/AGENTS.md) §4–6。

### 18. 坐标计算与渲染分离原则

**坐标在 layout 阶段算完，组件在局部 (0,0) 渲染，平移与裁剪由框架 `paint()` 统一处理。** 只覆写 `render()` 不覆写 `paint()`，容器用 `child.paint(context)`；超出布局矩形绘制必须重写 `paint_bounds()`，对子树施加绘制期变换置 `_allows_subtree_culling = False`。滚动偏移烤进子组件 offset；视觉矩形与命中矩形分离，命中前先做区域守卫，负局部坐标不得被 `int()` 截断。完整规则（含 `x/y` 缓存、树外绘制对象）：[ui/AGENTS.md](src/tiny_gui/ui/AGENTS.md) §2–3、[layouts/AGENTS.md](src/tiny_gui/ui/layouts/AGENTS.md) §5–6、[effects/AGENTS.md](src/tiny_gui/ui/effects/AGENTS.md) §2–4。

### 19. 子组件布局完整性原则

`layout()` 中必须用 `child.set_bounds_internal(x, y, w, h)` 设置完整位置与尺寸；标准流程为建子约束 → `child.layout` → `set_bounds_internal` → 更新自身尺寸 → 返回。仅视口外虚拟条目可沿用旧尺寸只更主轴 offset；放不下可见文本的元素不绘制并计入 `+N`。见 [ui/AGENTS.md](src/tiny_gui/ui/AGENTS.md) §1、[layouts/AGENTS.md](src/tiny_gui/ui/layouts/AGENTS.md) §3–4。

### 20. 模块依赖与导入源原则

依赖方向 `core < theme < platform < ui`，**严禁反向依赖**。纯值类型（`Rect` / `Color` / `Font`）从 `core` 导入；平台接口（`IGraphicsContext` / `IRenderer` / `Path`）从 `platform.rendering` 导入；禁止引用已删除的 `ContentStack` / `OverlayManager` 或从 `platform.rendering` 导入 `Rect`。导入细节与新增图形值类型流程见 [core/AGENTS.md](src/tiny_gui/core/AGENTS.md) §1、[platform/AGENTS.md](src/tiny_gui/platform/AGENTS.md) §4。

### 21. store 使用规范

store 不是 getter：响应式展示用 `create_memo`，不能把构造时快照当绑定；除 reconcile 外优先就地更新（路径级通知）；整体替换产生新代理身份，字段突变保持身份；`unwrap` 不订阅不通知，禁止传回属性；store 读写**主线程独占**。**ErrorBoundary** 只捕获子树 effect 与 builder 构造异常，不捕获用户事件回调异常。完整规则见 [core/AGENTS.md](src/tiny_gui/core/AGENTS.md) §8。

### 22. `on` 双语义与事件注册

模块函数 `on(deps, fn, *, defer=False)`（`core/reactive.py`）包装响应式依赖；`Component.on(event_type, callback, *, capture=False)`（`ui/core.py`）注册 DOM 事件，二者互不影响、注释须写清。事件注册优先构造参数（`on_click=` / `on_change=`）或 `Component.on`；便捷回调收原生 `Event`，业务回调载荷是**值**；回调运行期可更新，未识别的 `on_*` 参数必须报错；响应式监听写成 `self.create_effect(on(count, fn, defer=True))`。细则见 [core/AGENTS.md](src/tiny_gui/core/AGENTS.md) §2、[ui/AGENTS.md](src/tiny_gui/ui/AGENTS.md) §5。

### 23. Context 注入与 create_selector 规范

`use_context` 只在 setup 阶段调用并一次性捕获，作用域外返回 `default`；作用域基于挂载遍历与 builder 执行链，新增控制流 / 动态挂载必须走 `_run_builder` / `_mount_child`。列表选中态用 `create_selector`，禁止全表 memo / 重跑；`key_of` 是 key 提取器（可哈希）不是比较器，`None` 未选中，无 owner 要 `dispose()`。详见 [core/AGENTS.md](src/tiny_gui/core/AGENTS.md) §8。

### 24. 多窗口与 App 运行时

`App` 独占唯一 `EventLoop` 与线程级 `IMessageLoop`，`Window` 不得创建 / 启停进程循环；所有窗口同线程运行，跨线程统一 `event_loop.post_event`；一个进程 / 线程只允许一个未 shutdown 的 `App`。`App.create_window()` 默认 `open()`；默认最后窗口关闭退出，托盘 / 后台用 `App(quit_on_last_window_closed=False)` + `app.quit()`。归属只走 mount 缓存 + 父链，旧 current-window API 已删除；跨窗口挂载 / 重挂细则见 [window/AGENTS.md](src/tiny_gui/ui/window/AGENTS.md) §7–9。

## 附录

### 日志使用规范

所有日志通过 `tiny_gui.core.logger` 的统一 `logger` 实例；禁止 `print`、`logging.getLogger(__name__)`、`basicConfig` 或模块级 `logging.*`。级别与异常记录约定见 [core/AGENTS.md](src/tiny_gui/core/AGENTS.md) §10。

### 文档索引

- 入口与使用：[README.md](README.md)；组件检查 / 交付 / 事故：[CHECKLIST_component.md](docs/CHECKLIST_component.md)。
- 视觉与实现：[GUIDE_design.md](docs/GUIDE_design.md)、[GUIDE_implementation_patterns.md](docs/GUIDE_implementation_patterns.md)；主题、布局、渲染、动画、事件、浮层、生命周期等专题教程在 [docs/](docs/)。
- 决策与迁移：[adr/](docs/adr/)、`docs/MIGRATION_*.md`、`docs/CHEATSHEET_*.md`。

### 目录级契约（按路径自动注入）

`src/` 下的 AGENTS.md 在工具触达该目录后的下一个请求自动注入，只对**该目录及其子目录**生效；各目录入口见上方「任务路由」。规则冲突时该目录适用的更具体契约优先；它未覆盖的通用底线回退到本文，与代码不一致仍以代码为准并记录差异。

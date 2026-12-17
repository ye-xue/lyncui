# 核心层契约（src/tiny_gui/core）

> 上级契约：[根 AGENTS.md](../../../AGENTS.md) §4 §8 §21 §23（通用底线与路由）。本文件承接核心层细则；本目录内以本文为准，与代码不一致时以代码为准并记录差异。
> 适用：`core/`（`reactive` / `animation` / `timer_manager` / `event_loop` / `store` / `selector` / `context` / `focus_manager` / `frame_clock` / `router` / `scheduler` / `background`）。

## 1. 依赖方向（硬约束）

```
core  <  theme  <  platform  <  ui
```

- 反向依赖禁区：`core/` **禁止** `from ..platform.rendering`；`core/graphics.py` **禁止** `from ..platform`；`theme/` 不得从 `platform.rendering` 导入值类型。
- 纯值类型（`Rect` / `Color` / `Font`）定义在 `core/graphics.py`，其它层必须 `from ..core import ...`。
- 新增图形值类型：`core/graphics.py` 定义 → `core/__init__.py` 的 `__all__` 导出 → `platform/rendering.py` 的 `TYPE_CHECKING` 补导入 → 更新文档。

## 2. 响应式（core/reactive.py）

- **组件不解析 callable**：属性只接受**静态值**或**响应式对象**（Signal / Memo getter），不接受普通 `lambda`，组件内**不得**用 `callable()` 探测或解析属性。
- 绑定判断**只**由 `_wrap_property_setter` → `bind()` 完成；组件**不得**导入 `is_reactive`、**不得**用 `create_effect` 处理属性绑定、**不得**自行创建订阅。
- `create_effect()` 只用于**生命周期副作用**（`on_mount` 监听外部数据 / 日志，卸载自动清理）。
- **例外**：控制流组件（Switch / Match / Show / For / Index / ErrorBoundary）的 `create_effect` / `_is_reactive` 不受此限。
- **`on()` 双语义**：模块函数 `core.reactive.on(deps, fn, *, defer=False)` 是响应式依赖包装；`Component.on(event_type, cb, *, capture=False)` 是 DOM 事件注册。二者互不影响，注释里必须写清指代哪个；响应式监听写作 `self.create_effect(on(count, fn, defer=True))`。

## 3. 脏标记与布局归因

- `request_layout()` 归因到**布局脏组**（分层渲染下是 `BASE_LAYER` 或条目根），下一帧只重排该组。
- 结构性变化（resize / 主题切换 / 建层 / 归因不可靠）回退**整窗布局**。
- `request_repaint()` 只标重绘，**不得**顺带触发重排。
- 只改内部状态而不调这两个方法 = 永远不刷新。

## 4. 动画（core/animation.py）

- 逐帧连续变化 → `AnimationController` + `Tween` / `CurvedAnimation`；**禁止** `time.time()` / `time.monotonic()` 手工插值、自建 easing / lerp。
- **直接实现 `Animatable`（注册到 `AnimationManager`）的组件，必须在 `on_animation_frame`（或 controller listener）中对本帧变化区域 `request_repaint()`**。理由：分层渲染下 `paint_layers` 经 `should_paint_layer` 跳过干净视觉组，脏标记只能由 `request_repaint()` / `request_layout()` 上报；不逐帧失效 → 帧循环空转 + 该层永不重绘。
- **失效豁免与收尾帧**：单层 / headless 整窗重绘；setter 驱动的动画（`AnimatedProps` / `Collapse`）由子组件失效。淡出最后一帧虽已 `visible=False`，仍须对「隐藏但 `should_paint_layer` 为真」的浮层组绘制一次。
- **`dispose()` / `revive()` 必须成对**；主题重建后需可恢复。
- **暂停协议白名单**：只有"恢复可见后可续播"的循环动画（`_LoadingBase`）实现 `Animatable.is_animation_paused()`；依赖 `on_end` 清理的退场动画**不得**实现。
- **Delta 钳制**：`AnimationManager._MAX_DELTA = 1/15`（~67ms），防止长卡顿后跳帧。

## 5. 帧时钟（core/frame_clock.py）

- **Flutter VSync 驱动模型**：动画不阻塞交互、空闲自动停帧；帧节拍**单通道**驱动。
- 首选 `FrameClock`（`DwmFlush` 对齐垂直同步）；不可用时退 `SetTimer` + `WM_TIMER`（受 15.6ms 量化，**只作兜底**，不得作为新平台默认帧时钟）。
- **禁止** `set_interval(cb, 16)` 冒充帧循环；**禁止**让 `is_animation_active()` 恒 `True`。

## 6. 定时（core/timer_manager.py）

| 场景 | 机制 | 单位 |
|:---|:---|:---|
| 每帧连续变化 | 动画系统 | 秒（`float`） |
| 定时点触发 | `timer_manager.set_timer` / `set_interval` | 毫秒（`int`，`_ms` 后缀） |
| 事件驱动瞬时 | 单次 `request_repaint()` | — |

- **UI 公开参数用秒**（无后缀，docstring 标注「秒」）；`TimerManager` / 平台接口用毫秒（`_ms` 后缀）；内部常量用大写 `_MS` 后缀。
- **边界转换**：UI 层调度时显式 `int(seconds * 1000)`；**不得**把毫秒值直接当组件参数。
- `duration=0` 表示**不自动关闭**；新增时间参数必须显式定义零值行为。
- **禁止** `threading.Timer` 或自建线程做 UI 定时。

## 7. 主线程与后台（core/event_loop.py · scheduler · background）

- **单 UI 线程**：组件创建 / 布局 / 绘制 / 状态变更都在主线程（`set_scheduler()`）；跨线程统一 `event_loop.post_event`。
- 需要回主线程用 `run_in_background` 的回调通道，**禁止**在工作线程直接改组件属性。
- time.* 仅允许用于性能统计与平台输入时序守卫（如 IME）。

## 8. store / selector / context

- **store 不是 getter**：`Text(text=store.x)` 是构造时快照；响应式展示用 `create_memo(lambda: store.x.y)`。
- **禁止**不可变更新 + `set_store` 混写；除 reconcile 外优先就地更新（路径级通知）。
- **`For(each=store_list, key=..., builder=...)`** 支持 store 列表；行内字段突变不重建行，细粒度更新交给 builder 内 memo。
- **整体替换产生新代理身份**；字段突变保持身份；`unwrap` **不产生订阅 / 通知**，禁止把结果传回组件属性。
- **主线程独占**：store 读写含主线程断言。
- **`create_selector`** 优先用于列表选中态，**禁止**全表 memo / 全表重跑；`key_of(item)` 是 key 提取器（可哈希），不是比较器，不可哈希抛 `TypeError`；`None` = 未选中；无 owner 场景记得 `dispose()`。
- **`use_context` 只在 setup 阶段调用**（`on_mount` 内 / 控制流 builder 内），返回值一次性捕获；作用域外调用返回 `default`。
- **Context 的 `value`**：传 getter 会被解析为当时纯值；要细粒度响应就把 store 代理 / 含 getter 的容器放进值里，消费侧在 memo 中读。
- 作用域链基于「挂载遍历 + builder 执行期作用域链」；新增控制流 / 动态挂载组件**必须**走 `_run_builder` / `_mount_child`。
- **ErrorBoundary**：捕获子树 effect 异常与 builder 构造异常，`reset()` 恢复；**不捕获**用户事件回调异常。

## 9. 焦点（core/focus_manager.py）

- 焦点归属只由 `FocusManager` 决定；**组件不得缓存"当前焦点"全局**。
- 平台层**不感知焦点**：键盘事件交给 `Window`，由 `FocusManager` 派发。
- 浮层焦点走 `OverlayHost.sync_focus_trap()` / `set_focus_scope()`，不在 core 里另造机制。

## 10. 日志

- 统一 `tiny_gui.core.logger` 的 `logger` 实例；**禁止** `print`、`logging.getLogger(__name__)`、`basicConfig`、模块级 `logging.*`。
- 级别：`debug` < `info` < `warning` < `error` < `exception`（`except` 中记录，自动附堆栈）。

> 响应式教程见 [docs/GUIDE_reactive.md](../../../docs/GUIDE_reactive.md) · 动画见 [docs/GUIDE_animation.md](../../../docs/GUIDE_animation.md)。

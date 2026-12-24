# 浮层契约（src/tiny_gui/ui/overlay）

> 上级契约：[根 AGENTS.md](../../../../AGENTS.md) §13（通用底线与路由）· [ui/AGENTS.md](../AGENTS.md)。本文件承接浮层细则；本目录内以本文为准，与代码不一致时以代码为准并记录差异。
> 适用：`overlay/`、`services/`，以及任何 `adopt` 到宿主或调用 `show_overlay()` 的组件。

## 1. 层模型（ADR 0004）

```
Window
└── OverlayHost                      # 唯一直接子组件（tight 窗口）
    ├── BaseLayer                    # 内容区（多子组件）
    ├── OverlayLayer "loading" / "modal" / "message" / "notification"
    └── OverlayLayer "popover" / "tooltip" / "fullscreen"
```

- **z 序唯一来源是条目插入序**（底 → 顶）。层名、层的声明顺序**都不参与** z 序。
- 调整顺序只用 `to_front()` / `to_back()`；**禁止**通过重排层或改层名间接调整。
- **层是语义预设**：`layers=` 只决定默认 `barrier` / `focus_trap` 与容器归属；`LAYER_ALIASES` 把 `dropdown` / `fixed` / `sticky` 归一为 `popover`。
- **视觉组**：内容区 → `BASE_LAYER`；每个可见条目一个 token（条目根自身）；嵌套宿主**不是**独立视觉组。
- `OverlayHost.of(component)` 沿 `logical_parent` 找最近宿主。

## 2. 公开 API

| API | 说明 |
|:---|:---|
| `window.overlay_host` · `window.overlays` | 宿主组件 / 活动浮层（插入序元组，底 → 顶） |
| `window.show_overlay(component, layer=, placement=, barrier=, owner=, dismiss_on_outside_click=, consume_outside_press=)` | 命令式采用，返回 `OverlayHandle` |
| `OverlayHost.adopt / release / dispose` | 采用 / 出层保留 / 摘层销毁（幂等） |
| `OverlayHost.sync_focus_trap()` | 焦点陷阱协议（进入 / 延迟进入 / 归还 / 嵌套） |
| `OverlayHost.set_focus_scope / clear_focus_scope / focus_scope_root` | 非 barrier 焦点作用域（Tab 限制在条目子树） |
| `OverlayPlacement(fixed=True)` | 自由定位条目（FloatingWindow）：组件提交位置，宿主只提交几何；不参与锚点解析 |
| `OverlayHandle` | `component` / `is_open` / `is_adopted` / `close` / `dispose` / `to_front` / `to_back` |
| `Overlay` · `OverlayComponent` | 声明式包装器 / 浮层组件基类（显隐语义 + `default_layer`） |

## 3. 生命周期（三态语义，最易混淆）

| 动词 | 语义 | 实例 | 层条目 |
|:---|:---|:---|:---|
| `show()` / `hide()` / `open=` | 只切可见性 | 保留 | **仍在层内** |
| `release()`（= `close()`） | 出层并隐藏 | 保留 | 移除 |
| `dispose()` | 摘层 + 卸载（**终态**） | 销毁 | 移除 |

- **`hide()` ≠ `close()`**：`hide()` 不改变 z 序，条目仍参与命中三态。
- **release ≠ 销毁**：可再次 `adopt()` 复用。
- **dispose 是终态**：再次 `adopt()` 抛 `RuntimeError`；不得用异常处理"复活"。
- **惰性采用**：挂载不建层，首次 `show()` 才 adopt。
- **显示即置顶**：`show()` / 重复 adopt / 服务新增条目都移到全局栈顶。

## 4. 焦点契约

- `barrier=True` + `focus_trap` 的条目打开时移入焦点（无焦点件则延迟），关闭 / release / dispose 时归还。
- Modal / Drawer / Fullscreen 走 `sync_focus_trap()`；Drawer `keyboard=True` 时处理 ESC。
- Picker 等非 barrier 浮层用 `set_focus_scope()` 限制 Tab，**不得**自己接管 `FocusManager`。
- 条目 `show` / 退场收尾 / `on_mount` 之后都要调用 `sync_focus_trap()`，否则焦点会漏到下层。

## 5. 命中三态与外点关闭

按插入序**反向**遍历：

1. 命中浮层组件 → 返回该组件；
2. `barrier` 条目存在但未命中 → 返回 `None`（**不穿透**）；
3. 其余 → `BaseLayer` → fallback。

- 外点关闭由宿主统一处理（`dismiss_on_outside_click`）；**锚点触发器矩形内不算外部**。
- 是否消费该次点击由 `consume_outside_press` 决定（默认 `False`，放行）。

## 6. 双父链（对应根 §9.4）

浮层被 `adopt` 后，`parent`（宿主层）与 `logical_parent`（声明处）分离：

| 关注点 | 跟随 |
|:---|:---|
| 布局 / 绘制 / 命中 / 绝对坐标 / ENTER-LEAVE | `parent` |
| 事件捕获冒泡 / `use_context` / owner 级联 / 生命周期归属 | `logical_parent` |

- `logical_children` 是**只读投影**，**绝不**驱动 layout / mount / unmount。
- **面板 / 级联菜单事件必须先判 `event.target is not self`**：否则父面板会按自身局部坐标判 hover 为空，把刚展开的子面板裁掉。
- **触发器守卫**：面板开关判定要检查点击是否落在触发器矩形内，否则首击关闭或选完重开。

## 7. 动画（对应根 §8.7）

- 显隐 / 堆叠让位 / 淡入淡出**只用绘制期属性**（opacity / transform / scale / clip / 内部几何）；**动画帧禁止 `request_layout()`**。
- 布局动画（滚动吸附、Collapse、AnimatedProps 改布局属性）允许 `request_layout()`，但必须落在**条目级布局根**内（ADR 0008）：只重排该条目、只标脏该条目视觉组，**不得**触发整窗布局或 `mark_all_layers_dirty`。
- 浮层显隐动效统一走 `overlay/_motion.py`，不自行快照时长。

## 8. 服务（window 级）

- 服务：`window.message` / `notification` / `loading` / `modal` / `modal_mask` / `drawer` / `fullscreen`。**per-window，不是全局单例**。
- **可复用组件内禁止取 `window.<service>`**——服务归属窗口，页面级浮层用 `owner=page`。
- **三族关闭方式不同**：条目族 `destroy(...)`；单例族 `hide()` / `exit()`；一次性浮层族拿 `OverlayHandle` 后关闭，延迟自动销毁。
- `duration` 单位是**秒**，`0` 表示不自动关闭；`on_close` 在条目移除后回调**一次**。
- Message / Notification 分工：service 管队列 / 上限 / 定时器，view 只做低层增删。

## 9. 禁止项

- **禁止**调用已删除的旧栈 / 管理器 API：`content_stack` / `overlay_manager` / `push` / `pop` / `_overlay_layer_name`（0.8 已删）。
- **禁止**依赖层名或层顺序推导 z 序。
- **禁止**在浮层内读 `get_root_window()` 手工定位——用 `placement=`。
- **禁止**把服务当全局单例，或在可复用组件内取 `window.<service>`。

> 完整教程见 [docs/GUIDE_overlay.md](../../../../docs/GUIDE_overlay.md) · 决策依据 [ADR 0004](../../../../docs/adr/0004-overlay-order-authority.md) / [ADR 0008](../../../../docs/adr/0008-overlay-entry-layout-root.md)。

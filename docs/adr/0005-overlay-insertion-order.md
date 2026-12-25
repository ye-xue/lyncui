# ADR 0005：浮层 z 序 = 条目插入序 + 每条目视觉组

- 状态：**已采纳**（2026-10-31）；0.8.0 已实施
- 日期：2026-10-31
- 关系：取代 [ADR 0004](0004-overlay-order-authority.md) 中「z 序权威 = 层顺序 +
  层内子序」与「一个命名层一个视觉组」两部分；宿主 / 声明关系 / 两个父 /
  服务 facade 等其余结论继续有效。
- 影响面：`ui/overlay/_records.py`、`ui/overlay/host.py`、`ui/overlay/component.py`、
  `ui/overlay/handle.py`、`ui/window_pipeline.py`、`ui/window.py`、
  `ui/feedback/message.py`、`ui/feedback/notification.py`、`ui/services/loading.py`，
  以及 `tests/ui/overlay/*`、`tests/ui/test_window_layers.py`、GUIDE / CHANGELOG / demo。

## 背景

ADR 0004 的模型是「宿主层顺序 = z 序 band，层内子节点顺序 = 层内 z 序」。
它把浮层按语义分层，z 序由层名决定，与浮层的显示时间无关。

实际使用中出现了直接冲突：notification 先显示、message 后显示时，message
（`message` 层）固定在 notification（`notification` 层）之下，后出现的反馈被先出现
的反馈盖住。层顺序源自 0.8 的语义分组，无法表达「后触发者在上」这一用户直觉；
`loading.show()` 盖过已打开的 modal、tooltip 被新 dialog 覆盖等场景同样需要显式
调整层顺序（`set_layer_order`），把运行时状态写进全局配置。

同时，以命名层为视觉组使脏区粒度绑定在层上：同层多个条目共享一个 DComp 表面，
任一条目动画都会重绘整层；层内条目的增删/重排也无法表达为视觉组顺序变化。

## 决策

1. **z 序 = 条目插入序**。`_OverlayRecords._entries`（底 → 顶）是绘制、命中、
   焦点顺序与视觉组顺序的唯一权威。新 `adopt` / `show` / 服务新增条目追加到栈顶；
   同一时刻后触发的在上。
2. **层降级为语义预设**。`OverlayLayer` 只提供默认 `barrier` / `focus_trap` 与
   布局容器（锚定 `placement`、loose + `(0,0)`），不参与 z 序；换层不改变 z 序。
   `DEFAULT_LAYERS` 保留为预设名单，顺序不再有语义；`LAYER_ALIASES` 保留。
3. **每条目一个视觉组**。活动条目根组件自身即 visual token；`BASE_LAYER` 承载内容区。
   隐藏条目（组件级 `hide` / release 保留实例）不声明 token，表面由渲染器回收。
   嵌套宿主的条目随外层内容绘制，视觉效果归 `BASE_LAYER`。
4. **barrier / focus_trap 条目化**。记录创建时按层预设解析，显式 `barrier=` 覆盖；
   同层多个条目从「层整体拦截」变为「逐条拦截」：barrier 条目只拦截其下方
   （插入序更早）的条目与内容。
5. **显示即置顶**。`OverlayComponent.show()` / `_AnimatedOverlayBase.show()` /
   已采用条目重复 adopt / `Message.append_item` / `Notification.add_item` /
   `LoadingService.show` 把条目移到栈顶（已在栈顶时零开销早退）。
6. **无 pin / 锁定层特例**。`to_front` / `to_back` 全局生效（跨层）；
   fullscreen 由服务自行处理退出，不引入锁定层。
7. **删除 `OverlayHost.set_layer_order`**，不保留兼容 shim。

## 被拒方案

| 方案 | 原因 |
|:---|:---|
| 单浮层 token（所有条目一个视觉组） | 脏区粒度粗；任一浮层动画重绘全部条目；条目结构变更需手工失效整组 |
| 层序 MRU（最近使用的层提到最上） | 隐式运行时状态 + 需要 pin / 特例；同层多条目仍需二次排序；API 无法预测结果 |
| 保留层序为 z 序，仅给 message/notification 换层 | 只修复单场景；tooltip/popover/loading 与后续新增服务仍会重复冲突 |
| 每个 MessageItem 一个条目 | 条目是视图不是数据项；会让队列/动画/布局语义与条目生命周期耦合 |

## 风险与缓解

| 风险 | 缓解 |
|:---|:---|
| 视觉组与绘制路径不同步（错序 / 残影） | token 顺序与绘制顺序同源（`_visual_layers`）；新增 token 顺序 + 脏区单测 |
| DComp 视觉树在 show/hide 时重建 | 只在用户操作帧发生；行为与旧层机制同量级；手测 + `perf_stats` |
| 表面数量随活动条目增长 | 隐藏条目立即回收；典型 2–5 块与旧模型同量级；全屏视频等场景后续评估合组 |
| tooltip / popover 失去"永远最上" | 接受；统一「后触发在上」，需要时显式 `to_front()` |
| 同层多条目 barrier 语义变化 | CHANGELOG 明示；新增逐条拦截测试 |
| 焦点陷阱范围计算错误 | 复用现有 focus trap 测试 + 新增「trap 上方条目可聚焦」用例 |

## 验收

- 场景：notification → message / message → notification / modal → loading /
  tooltip → dialog / release 再 show / to_back / message 动画仅标脏自身 token /
  嵌套宿主作用域 / D2D 与 headless 行为不变。
- 测试：`tests/ui/overlay/test_z_order_insertion.py`、
  `tests/ui/overlay/test_entry_visual_tokens.py`、`tests/ui/test_window_layers.py`。
- 门禁：`uv run ruff check src tests examples` / `uv run mypy src` / `uv run pytest` 全绿；
  Windows 手测 DComp 与 `LYNCUI_RENDERER=d2d` 回退路径。

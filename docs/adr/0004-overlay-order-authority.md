# ADR 0004：浮层顺序权威、宿主与声明关系（最终决策）

> **部分被 [ADR 0005](0005-overlay-insertion-order.md) 取代（2026-10-31）**：
> 「z 序 = 层顺序 + 层内子序」与「一个命名层一个视觉组」已改为「z 序 = 条目插入序」
> 与「每条目一个视觉组」。宿主 / 声明关系 / 两个父 / 服务 facade 等结论继续有效。

- 状态：**已采纳**（2026-10-25）；**0.8.0 已实施完成**（2026-10-25，O0–O7）
- 日期：2026-10-25（提案）、2026-10-25（采纳并定稿最终模型）、2026-10-25（0.8.0 发布）
- 实施/验证：模型与公开 API 见 [GUIDE_overlay.md](../GUIDE_overlay.md)；旧→新迁移见
  [MIGRATION_0.8.md](../MIGRATION_0.8.md)；行为基线 `tests/ui/overlay/*`、
  `tests/ui/services/*`、`tests/example_smoke/*`；门禁 ruff / mypy / pytest 全绿，
  浮层专项基准 52 指标 0 回归。
- 关系：取代 [ADR 0002](0002-overlay-consolidation.md) 的「决策二 / 决策三 / 决策四」落点，
  以及 v0.7.0 C 方案（`ContentStack` 为顺序权威）的实现形态；保留其「职责分离、入口收敛」
  的论证方向。破坏性实施拆解见 `TODO.md` 的 O0–O7（该文件随 0.8 完成移除，内容见 git 历史）。
- 影响面：`core/content_stack.py`（删除）、`ui/overlay/overlay_manager.py`（内部化）、
  `ui/overlay_host.py`（删除旧协议）、`ui/window.py`、`ui/window_pipeline.py`、
  `ui/window_events.py`、`ui/core.py`、`core/focus_manager.py`、`core/context.py`、
  `ui/feedback/*`、`ui/form/*`、`ui/navigation/menu.py`、`ui/control_flow/portal.py`，
  以及 `tests/ui/overlay/*`、`tests/ui/services/*`、`tests/ui/test_window_layers.py`。

## 结论（TL;DR）

1. **一棵声明树 + 一个可配置的 `OverlayHost` + `layer=` 放置 + 逻辑父/宿主父分离 +
   窗口级服务。** 浮层管理器（`OverlayManager`）降为 host 的内部实现，不出现于公开 API。
2. **z 序只有一个来源**：宿主里层的子节点顺序。不存在与它并行的 `entries` 列表。
3. **两个父关系显式化**：`logical_parent`（声明关系：context / 事件冒泡 / 生命周期 /
   所有权）与 `parent`（宿主父：layout / paint / hit-test / 宿主内焦点顺序）。
4. **barrier 是层的属性，不是遮罩组件、也不是全屏 `hit_test`**：命中在层边界停止，
   与「画在最后」是两件事。
5. **服务是 facade**：`window.message / notification / loading / dialog` 创建的条目
   仍然是宿主层里的普通组件，服务不引入第二棵树、不引入全局单例。
6. **不采用**「浮层保留在声明父下、仅在 paint 时提升到窗口坐标」的方案（R 方案，
   Render-only）：它要求把 `parent` 的布局/绘制/命中/生命周期四重语义拆进 core，
   是比本 ADR 更大的重构，且无法消除「top layer 有序集合」这份状态。
7. **破坏性**：不保留 `ContentStack` / `ContentEntry` / `OverlayManager` /
   `_OverlayComponentBase._overlay_layer_name` 的公开面；迁移见 `docs/MIGRATION_0.8.md`。

## 1. 问题：v0.7.0 并不是「树唯一」

v0.7.0 的 C 方案（OverlayHost）已经把浮层从「栈外组件」变成窗口树中的真实组件：

```text
Window
└── OverlayManager                 tight = 窗口；_children = [BaseLayer] + 全部层
    ├── BaseLayer                  内容区（树序）
    ├── OverlayLayer(entry#1)      单个条目；child = 浮层组件
    └── OverlayLayer(entry#2)
```

挂载/卸载、定时器、焦点、视觉组归因、owner 级联都沿树工作，这部分已经是「树唯一」。
真正的双权威在**顺序与条目元数据**：

| 状态 | 位置 | ADR 0002 的定位 | 实际后果 |
|:---|:---|:---|:---|
| `ContentStack._entries` | `core/content_stack.py` | 唯一权威（顺序/barrier/owner/placement） | 绘制/命中/焦点都读它，不读树 |
| `OverlayManager._layers` | `ui/overlay/overlay_manager.py` | 派生索引 | 需要与 `_entries` 手工保持一致 |
| `OverlayManager._children` | 组件树 | **明确无业务含义**（ADR 0002 不变量 4） | 树序不能表达 z 序 |
| `ContentStack._owners` | `core/content_stack.py` | owner 元数据的保留视图 | 与 `parent` 形成两套所有权 |
| `ContentStack._host_added` | `core/content_stack.py` | 「层子树由宿主拥有」集合 | 可由层是否在树中派生 |
| `ContentStack._attaching` | `core/content_stack.py` | mount 期重入保护 | 来自「先 mount 后建层」的顺序 |

代码中的直接证据：

- `OverlayManager` 的注释写着「绘制/命中按 `stack.entries` 顺序，与 `_children` 顺序解耦」。
- `_attach_overlay_entry` 把 `entry.placement` 同步到 `layer.placement`，
  注释明确「条目为权威，层只是派生引用」。
- `_OverlayComponentBase._register_overlay` 在 mount 期用 `self.parent` 捕获 owner，
  随后宿主把组件移入 `OverlayLayer`——这是「逻辑父在提升前抓取」的隐式协议。
- ADR 0002 自己列出 5 份状态（另有 `_attaching` 重入集合），并承认只有 `_entries` 权威；
  其余靠不变量和测试兜底。

所以问题不是「浮层不在树里」，而是**树只承载结构，不承载顺序与条目语义**。

## 2. 两个命题要分开

| 命题 | 判断 | 理由 |
|:---|:---|:---|
| **P1：组件树是浮层结构与顺序的唯一权威** | **应该** | 顺序/barrier/owner/placement 都是树节点的属性；树序天然表达 z 序；可删掉 4 份派生状态 |
| **P2：浮层是纯渲染功能（不进布局/命中/生命周期）** | **不应该**（对 retained 树框架） | 浮层改变约束（窗口级 loose、锚定落位）、命中顺序（top-most first、barrier）、焦点遮挡、生命周期（声明者卸载即销毁）。绘制只是第五件事 |

把 P1 做成 P2，等于要求「浮层在树里、但布局/命中/焦点按另一套规则」。
这正是 CSS `position: fixed` + top layer 的模型，而浏览器为此维护了独立的 render tree
与 top layer 集合；lyncui 没有这层基础设施。

### 2.1 声明父 vs 宿主父

用户场景：Message / Dialog 这类组件平时作为子组件写在页面里，显示时必须浮在窗口上。
仓库里已经是这样用的：

- `examples/feedback/demo_message.py`：`window.add_child(msg)`；
- `examples/core/demo_router_overlay_owner.py`：`Notification` 作为 `Shell` 的子组件，
  靠 owner 跨路由存活；
- `examples/feedback/demo_dialog.py`：`window.add_child(dialog)` 之后 `dialog.show()`。

「浮层组件是树子节点」和「浮层显示在窗口层」并不矛盾，前提是区分两个关系：

| 关系 | v0.7.0 字段 | 目标态字段 | 谁用 | 含义 |
|:---|:---|:---|:---|:---|
| **声明/所有权** | `ContentEntry.owner` | `logical_parent` | context、事件冒泡、生命周期、owner 级联 | 谁声明了它；页面卸载时销毁谁 |
| **宿主/渲染** | `parent` | `parent` | layout、paint、hit-test、宿主内焦点顺序 | 它被谁布局/绘制/命中 |

v0.7.0 把声明关系放在 `ContentEntry.owner` / `ContentStack._owners`，只在销毁时使用；
`parent` 在提升后指向 `OverlayLayer`。因此「树」实际上只剩宿主关系，声明关系是隐式的
且只覆盖「销毁」一件事（context 与事件冒泡在提升后都已经断裂）。

现有四种机制并存，是「组件树不像唯一结构」的直接来源：

| 机制 | 例子 | 声明节点 | 视觉节点 | 问题 |
|:---|:---|:---|:---|:---|
| 自注册 | Modal / Fullscreen / Message / Notification | 组件自身 | 组件自身（被提升） | 类属性决定身份；mount 即建层（即使从不显示） |
| 控制器 + 视图 | Dialog → Modal | Dialog（0×0） | Modal（被 push） | 两个组件；owner 手工传递 |
| 显式 push | Select / Menu / Picker / Tooltip / Popover | 触发器（不声明浮层） | 打开时 push | 生命周期/关闭逻辑分散在各组件 |
| Portal | `Portal(child=...)` | Portal（0×0） | child（被提升） | 与自注册重复；context 需 `_run_builder` |

结论：**树必须同时表达声明关系和宿主关系，并且只有一套所有权。**

## 3. 最终模型

### 3.1 结构

```text
Window
├── OverlayHost（默认根宿主；公开组件，可配置、可嵌套）
│   ├── content / BaseLayer          普通内容
│   ├── layer "notification"         服务与组件共用
│   ├── layer "message"
│   ├── layer "modal"
│   ├── layer "popover"
│   └── layer "tooltip"
├── services: message / notification / loading / dialog
└── private: OverlayManager（host 内部账本，不公开）
```

用户只需要记一条规则：

> **组件在哪里声明，就属于哪里；`layer=` 只改变它画在哪、命中在哪，不改变它属于谁。**

- `OverlayHost` 是**组件**，不是管理器；它持有有序层，层的子节点顺序就是 z 序。
- `OverlayManager` 是 host 的内部实现（布局 / 命中 / 账本 / 生命周期），
  不出现在公开 API、不导出、不被业务代码引用。
- `Window` 只提供能力和动作：`show_overlay` / `overlays` / 服务属性。

### 3.2 术语

| 术语 | 定义 | 公开性 |
|:---|:---|:---|
| `OverlayHost` | 组件：持有 `content` 与有序层；可配置 `layers=`、可嵌套 | 公开 |
| `OverlayLayer` | 单个层/条目的视觉与命中单元；携带 `barrier` / `placement` / 组件 | 内部 |
| `OverlayManager` | host 内部账本与布局/命中算法 | 内部（私有） |
| `OverlayComponent` | 浮层组件基类：显隐语义（`open/close/is_open`）+ `default_layer` | 公开 |
| `Overlay` | 任意子树的声明式包装：mount 时 adopt、unmount 时 dispose | 公开 |
| `OverlayHandle` | 命令式操作单个浮层的唯一对象 | 公开 |
| `logical_parent` | 声明父：context / 事件冒泡 / 生命周期 / 所有权 | 公开只读 |
| `parent` | 宿主父：layout / paint / hit-test | 公开（既有语义） |
| `layer` | 放置策略：`None` = inline；字符串 = 宿主层名 | 公开属性 |
| `default_layer` | 组件的默认放置层（替代 `_overlay_layer_name`） | 公开类属性 |
| 服务 | per-window facade：`message` / `notification` / `loading` / `dialog` | 公开 |

## 4. 公开 API（唯一契约）

```python
# 1) 声明式：组件 + layer
Dialog(layer="modal", open=show_signal, title="确认", content="...")
Popover(layer="popover", anchor=button, placement=..., child=Panel())
Overlay(layer="tooltip", placement=..., child=CustomPanel())   # 任意子树

# 2) 宿主（可选；Window 默认创建一个根宿主）
host = OverlayHost(layers=["notification", "message", "modal", "tooltip"])
Overlay.of(component) -> OverlayHost          # 最近宿主

# 3) 命令式逃生口
handle = window.show_overlay(component, layer="modal", placement=..., owner=...)
handle.close()      # 隐藏，实例与层保留，可再次 open
handle.dispose()    # 销毁并移除层
handle.to_front()   # 层内置顶
handle.to_back()

window.overlays     # 只读 tuple，当前活动浮层组件

# 4) 服务（命令式、全局反馈）
window.message.success("保存成功")
window.notification.notify(title="构建完成", body="...")
window.loading.show(); window.loading.hide()
window.dialog.confirm("确认删除？", on_confirm=..., on_cancel=...)
```

**内部、不公开**：

- `OverlayManager`、`OverlayLayer`、`ContentStack`、`ContentEntry`、
  `OverlayManager._layers` / `_owners` / `_host_added` / `_attaching`；
- `window.content_stack`、`window.overlay_manager`、`ui/overlay_host.py` 旧协议；
- `_OverlayComponentBase._overlay_layer_name`（替换为 `OverlayComponent.default_layer`）。

### 4.1 服务 vs 组件（选型规则）

| 场景 | 选型 | 例子 |
|:---|:---|:---|
| 全局反馈、fire-and-forget | **Window 服务** | Message / Notification / Loading |
| 简单确认/提示，返回结果 | **Window 服务** | `window.dialog.confirm/info/alert` |
| 内容依赖局部 state/context | **组件 + layer** | 表单 Dialog、自定义 Modal、BottomSheet |
| 锚定到触发器 | **组件 + layer + placement** | Popover / Tooltip / Select / Menu / Picker |
| 内联展示 | **普通组件** | Alert / 内联 MessageList |

判断规则：**调用点只需要「触发」→ 服务；调用点需要「组合/绑定/锚定」→ 组件。**

## 5. 十条不变量

1. **声明关系唯一**：每个组件有 `logical_parent`；采用（adopt）只改宿主父，不改声明父。
2. **两套关系各走各的**：`logical_parent` 负责 context、事件冒泡、生命周期、所有权；
   `parent` 负责 layout、paint、hit-test 与宿主内焦点顺序；焦点归属/模态陷阱由 host
   层规则决定。任何代码不得混用两者。
3. **z 序唯一**：宿主层顺序 = 层子节点顺序；层内 = 子节点顺序；没有第二份 `entries`。
4. **barrier 是层的属性**：命中在层边界停止；不是全屏 `hit_test`，不是绘制遮罩。
5. **惰性采用**：首次 `show()` / `open=True` 才建层；声明但从未显示不占层。
6. **一个所有权**：逻辑父卸载 → `dispose_owned_by` 级联；不存在 `_owners` 并行表。
7. **服务是 facade**：服务创建的消息/对话框仍是宿主层里的组件；服务不引入第二棵树。
8. **管理器内部化**：公开的是 `OverlayHost` 组件与动词，不是 manager / stack / entry。
9. **渲染视觉组不变**：每个层一个 visual token；渲染器只消费 token，DComp 分层保留。
10. **事件路径与命中路径分离**：命中沿宿主树，捕获/冒泡沿逻辑树；
    `event.local_x/local_y` 相对 `current_target`。

## 6. 非目标（本决策不做）

- 多窗口 / 跨窗口浮层（单独 ADR）。
- 纯渲染 top layer（R 方案）：不把浮层保留在声明父下、只靠 paint 提升。
- 原生独立 popup 窗口 / 独立 HWND（当前只做同窗口层）。
- 把 Dialog / Popover / Tooltip 服务化。
- 新渲染器抽象 / 去 hwnd 化（沿用 ADR 0003 结论）。
- 改变布局引擎的约束驱动模型（只为 host/layer 增加必要路径）。

## 7. 与其他 GUI 库的对照（调研）

调研以官方文档为准；「结构」「z 序」「跨树保留」三列是判断的关键。

| 框架 | 声明/逻辑树 | 宿主/渲染树 | z 序权威 | 浮层节点在哪 | 跨树保留什么 |
|:---|:---|:---|:---|:---|:---|
| **React** `createPortal` | React 组件树 | DOM | DOM 位置 + CSS stacking | 目标 DOM 节点 | context、事件冒泡、错误边界（按 React 树） |
| **Vue 3** `<Teleport>` | 组件树（逻辑层级不变） | DOM | 目标容器中的 DOM 顺序 | 目标 DOM 节点 | provide/inject、props、emit |
| **Flutter** `Overlay` / `OverlayEntry` | Widget/Element 树 | `Overlay` 的 Stack render object | `OverlayState` 的 entry 列表 | entry 子树挂在 `Overlay` 下 | 默认不保留声明者 context；`showDialog` 手动 capture 主题；`OverlayPortal` 保留 InheritedWidget 与「不晚于声明者销毁」 |
| **Qt Quick** `Popup` | QML 对象树 | scene graph / overlay item | overlay 子序 + `z` | `contentItem` 在显示时被重挂到窗口 overlay | 属性继承走 **parent window** 而非 visual parent；`x/y` 相对声明父 |
| **Web top layer** (`dialog.showModal()` / `popover`) | DOM 树 | UA 管理的 top layer | top layer 插入顺序（最后在上） | **仍在 DOM 原位**，只提升盒子 | 事件路径、表单归属、ARIA 关系不变；附带 inert / focus / light dismiss |
| **egui** `Area` | 无 retained 树（每帧重建） | layer 栈 | `Order` / layer + 层内顺序 | Area 按 Id 存在 Memory，绘制在 layer | `accessibility_parent`：弹层在无障碍树上挂到打开它的控件下，而不是树的根 |
| **Dear ImGui** | 无 retained 树 | `g.Windows` 窗口列表 | 窗口列表序（back-to-front）+ focus 提升 | 每个 window/popup 都是顶层窗口 | 无父子树；popup 栈（`OpenPopupStack`）单独保留 |
| **Bevy UI** | ECS 层级（`Node` 实体） | `UiStack`（每帧重建） | `ZIndex`（同级）+ `GlobalZIndex`（提升为栈根） | 普通节点，常为无父根或 `GlobalZIndex` 节点 | 子树随提升保持连续（stacking context）；picking 用 `should_block_lower` |
| **Slint** | 编译后的组件树 | 后端决定：独立 OS 窗口或嵌入 child window | 后端 / 声明顺序 | `PopupWindow` 声明在组件内，但作用域独立 | 外部不可访问 popup 内容；非模态，close-policy 控制关闭 |
| **Kivy** | retained widget 树 | `Window` 的子节点 | **Window 子节点顺序** | `ModalView.open()` 把 view 加到 `Window`（不在调用者子树内） | 生命周期手动；遮罩靠覆盖 + 消费 touch，不是模态标志 |
| **LVGL** | retained object 树 | 屏幕的四个 layer 对象 | 固定层序（bottom < screen < top < sys）+ 层内子序 | `lv_obj_set_parent(obj, lv_layer_top())` **重挂到层对象** | 层本身在对象树里；top/system 默认可点击穿透，设为 clickable 即吸收点击 |
| **WPF** `Popup` | 逻辑树（Popup 留在 logical tree） | 独立 Win32 popup 窗口（`PopupRoot` / `HwndSource`） | OS 窗口 z 序 | `Popup.Child` 不在父窗口 visual tree | DataContext / 资源仍沿逻辑树；airspace 限制（不能与 WPF 视觉交错） |
| **WinUI 3** `Popup` / `Flyout` | XAML 逻辑树 | 独立 popup root；桌面端由 `ContentIsland` + `DesktopChildSiteBridge` 承载 | popup root 在 `XamlRoot` 内容之上；独立输入焦点 | `Popup.Child` 在页面 visual tree 之外 | `XamlRoot` 绑定唯一 visual root；跨 island 需 bridge |
| **Compose** `Dialog` / `Popup` | composition（Dialog 内容是调用者的 subcomposition） | 独立 window：`Dialog` 是 `android.app.Dialog`，`Popup` 是 `WindowManager` 中的 `PopupLayout` | 窗口级 z / input，由 `WindowManager` 排序 | 内容不在调用者 view 树中 | CompositionLocal 经子组合传播；focus / back 独立处理 |
| **Avalonia** `Popup` | 逻辑树 | 两种宿主：`PopupRoot`（独立 `TopLevel`）或 `OverlayPopupHost`（父窗口 `OverlayLayer`） | 独立窗口 → OS；嵌入 → `OverlayLayer` 的可视顺序 | 不在普通 children 中 | Popup 拥有 host；`OverlayLayer` 在内容之上命中 |
| **SwiftUI** | View 树 | 表现层（`.sheet`/`.popover`）或布局内 `.overlay`/`ZStack` | 表现层拥有 dimming/dismiss/hit；`zIndex` 只排同级 | `.overlay` 是布局内前置；presentation 在视图布局之外 | 环境值传入 presented content；`.sheet` 在 compact 下自适应全屏 |

补充事实（来自官方文档）：

- **Flutter**：`OverlayEntry` 的 builder「把 widget 子树构建为目标 `Overlay` 的子节点」，
  因此拿不到声明者的 `InheritedWidget`；`OverlayPortal` 改为「把 overlay child 构建为自身的子 widget」，
  以保证继承上下文和「overlay child 不会晚于 `OverlayPortal` 销毁」，代价是实现更复杂
  （global key reparenting）。`opaque` 条目会让下方条目默认不构建，除非 `maintainState`。
- **React**：portal「只改变 DOM 节点的物理位置」，其他一切仍按 React 树——
  「child 能访问父树提供的 context，事件按 React 树冒泡」。React 不提供 z 序模型。
- **Vue**：Teleport「只改变渲染后的 DOM 结构，不影响逻辑层级」。
- **Qt Quick**：Popup 的 `contentItem` 在显示时被自动挂到窗口 overlay；
  属性继承「通过 parent window，而不是 object/visual parent」；
  官方明确记录了提升的代价：对声明树施加的 `scale` 不会作用到浮层，
  需要把同样的 scale 施加到 `Overlay.overlay`。
- **Web**：top layer 是「完全由 UA 管理的有序集合」，元素「不按文档位置正常布局，
  而是像根元素的兄弟一样生成盒子」；祖先的 `overflow`/`transform`/`z-index` 不能裁剪或遮挡它，
  但 `display:none` 的祖先仍会抑制它。`dialog.showModal()` 让文档其余部分 inert；
  `popover` 则始终非模态。只提升盒子，不移动节点。
- **egui**：没有 retained 树，Area 通过 `Order`/`LayerId` 决定层；
  但即使如此，仍提供 `accessibility_parent` 把弹层挂回打开它的控件，
  避免无障碍树里「浮在根上」。`interactable(false)` 让点击穿透。
- **Dear ImGui**：没有组件树；`g.Windows` 保持 back-to-front 顺序，`FocusWindow()` 把窗口提到最前，
  popup 恒在普通窗口之上；`g.HoveredWindow` 每帧 front-to-back 解析，
  modal popup 会阻止其后的窗口被 hover/focus。`SetNextWindowPos` 只定位，不改 z 序。
- **Bevy UI**：retained ECS 层级；`ZIndex` 只排序同级兄弟，`GlobalZIndex` 把节点提升为 stack root
  并让子树保持连续（等价于 stacking context）；`ui_stack_system` 每帧重建 `UiStack`，
  渲染与 picking 都消费它；picking 反向遍历，遇到 `should_block_lower` 即停。
- **Slint**：`PopupWindow` 声明在组件内，但形成独立作用域（外部不可访问其内容）；
  `PopupWindowLocation` 由后端选择 `TopLevel(WindowAdapter)`（真实 OS 窗口）或
  `ChildWindow(LogicalPoint)`（嵌入场景），非模态，`close-policy` 控制关闭。
- **Kivy**：`ModalView.open()` 把 view 加到 `Window`，因此它不是打开它的按钮的子节点；
  **Window 的子节点顺序同时决定绘制与 touch 优先级**；`auto_dismiss` 处理外点/Esc；
  模态感来自「覆盖全窗 + 消费 touch」，不是模态标志。
- **LVGL**：layer 是 display 拥有的永久 screen 对象（bottom / screen / top / sys），
  **层本身就在对象树里**，`lv_obj_set_parent(obj, lv_layer_top())` 是重挂而非只改绘制；
  顺序 = 固定层序 + 层内子序；top/system 默认可穿透，设为 clickable 即吸收全部点击。
- **Qt 的列表只是 bookkeeping**：`QQuickOverlay` 维护 `allPopups` / `allDrawers` /
  `mouseGrabberPopup`，但这些只用于事件路由与 dimmer 几何；
  `stackingOrderPopups()` 读的是 `paintOrderChildItems()`——**层叠顺序以 overlay 的子序为准**。
  Qt Widgets 则相反：`QDialog` / `QMenu` 都是独立原生顶层窗口，z 序由窗口管理器决定。
- **WPF**：`Popup.Child` 渲染到独立 Win32 顶层窗口（`PopupRoot` / `HwndSource`）；
  `Popup` 对象本身仍在 logical tree，DataContext/资源照常流动，但 child 不在父窗口 visual tree。
  代价是 airspace（不能与 WPF 视觉交错）与 `RenderTargetBitmap` 捕获不到。
  `AdornerLayer` 是树内真实 visual 节点（默认窗口模板的最后子节点），adorners 在内容之上
  按添加顺序绘制/命中，但仍低于 popup 窗口。
- **WinUI 3**：`Popup.Child` 在页面 visual tree 之外，由独立 popup root 承载；
  `XamlRoot` 把 popup/flyout 绑定到唯一 visual root；桌面端 out-of-tree XAML 用
  `ContentIsland` + `DesktopChildSiteBridge` 实现，独立窗口也意味着独立输入焦点。
- **Compose**：`Dialog` 是真实 `android.app.Dialog` 窗口 + `ComposeView`，
  内容是调用者的 **subcomposition**（CompositionLocal 会传播）；
  `Popup` 是 `WindowManager` 中的 `PopupLayout`；两者都由窗口级 z/input 排序，
  没有全局 overlay 栈。
- **Avalonia**：`Popup` 通过 `IPopupHost` 呈现——桌面端 `PopupRoot` 是独立 `TopLevel`，
  或 `OverlayPopupHost` 嵌入父窗口的 `OverlayLayer`；后者随窗口裁剪、不能越出 OS 窗口，
  前者是独立窗口（airspace）。
- **SwiftUI**：`.sheet` / `.popover` 是 presentation，内容在视图布局之外，由表现层拥有
  dimming/dismiss/hit；`.overlay` 是布局内的隐式 `ZStack`，`zIndex` 只排同级、不能跨容器。
  `.sheet` 在 compact 环境会自适应成全屏。

### 7.1 从调研得到的七条规律

1. **两套关系，而非一套**：声明/逻辑关系负责 context、所有权、事件；宿主/渲染关系负责布局、绘制、
   命中顺序。保留 retained 树的框架都保留了这个区分，没有一个把浮层完全折叠进绘制阶段。
2. **z 序总是宿主/渲染树上的有序集合**：retained 树用「根/层的子节点顺序」表达
   （Kivy 的 Window 子序、LVGL 的层内子序、Bevy 的 `GlobalZIndex` 栈根、QML overlay 子序、
   Flutter entry 列表）；立即模式用显式列表（ImGui `g.Windows`、egui layer）。
   即使 CSS top layer 也是 UA 维护的有序集合，而不是「绘制时随便排」。
3. **barrier 是层的命中规则，不是绘制效果**：Bevy `should_block_lower`、LVGL clickable layer、
   ImGui modal popup、Flutter `ModalBarrier`、Web 的 inert，都是「命中/焦点在这一层停止」，
   与「画在最后」是两件事。lyncui 的 `barrier` 三态命中与之同构。
4. **提升必须补回跨树语义**：context/属性继承（React、Vue、Qt window、Flutter OverlayPortal）、
   生命周期所有权（Flutter OverlayPortal、React 卸载语义）、锚点相对声明父（Qt Popup）、
   无障碍父级（egui）。这些都不是绘制阶段能提供的。→ 本 ADR 的 `logical_parent`。
5. **渲染目标是后端选择**：Qt `Popup.Item` / `Popup.Window` / `Popup.Native`、
   Slint `TopLevel` / `ChildWindow` 都表明——同一个浮层模型可以嵌入场景层，也可以变成独立窗口，
   由后端/平台能力决定。**这才是「浮层作为渲染」的正确落点**：可变的是渲染目标，
   不变的是条目顺序与宿主关系。lyncui 的 `OverlayLayer` 就是那个渲染目标（DComp visual group）。
6. **只有无 retained 树的立即模式才能把浮层只当 layer**：egui/ImGui 没有树，所以 layer 就是模型；
   即便它们也要额外维护 `accessibility_parent` 或 popup 栈。一旦有 retained 树，
   布局约束和命中顺序就必须跟着宿主树走。
7. **宿主有三种形态，但都存在**：树内层/宿主 widget（Qt Quick / Kivy / LVGL /
   Avalonia overlay host / Bevy `GlobalZIndex` / Flutter `Overlay`）、
   独立 window/island（WPF / WinUI / Compose / Avalonia `PopupRoot` /
   Qt `Popup.Window` / Slint `TopLevel`）、独立 DOM 宿主树（React / Vue）。
   选择取决于平台是否支持多窗口、是否需要逃离窗口裁剪/airspace，不改变
   「有一个宿主结构拥有 z 序与 hit 规则」这一事实。**列表可以存在，但只能有一份顺序**：
   Qt 的 `allPopups` 不定义顺序，`stackingOrderPopups()` 读 `paintOrderChildItems()`；
   Flutter 的 entry 列表与 `Overlay` 的 Stack 子序一一对应。两者都不是「列表一套、树一套」。

### 7.2 barrier 的实现形态

barrier 是「浮层不是纯渲染」的最直接证据：它必须参与命中/焦点，而不只是绘制。

| 形态 | 代表 | barrier 存在哪 | 表现 |
|:---|:---|:---|:---|
| 条目属性 + 命中三态 | lyncui | `layer.barrier`（v0.7.0 为 `ContentEntry.barrier`） | 未命中且 barrier → 返回 `None`，不落到内容区 |
| 遮罩 widget | Flutter | `ModalBarrier` 是 entry 中的真实 widget | 占满全屏、吸收点击、可 `dismissible` |
| inert / 焦点限制 | Web `dialog.showModal()` | UA 状态，没有 barrier 节点 | 文档其余部分 inert，焦点不能离开 dialog |
| 层的命中开关 | Bevy / LVGL / ImGui | `should_block_lower` / clickable layer / modal popup | 命中遍历在该层停止 |
| 全屏遮罩 item | Qt / Kivy | overlay 的 modal 标志或全屏 item | 拦截事件、可选 dim |

lyncui 的 barrier 是「层属性 + 命中三态」，最接近 Bevy/LVGL；
它不需要额外节点，因此把 barrier 挂在层节点上比引入遮罩组件更贴合现有模型。

## 8. 方案对比与取舍

标签说明：A = v0.7.0 现状（`ContentStack` 为顺序权威）；L = Layer-as-entry（层即条目）；
R = Render-only（纯渲染）；D = Dual-parent（逻辑/渲染双父）。「C」在本仓库已指 v0.7.0 的
OverlayHost 方案；「B」在 ADR 0002 中指 `Window._children` 混装内容与浮层的旧方案。

### A. v0.7.0 现状

- 优点：已稳定；DComp 视觉组、焦点遮挡、锚定布局都有测试。
- 缺点：5 份状态 + 重入集合；树序无意义；owner 与 parent 两套所有权；`_attaching`/回滚/双销毁
  窗口等都是双权威的补丁。
- 结论：不作为目标态；公开 API 在迁移期允许只读适配，最终删除。

### L. 层即条目（Layer-as-entry，本 ADR 的地基）

```text
OverlayManager._children = [BaseLayer, OverlayLayer(active), OverlayLayer(inactive), ...]
                                   ↑ index 0        ↑ z 序 = active 层在 children 中的顺序
```

- `OverlayLayer` 持有条目元数据（component / barrier / layer_name / owner / placement /
  dismiss_on_outside_click）与 `active` 标志。
- 删除 `_layers`、`_host_added`、`_owners`、`_attaching`；顺序 = children 顺序。
- 优点：顺序/元数据只有一份；`move_to_front` = 移动子节点；可删掉 2 条 ADR 0002 不变量
  和约 200–300 行状态代码。
- 渲染边界不变：渲染器仍只消费 `layer.visual_token`。

### 为什么最终不止于 L

L 解决了「顺序权威」，但仍有三个缺口，本 ADR 一并收口：

1. **管理器仍是公开角色**：`OverlayManager` 是 `Window` 的直接子组件并被导出；
   L 之后它仍会被业务代码当作「宿主」。目标是把宿主做成普通组件 `OverlayHost`，
   管理器退为内部实现，业务只需认识 `OverlayHost` 与 `layer=`。
2. **声明关系仍隐式**：L 把 `owner` 留在层/条目上，context 与事件冒泡仍断裂。
   本 ADR 显式引入 `logical_parent`，让「树」真的表达「谁声明了谁」。
3. **无服务层**：Message/Notification 目前要求 `window.add_child(msg)` 才能拿到 owner；
   目标是 per-window 服务 facade，条目仍是层里的组件。

### R. 纯渲染提升（Render-only，不推荐）

浮层组件保留在声明父下，布局/绘制/命中在窗口层另行处理：

- 布局：浮层必须拿到窗口约束、脱离父容器裁剪、按窗口坐标落位——`layout()` 的
  「constraints go down」链条被打破。
- 绘制：`Component.paint` 沿父链 `translate(offset)`；祖先的滚动偏移/Transform 会污染浮层，
  必须跳过子树、改用窗口坐标重画。
- 命中：`find_component_at` 沿父链递归；必须维护一份「top layer 顺序」并优先命中，
  这份顺序最终还是要存起来。
- 生命周期：声明父卸载时浮层要级联销毁；如果仍在父的 `_children` 中，天然跟随，
  但「已弹出、父仍存活」与「父已卸载、浮层还在动画」需要额外规则。
- core 成本：`parent` 目前同时服务 `get_absolute_position`、`paint`、`find_component_at`、
  `update_absolute_position`、`unmount`、`get_root_window`、视口剔除、视觉组归因、
  滚动偏移。拆成 logical/layout/paint 三个父关系是 core 级重构。
- 结论：不做。它把复杂度从 `ui/overlay/` 搬进 `ui/core.py`，且无法消除「top layer 有序集合」。

### D. 完整双父模型（本 ADR 取最小部分）

显式区分 `logical_parent`（context/所有权/事件）与宿主 `parent`（布局/绘制/命中），
是 R 的前置条件，也是 React/Flutter OverlayPortal 的模型。
本 ADR 实施 D 的最小部分：`logical_parent` 参与 context、事件冒泡、生命周期与所有权，
**不**参与 layout/paint/hit-test；不引入第三个父指针。

## 9. 决策

1. **采纳 P1 并超出 L**：目标态为「声明树 + `OverlayHost` 组件 + `layer=` +
   `logical_parent` + 服务」；`OverlayManager` 内部化，`ContentStack` / `ContentEntry` 删除。
2. **采纳「渲染目标可替换」的部分**：浮层不是纯渲染；保留 `OverlayLayer` 作为
   **渲染单元**（DComp visual group / 独立 surface / 脏区单元），但顺序、barrier、owner
   由树节点承载。
3. **显式化逻辑父/宿主父分离**：`logical_parent`（声明父，context/事件/生命周期/所有权）；
   `parent`（宿主父，layout/paint/hit-test）。`logical_children` 是只读视图，
   不参与布局、绘制、命中，也不重复挂载/卸载。
4. **浮层放置是每实例策略**：`inline` / `overlay`，类属性只提供默认值（`default_layer`）。
   `OverlayComponent`、`Overlay`、`Window.show_overlay` 统一走 `OverlayHost.adopt /
   release / dispose`，不保留四套入口。
5. **延迟 adopt**：首次 `show()` / `open=True` 时才建层；声明但从未显示的组件不占层。
   `close()` 保留层与实例，`dispose()` 是终态。
6. **服务 per-window**：`window.message / notification / loading / dialog` 懒创建、
   可注入 fake、随窗口销毁；禁止模块级单例。
7. **不实施 R**。若未来出现以下任一条件，再单独立 ADR：
   - 第二个真实渲染后端要求独立 render tree；
   - 多窗口 / 跨窗口浮层；
   - 需要对浮层做与内容区不同的布局算法（不只是 placement）。
8. **破坏性迁移**：`ContentStack` / `ContentEntry` / `OverlayManager` 公开面、
   `window.content_stack` / `window.overlay_manager`、`_overlay_layer_name` 一律删除，
   必须提供 `docs/MIGRATION_0.8.md` 与 `CHANGELOG.md` 条目。
9. **迁移节奏**：按 `TODO.md`（已移除，见 git 历史）的 O0 → O7 分阶段，每步保持
   `uv run ruff check` / `uv run mypy src` / `uv run pytest` 全绿，且每个任务独立提交。

## 10. 迁移方向（旧 → 新）

| 旧 | 新 | 说明 |
|:---|:---|:---|
| `ContentStack.push(component, layer_name=...)` | `Overlay` / `layer=` / `window.show_overlay(...)` | 声明式优先；命令式返回 `OverlayHandle` |
| `window.content_stack` / `window.overlay_manager` | `window.overlays` / `OverlayHost` | 管理器不再是公开角色 |
| `window.hide_overlay(c)` / `window.dispose_overlay(c)` | `handle.close()` / `handle.dispose()` | 不保留别名，避免第二套动词 |
| `_OverlayComponentBase` | `OverlayComponent` | 保留显隐语义，删除自注册 |
| `_overlay_layer_name = "modal"` | `default_layer = "modal"` + `layer=` | 类属性只提供默认值 |
| `Portal(child=...)` | `Overlay(child=...)` | 生命周期与 context 语义保持 |
| `ContentEntry.owner` | `logical_parent` | 采用只改宿主父，不改声明父 |
| `window.add_child(msg)` | `window.message.success(...)` | 服务 facade；条目仍在 message 层 |
| `Modal` 入栈控制器 | `Dialog(layer="modal", open=...)` | 单组件，遮罩与面板是内部子组件 |

阶段划分（O0–O7 已全部完成）：

1. **O0**：ADR 定稿、行为基线、公开 API 契约（红测试）。
2. **O1**：`logical_parent`、`OverlayHost` + 有序层、adopt/release/dispose、命中/焦点/事件路径、
   视觉组归因。**未过 O1 不进入 O4。**
3. **O2**：`layer=` / `Overlay` / `Overlay.of`、`OverlayHandle`、生命周期语义、placement 集成。
4. **O3**：服务基础设施、Message/Notification/Loading/Dialog 服务、`Window` 服务属性。
5. **O4**：Dialog/Modal/Fullscreen、Tooltip/Popover、Select/Menu/Picker、Portal 迁移。
6. **O5**：公开面收敛、`_OverlayComponentBase` 移除、死代码清理、破坏性发布与迁移指南。
7. **O6**：`AGENTS.md`、`GUIDE_overlay.md`、示例、ADR 状态与索引。
8. **O7**：全量门禁、性能基线（含浮层专项）、生命周期/泄漏回归、发布检查。

回滚策略：O1 期间旧适配层（`window.overlay_manager` 只读）保留，O5 统一删除；
任一阶段失败可停在「宿主新路径 + 旧只读适配」状态，不出现双写顺序。

## 11. 风险与缓解

| 风险 | 缓解 |
|:---|:---|
| 两个父指针被混用 | 测试锁定「事件/context 走 logical、layout/hit 走 parent」；review 检查 |
| 事件路径改变导致回归 | 专项测试：页面内声明 Dialog 的冒泡/捕获/局部坐标 |
| 服务变成隐藏全局状态 | per-window + 可注入 + 禁止模块级单例 |
| 惰性 adopt 增加首次显示延迟 | 测量首帧；高频浮层可预创建/保留层 |
| DComp 表面增多 | 惰性 adopt + 隐藏层回收；O7.2 观察表面数量 |
| 迁移不彻底留下双模型 | O5.3 `grep` 清单 + 公开 API 测试；未过 O5 不发布 |
| 文档滞后 | O6 与代码同阶段完成；AGENTS 作为执行约束 |
| 性能回归 | O7.2 基线 + 专项；>10% 必须解释或优化 |
| 多窗口需求提前到来 | 保持 per-window 服务/宿主；多窗口另立 ADR，不临时加全局栈 |

## 12. 明确不做的事

- 不把 Modal/Dialog/Drawer 改成「内容区普通组件 + paint 时置顶」。
- 不删除 `OverlayLayer`（它是布局盒 + 视觉组 token，删了会把 placement/tight 约束推给每个弹层）。
- 不新增第三套父子关系（`parent` / `logical_parent` 之外）。
- 不把 `OverlayManager` 合并回 `Window`（ADR 0002 已论证 Window 会重新变胖）。
- 不为旧 API 保留多个同义动词（`hide_overlay` 与 `handle.close()` 只留后者）。

## 0.8 收敛补充（2026-10-28）

- **`Portal` 已删除**（A1）：本文 §10 与 O4 阶段记录中的 `Portal → Overlay`
  属历史决策记录；最终公开面只保留 `Overlay`（顶层 `lyncui.Overlay`）。
  迁移注意：`Portal` 默认 `layer="modal"`，而 `Overlay` 默认 `layer=None`（内联），
  原 `Portal(...)` 调用需显式写 `layer="modal"`。

## 参考

**本仓库**

- [ADR 0002：浮层职责与入口收敛](0002-overlay-consolidation.md)（已被本 ADR 取代）
- [ADR 0003：渲染器接口](0003-renderer-interface.md)
- [GUIDE_overlay.md](../GUIDE_overlay.md)（当前宿主模型与 API）
- [分层渲染](../GUIDE_rendering.md)
- `TODO.md`（O0–O7 实施拆解，已随 0.8 完成移除，见 git 历史）
- `src/lyncui/core/content_stack.py`、`src/lyncui/ui/overlay/overlay_manager.py`、
  `src/lyncui/ui/feedback/_overlay_base.py`（v0.7.0 现状）

**外部**

- React `createPortal`：<https://react.dev/reference/react-dom/createPortal>
- Vue `<Teleport>`：<https://vuejs.org/guide/built-ins/teleport.html>
- Flutter `OverlayEntry` / `OverlayPortal`：
  <https://api.flutter.dev/flutter/widgets/OverlayEntry-class.html>、
  <https://api.flutter.dev/flutter/widgets/OverlayPortal-class.html>
- Qt Quick `Popup`：<https://doc.qt.io/qt-6/qml-qtquick-controls-popup.html>
- CSS Position 4 top layer：<https://drafts.csswg.org/css-position-4/#top-layer>
- `<dialog>.showModal()`：<https://developer.mozilla.org/en-US/docs/Web/API/HTMLDialogElement/showModal>
- Popover API：<https://developer.mozilla.org/en-US/docs/Web/API/Popover_API>
- egui `Area`：<https://docs.rs/egui/latest/egui/containers/struct.Area.html>
- Dear ImGui：<https://github.com/ocornut/imgui>
- Bevy UI `ZIndex` / `GlobalZIndex` / `UiStack`：
  <https://docs.rs/bevy_ui/latest/bevy_ui/struct.ZIndex.html>、
  <https://docs.rs/bevy_ui/latest/bevy_ui/struct.GlobalZIndex.html>、
  <https://docs.rs/bevy_ui/latest/bevy_ui/struct.UiStack.html>
- Slint `PopupWindow`：<https://docs.slint.dev/latest/docs/slint/reference/window/popupwindow/>
- Kivy `ModalView`：<https://kivy.org/doc/stable/api-kivy.uix.modalview.html>
- LVGL screen layers：<https://lvgl.io/docs/open/main-modules/display/screen_layers>
- Qt Quick `Overlay`：<https://doc.qt.io/qt-6/qml-qtquick-controls-overlay.html>
- WPF `Popup` overview：<https://learn.microsoft.com/en-us/dotnet/desktop/wpf/controls/popup-overview>
- WPF adorners：<https://learn.microsoft.com/en-us/dotnet/desktop/wpf/advanced/adorner-overview>
- WinUI `Popup`：<https://learn.microsoft.com/en-us/windows/windows-app-sdk/api/winrt/microsoft.ui.xaml.controls.primitives.popup>
- WinUI `XamlRoot`：<https://learn.microsoft.com/en-us/windows/windows-app-sdk/api/winrt/microsoft.ui.xaml.xamlroot>
- Compose `Dialog` / `Popup`：<https://developer.android.com/reference/kotlin/androidx/compose/ui/window/package-summary>
- Avalonia `OverlayLayer`：<https://docs.avaloniaui.net/api/avalonia/controls/primitives/overlaylayer>
- Avalonia `OverlayPopupHost`：<https://docs.avaloniaui.net/api/avalonia/controls/primitives/overlaypopuphost>
- SwiftUI `overlay(alignment:content:)`：<https://developer.apple.com/documentation/swiftui/view/overlay(alignment:content:)>
- SwiftUI `zIndex`：<https://developer.apple.com/documentation/swiftui/view/zindex(_:)>

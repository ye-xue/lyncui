# 浮层指南（Overlay）—— 0.11 API

> **状态：实现已落地（O1–O5，2026-10-25）；z 序语义更新（ADR 0005，2026-10-31）；
> 0.11 组件/服务命名已同步（Modal / ModalMask / destroy / open）。**
> 本文是当前浮层 API 的使用契约与内部模型说明。0.7 的栈/管理器公开面已删除，
> 旧指南改为迁移重定向页。
>
> 决策依据：[ADR 0004](adr/0004-overlay-order-authority.md)（宿主/声明关系）与
> [ADR 0005](adr/0005-overlay-insertion-order.md)（z 序 = 条目插入序）。
> 迁移对照：[MIGRATION_0.8.md](MIGRATION_0.8.md)（O5.4 生成）。

## 心智模型

窗口里只有两类东西：

```text
Window
├─ 内容        window.add_child(...)
└─ 浮层        后显示的在上（条目插入序 = z 序）
   loading / modal / message / notification / popover / tooltip / fullscreen
```

用户只需要记两条规则：

> **组件在哪里声明，就属于哪里；`layer=` 只改变它的默认交互策略与布局，不改变它属于谁。**
>
> **z 序由显示顺序决定：后 adopt / show / 服务新增条目在上；层名不决定 z 序。**

选型三选一（服务 / 组件 + `layer=` / 普通组件）：

| 场景 | 选型 |
|:---|:---|
| 全局反馈、fire-and-forget | 服务（`window.message` / `notification` / `loading`） |
| 简单确认/提示 | 服务（`window.modal.*` / `window.modal_mask.show`） |
| 命令式抽屉 / 全屏 | 服务（`window.drawer.open` / `window.fullscreen.enter`） |
| 实时性能观测 | 服务（`window.perf_overlay.show`，见 [GUIDE_perf_overlay.md](GUIDE_perf_overlay.md)） |
| 窗口内可移动 / 缩放的检查器、工具面板 | `FloatingWindow`（非模态、默认 `popover`、不抢焦点、不阻断下层） |
| 内容依赖局部 state/context | 组件 + `layer=` |
| 锚定到触发器 | 组件 + `layer=` + `placement=` |
| 内联展示 | 普通组件（Alert / 内联 MessageList） |

## 快速开始

### 1. 声明式 Modal（内容依赖页面 state）

```python
from tiny_gui.ui import Button, Modal, Text
from tiny_gui.core import create_signal

open_signal, set_open = create_signal(False)

page = Button(
    text="删除",
    on_click=lambda e=None: set_open(True),
)

modal = Modal(
    layer="modal",                 # 放置策略；默认 "modal"
    open=open_signal,              # 声明式开关（Signal getter）
    title="确认删除",
    content="此操作不可撤销。",
    type="confirm",
    on_ok=lambda event=None: delete_item(),
    after_open_change=lambda opened: set_open(opened),
    child=Text("也可以放任意子树"),
)
```

`layer=None` 时同一组件按普通内容内联布局，行为与普通组件一致。

### 2. 任意子树的 `Overlay`

```python
from tiny_gui.ui import Column, Container, Overlay, Text

Overlay(
    layer="popover",
    placement=placement,               # OverlayPlacement（可省略）
    barrier=False,
    dismiss_on_outside_click=True,
    consume_outside_press=True,        # 外点关闭后吞掉该击（默认 False = 放行到下层）
    child=Container(
        padding=12,
        child=Column(children=[Text("任意子树")]),
    ),
)
```

`Overlay` 是 0×0 包装器：`on_mount` 把 child adopt 到最近宿主，`on_unmount` 释放；
child 或 layer 变化时重入。调用方的 context 作用域保留。

### 3. 命令式逃生口

```python
handle = window.show_overlay(
    component,
    layer="modal",
    placement=None,
    barrier=True,
    dismiss_on_outside_click=False,
    owner=page,                # 页面卸载时级联销毁；默认归 Window
)

handle.close()                 # 隐藏并出层（release），实例与层保留，可再次 open
handle.dispose()               # 销毁并移除层（终态，再次 open 抛错）
handle.to_front()              # 全局置顶（跨层）
handle.to_back()               # 全局置底（仍浮于内容之上）
handle.is_open                 # 组件是否可见（含退出动画期间）
handle.is_adopted              # 是否仍在浮层层内（release 后为 False）
handle.component               # 组件引用

window.overlays                # 只读 tuple，当前活动浮层组件
```

命令式 Modal / 裸遮罩服务同属这一返回值契约：

```python
handle = window.modal.info("内容", title="提示")      # 也返回 OverlayHandle
modal = handle.component                              # 需要组件方法/字段时取 component
handle = window.modal_mask.show(child=panel)          # 裸遮罩同理
```

关闭（`handle.close()` 或 `component.hide()`）后经 `COMMAND_DESTROY_DELAY_MS`
延迟自动销毁，覆盖退出动画；不要在销毁后复用组件。

### 4. 窗口服务（全局反馈）

```python
window.message.success("保存成功")
window.message.warning("网络较慢")
window.notification.success("构建完成", "产物已写入 dist/")   # info / warning / error 同签名
window.notification.open(title="构建完成", description="产物已写入 dist/")
window.loading.show(); window.loading.hide()          # 引用计数
window.modal.info("这是一条提示")
window.modal.success("保存成功")
window.modal.confirm("确认删除？", on_ok=..., on_cancel=...)
window.modal.create(child=Panel(), title="自定义")     # child 优先于 content
window.modal_mask.show(child=Panel())                  # 裸遮罩（无对话框外壳）
window.fullscreen.enter(child=Player())                # 全屏（单实例复用）
window.fullscreen.exit()
window.drawer.open(child=Panel(), placement="right", size="large")   # 抽屉（modal 层）
# size: default / large / 像素值；另支持 closable / extra / footer
```

命令式服务按语义分为三族，返回值与关闭方式随族固定：

| 族 | 服务 | 打开 | 返回 | 关闭 |
|:---|:---|:---|:---|:---|
| 条目（可多条） | `message` | `open` / `success` / `warning` / `error` / `info` | `int`（消息 id） | `destroy(id 或 MessageItem)` / `destroy()` |
| 条目（可多条） | `notification` | `open` | `NotificationItem` | `destroy(item)` / `destroy()` |
| 单例 | `loading` | `show` | `LoadingService`（可链式） | `hide()`（引用计数） |
| 单例 | `fullscreen` | `enter` | `Fullscreen` | `exit()` / `toggle()` |
| 一次性浮层 | `modal` | `confirm` / `info` / `success` / `warning` / `error` / `create` | `OverlayHandle` | `handle.close()` / `component.hide()`（关闭后延迟销毁） |
| 一次性浮层 | `modal_mask` | `show` | `OverlayHandle` | 同上 |
| 一次性浮层 | `drawer` | `open` | `OverlayHandle` | 同上 |

`message` / `notification` 的 `duration` 单位为**秒**，`0` 表示不自动关闭；
`message.open(..., on_close=...)` 与 `notification.open(..., on_close=...)` 均在
条目真正移除后回调一次（自动关闭、手动关闭、`destroy()` 都会触发）。
`message.destroy()` 返回是否命中；无参数 `destroy()` 清空全部。

`notification` 的 `type` 对齐 antd：仅 `success` / `info` / `warning` / `error`
（无 `loading`）；`Notification(placement=...)` 支持 antd 的六种位置
（`top` / `topLeft` / `topRight` / `bottom` / `bottomLeft` / `bottomRight`）。

条目服务（`message` / `notification` / `loading`）固定为窗口级、不提供 `owner`；
需要页面级生命周期的反馈请使用 `modal` / `modal_mask` / `drawer` 的 `owner=page`，
或自定义浮层 + `window.show_overlay(..., owner=page)`。
`loading.show()` 默认阻塞命中/焦点（遮罩拦截鼠标与键盘），仅视觉提示时传
`blocking=False`。

`window.modal` 的 `info` / `success` / `warning` / `error` / `confirm` / `create`
均返回 `OverlayHandle`，其余 `Modal` 构造参数（`panel_width` /
`mask_closable` / `keyboard` 等）原样透传；关闭后延迟自动销毁。
`window.modal_mask.show(child=..., mask_closable=..., mask_opacity=...)` 同样返回
`OverlayHandle`，内容完全由 `child` 决定。

`window.fullscreen.enter(child=...)` 首次创建 `Fullscreen` 并采用到 `fullscreen`
层，之后复用同一实例；`exit()` 只退出全屏（保留实例与层），再次 `enter()`
可直接恢复，传入不同 `child` 时替换子树。

`window.drawer.open(child=...)` 每次新建 `Drawer` 并采用到 `modal` 层
（barrier + focus trap 预设），关闭后延迟自动销毁；`size` / `closable` /
`extra` / `footer` 与声明式 `Drawer` 同义。`mask_closable=False` 时点击
抽屉外部会被遮罩消费而非穿透；声明式 `Drawer` 的 `default_layer` 仍为
`None`，内联/父容器承载用法不受影响。

服务是 **per-window** 的 facade，不是全局单例：创建的条目仍是浮层层里的普通组件，
不引入第二棵树；窗口销毁时统一清理。需要组合/绑定/锚定的场景请用组件 + `layer=`：

消息与通知条目使用统一数据模型：`MessageItem` / `NotificationItem` 共同继承
`TransientItem`（`type` / `duration` / `timer_id` / `visible` / `on_close`）。
条目只承载状态；`window.message` 持有 id 计数、`max_count` / `duration` /
`default_closable` 配置与自动关闭定时器，`Message` 视图只提供
`append_item` / `remove_item` / `clear` 与渲染（直接使用视图时需自行调度关闭时机）。
`window.notification` 持有 `max_count` 与自动关闭定时器，`Notification` 视图只负责
渲染、hover/关闭按钮命中与布局（`add_item` / `remove_item` 为低层操作）。

### 服务的作用域约定

- 服务是 **window 级、跨页面**：路由切换不会销毁 `window.message` / `notification`
  的条目；它们是「应用级反馈」。
- **页面级浮层用 owner**：`window.show_overlay(..., owner=page)` /
  `window.modal.confirm(..., owner=page)`；页面卸载时级联销毁。
- **可复用组件内部禁止**取 `window.<service>`（`message` / `notification` / `loading` /
  `modal` / `modal_mask` / `fullscreen` / `drawer`）：组件只能通过参数/回调把反馈需求交给
  页面，由页面决定使用服务还是组件。
- 服务随窗口销毁：定时器、视图条目、层内实例统一清理；窗口关闭后再访问
  `window.message` 会抛 `RuntimeError`。

## 高级：嵌套宿主与自定义层

普通应用无需本节：`Window` 已自带默认根宿主，内容走 `window.add_child()`，
浮层走 `layer=` / `window.show_overlay()` / 服务。需要**作用域隔离**（内层浮层只在
自身子树内绘制/命中）或**自定义层集合**时，直接使用 `OverlayHost` 组件：

```python
from tiny_gui.ui import Overlay, OverlayHost

host = OverlayHost(layers=["notification", "message", "modal", "tooltip"])
page.add_child(host)

Overlay.of(component)          # 沿 logical_parent 找最近的 OverlayHost
```

没有宿主时隐式 adopt 抛明确错误（提示把浮层容器 `OverlayHost` 放进窗口）。

**嵌套宿主的视觉组归因**：嵌套宿主不是独立视觉组，其内容与浮层条目都随外层内容
绘制——归因继续上溯到外层条目根；嵌套宿主位于根内容区时归 `BASE_LAYER`。嵌套
`BaseLayer` 不构成归因边界（命中/遮挡语义与绘制归因语义相互独立）。

## 层与 z 序（ADR 0005）

默认层名及其预设（`layers=` 的名单顺序**不决定 z 序**）：

| 层 | 典型内容 | 默认 barrier | 默认 focus_trap |
|:---|:---|:---|:---|
| `loading` | 全局 loading（默认阻塞交互，`blocking=False` 放行穿透） | 是 | 是 |
| `modal` | Modal / ModalMask / Drawer | 是 | 是 |
| `message` | Message 服务条目 | 否 | 否 |
| `notification` | Notification 服务条目 | 否 | 否 |
| `popover` | Popover / Select / Menu / Picker | 否 | 否 |
| `tooltip` | Tooltip | 否 | 否 |
| `fullscreen` | Fullscreen | 是 | 是 |

**层名别名**：0.7 的 `dropdown` / `fixed` / `sticky` 由框架解析为 `popover`
（`LAYER_ALIASES`），共享同一层与全部预设；`layer_for(...).name` 始终返回规范名。
自定义层名在首次使用时惰性创建并追加。

规则：

- **z 序只有一个来源**：条目插入序（底 → 顶）。新 adopt / `show()` / 服务新增条目
  追加到栈顶；同一时刻后触发的在上。
- **层是语义预设**：层名只解析默认 `barrier` / `focus_trap` 与布局容器归属；
  换层不改变 z 序。需要调整顺序用句柄 `to_front()` / `to_back()`（全局，跨层）。
- `barrier` / `focus_trap` 是**条目**属性（创建时按 `layer_name` 解析默认值，
  `barrier=` 可覆盖）；barrier 只拦截其下方条目与内容，命中在条目边界停止，
  不是全屏 `hit_test`，也不是绘制遮罩。
- 典型结果：`notification` 与 `message` 谁后显示谁在上；`loading.show()` 可盖过
  已打开的 modal；tooltip / popover 不再"永远最上"，后显示的浮层会盖过它们。
- 每个活动条目一个视觉组（`BASE_LAYER` 除外），隐藏 / release 条目立即回收表面。

**Modal / ModalMask 遮罩基座**：两者 UX 不同（Modal 自带标题/按钮/面板，ModalMask 只有
遮罩 + 任意 child），但遮罩绘制、面板居中（含 resize 重新居中）与面板命中共享
`ui/feedback/_modal_surface.py`，alpha 均随动画进度缩放；遮罩按下的关闭策略保留在
各自组件（Modal 用 `on_cancel`，ModalMask 支持 `on_mask_click`）。
- **惰性 adopt**：首次 `show()` / `open=True` 才建层；声明但从未显示不占层。
- **显示即置顶**：`show()` / 重复 adopt / 服务新增条目都会把条目提到全局栈顶。
- 隐藏/release 的条目不参与绘制、命中、视觉组（表面回收），但保留实例可再次打开；
  再次 adopt 重新入栈顶。

## 浮层动画约束（ADR 0008）

- **显隐 / 堆叠让位 / 淡入淡出只用绘制期属性**（opacity / transform / scale / clip /
  内部绘制几何），动画帧禁止 `request_layout()`。
- **布局动画**（条目内滚动吸附、`Collapse`、`AnimatedProps` 改布局属性）允许
  `request_layout()`，但必须落在**条目级布局根**内：只重排该条目、只标脏该条目视觉组，
  不触发整窗布局 / `mark_all_layers_dirty`。
- **滚动偏移**在 layout 中烤进子组件 offset（AGENTS §18），不得用绘制期平移。
- 隐藏条目内的 loading 类循环动画会随有效可见性**暂停**（不推进、不维持帧循环），
  再次显示时从当前进度续播；依赖 `on_end` 完成清理的退场动画不纳入暂停语义。
- 分层渲染下动画稳定帧的 frame tokens 只含条目层（不含 `BASE_LAYER`），
  `mark_all_layers_dirty` 不增加；回归测试见 `tests/ui/test_window_layers.py`。

## 生命周期

```text
声明（mount）          不占层（惰性）
show()/open=True       adopt：建/复用层 → 挂载 → 显示
hide()/open=False      组件级隐藏：只切可见性，条目仍在层内（is_adopted=True）
adopt                  宿主/句柄采用（幂等）
handle.close()         release：出层并隐藏，实例与层保留
dispose()              摘层 + unmount（终态）
声明者 unmount          dispose_owned_by(logical_parent) 级联
窗口 close             全部 dispose
```

- 动画由组件负责；命令式浮层默认在关闭后延迟销毁（覆盖退出动画），
  句柄 `close()` 只 release、保留实例与层。
- **组件级 `hide()` ≠ 句柄级 `close()`**：前者不出层（`component.open` / `handle.is_open`
  只看可见性）；后者 release（`handle.is_adopted` 变为 False）。
- `window.message` 的「关掉一条消息」用 `destroy(id 或 MessageItem)`，与浮层出层无关。
- 关闭后再次 `show()` 复用同一实例与层，不重新 mount。
- `dispose()` 后再打开抛明确错误，必须重新创建实例。

## 事件与焦点

- **命中自顶向下（条目插入序反向）**：浮层优先于内容；barrier 条目未命中返回
  `None`（不穿透到其下方条目与内容）。
- **捕获/冒泡沿逻辑树**：在页面里声明的 Modal，其内部点击会冒泡到页面 handler（可 stop）。
- `event.local_x / local_y` 相对 `current_target`。
- 焦点遮挡：内容组件受所有可见 barrier 条目阻挡；条目内的组件只看其上方条目；
  `focus_trap` 条目（modal / loading / fullscreen 预设）把 Tab 限制在该条目及其
  上方条目内。
- **焦点归属（F-INFRA-03 / F-FB-07）**：barrier + `focus_trap` 条目打开时，
  `OverlayHost` 记录打开前焦点并把焦点移入条目内首个可聚焦组件（暂无可聚焦件时
  延迟到子组件挂载后进入）；条目隐藏 / release / dispose 时归还打开前焦点（原组件
  已卸载则清空）。组件侧调用 `OverlayHost.sync_focus_trap()` 同步该协议（Modal /
  Drawer / Fullscreen / Image 预览已接入）。
- **ModalMask 职责边界**：`ModalMask` 只是「遮罩 + 任意 child」基座，**不自带 ESC
  关闭与焦点管理**——ESC / 初始焦点 / 关闭后焦点归还由面板或业务内容自行负责（可复用
  `sync_focus_trap()` 协议）；遮罩点击关闭由 `on_mask_click` 决定（默认不关闭），
  与 Modal 的 `on_cancel` 语义分开。裸 `window.modal_mask.show(child=...)` 不产生
  对话框外壳，也不注册 `focus_trap` 之外的任何键盘行为。
- 浮动层出现/隐藏/重排后，框架校正焦点、鼠标捕获与 hover 状态。
- 外点关闭：`MOUSE_DOWN` 目标解析之前按插入序自顶向下检查
  `dismiss_on_outside_click`；barrier 条目不会因外点关闭。
- **外点默认放行**：关闭浮层后是否消费该点击由 `consume_outside_press` 控制，
  默认 `False` —— 同一击继续路由到下层组件（对齐 Flutter
  `consumeOutsideTap=false`）；传 `True` 则关闭后不再触发下层交互。
- **锚点不算外部**：点击点落在 `entry.placement` 的锚点（触发器）矩形内时，
  宿主不消费事件，继续按正常路径路由到触发器（rc-trigger 的 trigger ∪ popup
  语义）；输入框光标定位、Select 的再点关闭等均由触发器自身处理。

## `OverlayPlacement`

```python
OverlayPlacement(
    anchor=trigger_component,      # 或 anchor_rect_provider=callable
    preferred_side="bottom",       # top / bottom / left / right
    offset=(0, 4),                 # 正值 = 离锚点更远
    margin=4,
    flip=True,                     # 空间不足时翻到对侧
    clamp=True,                    # 夹取到窗口内
    match_anchor_width=False,
    cross_axis_align="start",      # start / center / end
)
```

- 面板尺寸由内容 + 窗口约束决定，位置每次布局重算（resize / scroll / DPI 后跟随）。
- 命中裁剪到面板实际矩形。
- `resolved_side` / `on_overlay_side_resolved(side)` 供气泡箭头使用。
- **Tooltip / Popover 共享气泡基座**（`ui/feedback/_anchored_bubble.py`）：
  `_AnchoredBubbleBase` 负责放置描述、解析方向、箭头尖端、`paint_bounds` 与命中透明；
  `build_bubble_path` 统一圆角面板 + 箭头轮廓。触发方式（hover / click）与内容排版
  保留在各自组件。

## 常见错误

| 错误 | 正确做法 |
|:---|:---|
| 手工入栈 / 出栈（0.7 栈 API，已删除） | 用 `layer=` / `Overlay` / `window.show_overlay` |
| 读取窗口上的旧栈/管理器只读属性（已删除） | 用 `layer=` / `show_overlay`；查询用 `window.overlays`（嵌套宿主用 `OverlayHost`） |
| 用私有类属性声明浮层身份（已删除） | `default_layer = "modal"`（或构造参数 `layer=`） |
| 为全局提示把 `Message()` 塞进树 | `window.message.success(...)` |
| 页面级浮层不带 owner | `owner=page`（或声明在页面内） |
| 同一实例既 inline 又 overlay | 先 `dispose()` 再以另一种方式创建 |
| 在可复用组件内取 `window.<service>` | 服务放在页面/窗口层，不进入可复用组件 |

## 内部模型：为什么宿主是组件

### FloatingWindow（窗口内非模态浮窗）

```python
from tiny_gui.ui import Button, FloatingWindow, Input, Text

inspector = FloatingWindow(
    title="检查器",
    bounds=(40, 60, 360, 260),       # (x, y, width, height)，逻辑像素
    # x/y 置 None = 首次居中；width/height 置 None = 使用主题默认尺寸
    child=Input(placeholder="可正常输入"),
    footer=Button(text="关闭", on_click=lambda event: inspector.hide()),
    maximizable=True,                 # 标题栏显示最大化 / 还原按钮（默认）
    double_click_maximize=True,       # 双击空白标题栏也可切换（默认）
)
inspector.show()                    # 或 open=signal 声明式；需要归属页面时
                                    # window.show_overlay(inspector, owner=page)
inspector.maximize()                # 或 restore() / toggle_maximize()；只影响此浮窗
maximized = inspector.maximized     # 只读布尔状态
```

- 仅在宿主窗口客户区内合成，不创建原生窗口、不带遮罩、不安装焦点陷阱；`layer` 只接受默认的 `popover`。
- `geometry` 是当前实际 `(x, y, width, height)`；`bounds` 保留用户意图。拖标题栏移动，拖四边/四角缩放；最小、最大尺寸及窗口边缘会钳制拖动，客户区缩小时收敛，恢复后按 `bounds` 重新适配。
- `closable=False` 隐藏关闭按钮；`movable=False` / `resizable=False` 禁用对应手势；`keyboard=False` 禁用窗内 ESC。`on_close` 收到关闭请求原生 Event，`on_geometry_change` 在用户手势或最大化 / 还原改变几何后收到浮点四元组（宿主 resize 收敛不通知）。
- `hide()` / 关闭按钮 / ESC 保留实例、内容状态与几何（通过已采用条目隐藏）；`OverlayHandle.close()` 出层也保留实例；`OverlayHandle.dispose()` 为终态。鼠标手势使用 `FocusManager` 捕获，隐藏、禁用、卸载或捕获丢失均止住手势并恢复光标。
- 关闭按钮复用 `CloseButton` 与 Modal 同档几何：16px 图标、32px 悬停/命中盒（compact 主题随 `height_default` 收缩）；圆角与状态色沿用当前主题的组件 token。
- **最大化 / 还原只作用于浮窗自身**：最大化占满宿主客户区四周保留 `margin` 的可用区域（忽略 `min_*` / `max_*` 尺寸上限），不改变原生窗口大小、浮层条目或 z 序。期间禁用拖动和四边/四角缩放；按钮与双击不会启动拖动。按钮在关闭件左侧，常规显示 `Border` 图标、最大化后显示 `Block` 图标；按钮可键盘 Enter / Space 操作。
- `maximizable=False` 隐藏按钮并关闭最大化功能（双击与 `maximize()` / `toggle_maximize()` 都不再生效；若已最大化会先还原）；`double_click_maximize=False` 只关闭空白标题栏上的左键双击入口，按钮和程序化切换仍可使用。两个布尔属性均可在运行期修改。附加 `extra`、正文、页脚或按钮上的双击不触发标题栏切换。
- 最大化前的用户 `bounds` 会保留，`restore()` 还原它（宿主已缩小则按当前客户区收敛，宿主恢复后再按保存的意图适配）；`geometry` 始终是当前实际矩形。最大化 / 还原改变几何时触发 `on_geometry_change`，宿主 resize 造成的重算不触发。隐藏再显示保留最大化状态；最大化期间显式赋 `bounds` 会退出最大化并采用新几何。最大化按钮文字 / 背景状态色由 `control`、`control_hover`、`control_bg`、`control_bg_active` 组件 token 控制。

本节是给维护者/高级用户的实现说明；日常使用无需了解。

```text
Window
└── OverlayHost（唯一直接子组件；可配置、可嵌套；一般无需直接创建）
    ├── BaseLayer（内容区）
    ├── OverlayLayer "loading"
    ├── OverlayLayer "modal"
    ├── OverlayLayer "message"
    ├── OverlayLayer "notification"
    ├── OverlayLayer "popover"
    ├── OverlayLayer "tooltip"
    └── OverlayLayer "fullscreen"

services（per-window，条目仍落在上面的命名层）：
    message / notification / loading / dialog
private（不导出）：宿主内部条目记录
```

- `OverlayHost` 是**组件**，不是管理器；层只是它的布局子容器，
  **z 序由宿主条目插入序决定**（层序不参与）。
- 条目记录是宿主私有实现（插入序 / barrier / focus_trap / owner / placement /
  生命周期），不出现在公开 API、不被业务代码引用。
- 浮层组件的 `logical_parent` 是声明者，`parent` 是宿主层：
  context/事件冒泡/生命周期沿前者，布局/绘制/命中沿后者。
- 顺序权威放在宿主账本（`_records`）：绘制、命中、焦点与 DComp 视觉组都消费
  同一份插入序；层只提供预设，避免"层名顺序"与"显示时间"两份语义冲突。
- 能力边界：浮层只在窗口客户区内合成，不能越出窗口（原生 popup 窗口见
  [ADR 0004 §6](adr/0004-overlay-order-authority.md) 非目标）。

## 服务契约（message / notification / loading / modal / drawer）

- **三族返回 / 关闭**：条目族（`message` / `notification`）打开返回 id 或条目，关闭用
  `destroy(id 或条目)` / `destroy()`；单例族（`loading` / `fullscreen`）打开返回服务或组件，
  关闭用 `hide()` / `exit()`；一次性浮层族（`modal` / `modal_mask` / `drawer`）返回
  `OverlayHandle`，关闭后延迟自动销毁。
- **时长与关闭回调**：`message` / `notification` 的 `duration` 单位为**秒**，`0` 表示不自动
  关闭；`on_close` 在条目真正移除后回调一次。
- **归属**：条目服务（`message` / `notification` / `loading`）固定窗口级，不提供 `owner`；
  页面级浮层用 `owner=page`；可复用组件内部**禁止**取窗口级服务。
- **分工**：Message / Notification 是 service（队列 / 上限 / 自动关闭定时器）+ view
  （`append_item` / `add_item` 只做低层增删，不调度定时器）；直接用视图需自行管理关闭时机。
- **命令式浮层**统一返回 `OverlayHandle`：组件用 `handle.component`，关闭用 `handle.close()`
  或 `component.hide()`；`window.fullscreen.enter` 返回 `Fullscreen`（单实例复用，`exit()` 不销毁）。
- **per-window**：服务是窗口级 facade，不是全局单例；窗口销毁清理其定时器 / 视图 / 层条目。

## 参考

- [ADR 0004：浮层顺序权威、宿主与声明关系](adr/0004-overlay-order-authority.md)
- [ADR 0005：z 序 = 条目插入序 + 每条目视觉组](adr/0005-overlay-insertion-order.md)
- [GUIDE_event.md](GUIDE_event.md)（事件三阶段与局部坐标）
- [GUIDE_rendering.md](GUIDE_rendering.md)（DComp 分层与脏区）

## 命中与焦点协议（补充）

- **命中三态（按条目插入序反向）**：命中浮层组件 → 返回该组件；barrier 条目未命中 →
  `None`（不穿透）；其余未命中 → `BaseLayer`，再到 fallback。
- **焦点遮挡**：内容组件看所有可见 barrier 条目；条目内组件只看其上方条目的 barrier；
  `focus_trap` 条目（modal / loading / fullscreen 预设）把 Tab 限制在该条目及其上方条目内。
- **外点关闭**由宿主在目标解析前处理（`dismiss_on_outside_click`），**锚点（触发器）矩形内
  不算外部**，事件继续路由到触发器；是否消费该击由 `consume_outside_press` 决定（默认
  `False` 放行，barrier 条目仍按命中协议拦截下层）。
- **触发器守卫**：面板开关判定必须检查事件坐标是否落在触发器矩形内，否则首击会关闭面板、
  选完又被重开（历史 bug：RangePicker）。
- **面板事件守卫**：浮层事件沿 `logical_parent` 冒泡回声明者，父面板必须在处理前判
  `event.target is not self`，否则按自身局部坐标判 hover 为空、裁掉刚展开的子面板
  （历史 bug：ContextMenu 子菜单移入即消失）。

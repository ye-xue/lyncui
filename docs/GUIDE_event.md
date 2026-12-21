# 事件处理流程

Tiny GUI 采用 **Web 标准三阶段事件流**，与 DOM `addEventListener` 行为一致，提供捕获、目标、冒泡三个阶段的事件传播机制。

## 事件流三阶段

```
用户操作（鼠标点击/键盘输入等）
    ↓
Window.handle_event()
    ↓
find_component_at()  →  确定目标组件
    ↓
┌─────────────────────────────────────────────┐
│ ① 捕获阶段（Capturing）                      │
│    Window → ... → 父组件 → 目标组件           │
│    从外向内传播，祖先组件可拦截事件              │
│    触发 capture=True 注册的回调                │
├─────────────────────────────────────────────┤
│ ② 目标阶段（Target）                         │
│    目标组件                                   │
│    触发 on() 注册的回调                        │
├─────────────────────────────────────────────┤
│ ③ 冒泡阶段（Bubbling）                       │
│    目标父组件 → ... → Window                  │
│    从内向外传播，祖先组件可监听事件              │
│    触发 on() 注册的回调（与 Web 行为一致）       │
└─────────────────────────────────────────────┘
```

### 传播规则

- **捕获阶段**：事件沿目标组件的最外层祖先向目标组件向下传播，触发 `capture=True` 注册的回调
- **目标阶段**：事件到达目标组件，触发 `on()` 注册的回调
- **冒泡阶段**：事件从目标组件沿祖先链向上传播，**再次触发** `on()` 注册的回调
- 任何阶段调用 `event.stop_propagation()` 都会停止后续传播
- **Window 是传播边界**：`window.on(...)` 注册的监听器不被派发；窗口级事件使用构造回调
  （`on_resize` / `on_window_focus` / `on_drop_files` 等），或注册在覆盖全窗的根内容容器上

### event_phase 属性

事件对象提供 `event_phase` 属性，与 Web DOM 的 `event.eventPhase` 一致：

| 常量 | 值 | 含义 |
|------|---|------|
| `Event.CAPTURING_PHASE` | 1 | 捕获阶段 |
| `Event.AT_TARGET` | 2 | 目标阶段 |
| `Event.BUBBLING_PHASE` | 3 | 冒泡阶段 |

```python
def handler(event):
    if event.event_phase == Event.AT_TARGET:
        print("我是事件目标")
    elif event.event_phase == Event.BUBBLING_PHASE:
        print("事件冒泡到了我")
```

## API 参考

所有 `event_type` 参数均支持传入单个 `EventType` 或 `Sequence[EventType]`（list / tuple），便于批量注册同一回调到多个事件类型。

### `on(event_type, callback, capture=False)` — 统一事件监听

与 Web `addEventListener` 行为一致。默认注册的回调在**目标阶段和冒泡阶段**都会被调用；设置 `capture=True` 时，回调只在**捕获阶段**被调用。

```python
from tiny_gui.core.events import EventType

button = Button(text="点击我")

# 目标+冒泡阶段（默认）
button.on(EventType.MOUSE_DOWN, lambda e: print("按钮被按下"))

# 捕获阶段
container.on(EventType.MOUSE_DOWN, lambda e: e.stop_propagation(), capture=True)

# 批量注册
button.on([EventType.MOUSE_DOWN, EventType.MOUSE_UP], lambda e: print(f"事件: {e.type}"))
```

### `off(event_type, capture=False)`

移除事件监听器。同样支持传入事件序列批量移除。

```python
button.off(EventType.MOUSE_DOWN)
button.off([EventType.MOUSE_DOWN, EventType.MOUSE_UP])
container.off(EventType.MOUSE_DOWN, capture=True)
```

### `event.stop_propagation()`

停止事件传播。在捕获阶段调用会阻止事件到达目标组件；在目标阶段调用会阻止冒泡；在冒泡阶段调用会阻止继续向上传播。

### `event.prevent_default()`

阻止默认行为。标记事件已处理，但不影响传播。

## 实战示例

### 示例1：Spin 组件拦截子组件交互

Spin 组件在 spinning 时通过重写 `find_component_at`（hit-testing 层面）拦截子组件交互，与 CSS `pointer-events`、Flutter `AbsorbPointer` 做法一致：

```python
from tiny_gui.ui import Button
from tiny_gui.core.events import EventType
from tiny_gui.platform.window import CursorType

class Spin(Component):
    def __init__(self, child=None, spinning=False, **kwargs):
        super().__init__(**kwargs)
        self._child = child
        self._spinning = spinning

        self.on([EventType.MOUSE_ENTER, EventType.MOUSE_LEAVE],
                lambda e: self._handle_cursor(e))

    def find_component_at(self, x, y):
        if not self.visible or not self.contains_point(x, y):
            return None
        if self._spinning and self._child:
            return self
        if self._child:
            child_x = x - self._child.x
            child_y = y - self._child.y
            result = self._child.find_component_at(child_x, child_y)
            if result:
                return result
        return self

    def _handle_cursor(self, event):
        if event.type == EventType.MOUSE_LEAVE:
            self.set_cursor(CursorType.ARROW)
        elif self._loading:
            self.set_cursor(CursorType.WAIT)
```

### 示例2：事件委托 — 父容器监听子组件点击

```python
from tiny_gui.ui import Column, Button
from tiny_gui.core.events import EventType

toolbar = Column(children=[
    Button(text="新建", on_click=lambda e=None: None),
    Button(text="打开", on_click=lambda e=None: None),
    Button(text="保存", on_click=lambda e=None: None),
])

# on() 注册的回调在冒泡阶段也会触发，所以父容器可以监听到子组件的点击
toolbar.on(EventType.MOUSE_CLICK, lambda e: print(f"工具栏按钮被点击: {e.target}"))
```

### 示例3：全局快捷键拦截

Window 是传播边界，`window.on(...)` 不会被派发；全局快捷键使用 `Shortcuts` 组件
（注册 `KEY_DOWN` 拦截，聚焦组件存在时沿冒泡链命中，无聚焦组件时由树遍历命中）：

```python
from tiny_gui.ui import Actions, Shortcut, Shortcuts

Shortcuts(
    shortcuts={Shortcut(key="ctrl+s"): "save"},
    child=Actions(actions={"save": do_save}, child=MyPage()),
)
```

## 与 Web DOM 事件模型对比

| 概念 | Web DOM | Tiny GUI |
|------|---------|----------|
| 注册监听 | `addEventListener(type, fn)` | `on(type, fn)` |
| 注册捕获监听 | `addEventListener(type, fn, { capture: true })` | `on(type, fn, capture=True)` |
| 目标+冒泡都触发 | ✅ 默认行为 | ✅ 默认行为 |
| 停止传播 | `event.stopPropagation()` | `event.stop_propagation()` |
| 阻止默认 | `event.preventDefault()` | `event.prevent_default()` |
| 事件阶段 | `event.eventPhase` | `event.event_phase` |

**核心一致性**：`on()` 注册的回调在目标阶段和冒泡阶段都会被触发，与 Web `addEventListener` 的默认行为完全一致。

## 列表型组件的项身份与回调载荷

一个组件内画 N 个可点击项（菜单项 / 树节点 / 选择项 / 表格行）时，回调该给原生 `Event`
还是业务载荷？这不是风格问题，取决于**项身份能否从事件里读出来**。

### 为什么单体组件不能只给 Event

| 事实 | 后果 |
|:---|:---|
| 单体组件只有一个命中目标 | `event.target` 只能到组件本身，读不出是哪一行 |
| 激活时机 ≠ 输入事件时机 | `Menu` 在 `MOUSE_DOWN` 选中；`MOUSE_CLICK` 是 `MOUSE_UP` 后**另建**的事件对象 |
| 激活来源不止鼠标 | 键盘 `Enter`、外点协议只给坐标、程序化触发 —— 可能**根本没有**输入事件 |
| 组件级点击 ⊋ 项激活 | 点分割线 / 空白 / 子菜单标题有 `MOUSE_CLICK`，但没有任何项激活 |

所以项身份必须**显式携带**：要么项自己就是事件目标，要么放进一个专用载荷。

### 三种流派（跨框架对照）

| 流派 | 代表 | 项身份从哪来 | 前提 |
|:---|:---|:---|:---|
| **A. 每项一个事件目标** | DOM（`event.target.closest()`）、WPF / Avalonia（`e.Source`）、Swing / JavaFX（`getSource()`）、AppKit（`sender`）、Android（`MenuItem` 参数） | 事件本身 / 回调参数 | 一个项 = 一个对象或 widget |
| **B. 专用命令事件** | wxWidgets（`wx.EVT_MENU` → `wxCommandEvent.GetId()`）、Win32（`WM_COMMAND` 的 `LOWORD(wParam)`）、Swing `ActionEvent.getActionCommand()` | 写在**新建的命令事件**里 | 框架拥有事件类并允许合成（键盘加速器也合成同一个命令事件） |
| **C. 载荷字典 / 值，不给事件** | antd `onClick({key, keyPath, item, domEvent})`、GTK `GAction` 的 `GVariant` 参数、Qt `QAction.triggered`、Flutter `onSelected(value)`、tkinter 闭包、Dear ImGui 返回值 | 载荷本身 | 项是组件内部数据，没有独立身份 |

跨库的共识：**项身份从不搭在输入事件上**。B 族看似例外，但它挂的是**命令事件**（新造的
事件类）——因为激活可能来自键盘加速器或工具栏，压根没有鼠标事件可挂。

### 本项目约定（选型 C）

`Menu` / `ContextMenu` 是单体组件（自己绘制 N 行、自己做行命中测试、子菜单是浮层），
不具备 A 族前提，因此公开回调收业务载荷：

| 组件 | 回调 | 载荷 |
|:---|:---|:---|
| `Menu` | `on_select` / `on_deselect` / `on_click` / `on_title_click` | `info` 字典：`key` / `item` / `key_path` / `event` / `domEvent`（选中类另带 `selected_keys`） |
| `ContextMenu` | `on_select` / `on_title_click` | 同上；`on_title_click` 含级联层子菜单标题，只展开子菜单不关闭菜单 |
| `Dropdown` | `on_select` / `on_title_click` | `on_select` 收 `(key, MenuItem)`；`on_title_click` 载荷同 `Menu` 的 `info` 字典（含级联层子菜单标题） |
| `Tabs` | `on_change` | 激活 key（值） |
| 表单类 | `on_change` | 新值 |

判定标准见 AGENTS §22：**一个组件 = 一个交互目标** → 便捷事件回调收原生 `Event`；
**一个组件 = N 个逻辑项** → 业务回调收值或 `info`。

`info["event"]` 是**激活来源事件**，不保证存在：键盘 `Enter` 时是 `KeyInputEvent`，
外点协议路径下是 `None`。需要坐标时先判空，或改用下面的显式注册。

需要原生鼠标事件时显式注册（三阶段事件流不受影响）：

```python
from tiny_gui.core.events import EventType

menu.on(EventType.MOUSE_CLICK, lambda event: print(event.target, event.local_x, event.local_y))
```

> 注意这是**组件级点击**（含空白 / 分割线 / 子菜单标题），与「项激活」不是同一个事件集合。

### 反模式：把业务数据挂到共享 `Event` 对象上

`Event` 是可变类，技术上确实能挂字段，但会引入四个问题：

1. **阶段不一致**：事件在捕获阶段先经过祖先（`Window` / `OverlayHost`），目标组件只能在
   目标阶段写入，捕获监听器永远读到旧状态；
2. **跨层污染**：`Event` 是平台层「OS 消息 → 统一事件」的翻译产物（AGENTS §1），组件往里
   写业务数据属于反向依赖；
3. **共享歧义**：同一事件对象在整棵树里传递，多个组件各写各的载荷会互相覆盖；
4. **无事件可挂**：键盘激活 / 外点协议 / 程序化触发必须伪造带假坐标、假 target 的事件，
   比直接传载荷更糟。

需要「事件里也带项身份」时用**加法**而不是改签名：在激活点额外派发
`CustomEvent(name, data)`，让 `on()` 监听者参与捕获 / 冒泡 / `stop_propagation()`。
（`core/events.py` 已有 `CustomEvent` 定义，但**尚未接入派发路径**——落地前需先补合成事件的
分发入口。）

### 变更纪律

把一个组件的便捷回调（原生 `Event`）改成业务回调时，必须同时：

1. 在组件 docstring / `Args` 中写明载荷字段；
2. 在对应 `docs/MIGRATION_x.y.md` 中**分别写出「载荷变化」与「语义变化」**——触发时机与
   触发范围（项 vs 组件）通常一起变；
3. 保留原生事件入口（`component.on(EventType.X, cb)`），不允许出现「只拿得到载荷、
   拿不到坐标」的组件；
4. 同步测试中的载荷断言，并覆盖鼠标 / 键盘 / 外点三条激活路径。

## 注意事项

1. **MOUSE_ENTER / MOUSE_LEAVE 沿公共祖先链分发且不冒泡**：合成的悬停事件
   只执行捕获→目标阶段（对齐 DOM `mouseenter`/`mouseleave`）。鼠标从 A 移到 B 时，
   对"旧路径公共祖先之外"的组件（叶子优先）派发 LEAVE，对"新路径公共祖先之外"
   的组件（根优先）派发 ENTER。因此父容器在子组件之间移动时不会收到 LEAVE/ENTER
   回声，悬停状态不会抖动；只有真正进出其边界时才收到事件
2. **stop_propagation 是不可逆的**：一旦调用，事件不会继续传播到后续阶段
3. **捕获阶段优先级最高**：如果需要在事件到达目标之前拦截，必须使用 `capture=True`
4. **冒泡阶段不改变已处理的事件**：即使目标组件已处理事件，冒泡仍会继续，除非显式调用 `stop_propagation()`
5. **拦截子组件交互应使用 hit-testing（`find_component_at`）**：Loading 遮罩、Modal 蒙层、禁用区域等场景，应在 `find_component_at` 中返回自身，使事件根本不会到达子组件
6. **同一组件同一事件类型可注册多个监听器**：`on()` 按注册顺序追加，互不覆盖
   （与 DOM `addEventListener` 一致）；`off(type)` 移除全部，`off(type, callback)` 移除单个
7. **CLICK 仅在按下/释放命中同一目标时合成**：在 A 上按下拖到 B 上释放、
   或空白处按下后在按钮上释放，均不产生 CLICK；双击计数也按目标隔离
8. **鼠标捕获与平台层联动**：`focus_manager.request_mouse_capture()` 自动同步
   SetCapture，拖拽出窗口仍能收到 MOUSE_MOVE / MOUSE_UP；系统夺走捕获
   （如 Alt+Tab，WM_CAPTURECHANGED）时自动清理逻辑捕获状态
9. **键盘事件派发**：`KEY_DOWN` / `KEY_UP` / `MODIFIERS_CHANGED` 优先派发给聚焦组件
   （走捕获/目标/冒泡三阶段）；无聚焦组件时对整棵组件树做一次深度优先派发（命中即停）。
   键盘 / 鼠标事件的数据对象统一携带 ctrl / shift / alt 修饰键快照（`KeyEvent.repeat`
   标记自动重复）；需要单独监听修饰键状态变化时使用 `MODIFIERS_CHANGED`。窗口失焦时
   按 LIFO 为仍按下的键合成 `KEY_UP`（`is_synthetic=True`），随后派发修饰键复位的
   `MODIFIERS_CHANGED`，避免按键状态卡住
10. **文件拖拽悬停**：`DRAG_ENTER` / `DRAG_OVER` / `DRAG_LEAVE` 的载荷为 `DragEvent`
    （`files` + 客户区逻辑坐标）。组件通过 `on(EventType.DRAG_ENTER, ...)` 接收；
    子树未消费时回退窗口级回调 `on_drag_enter` / `on_drag_over` / `on_drag_leave`。
    组件级 `ENTER` / `LEAVE` 由 UI 层在悬停目标切换时合成，保证落区高亮不残留；
    落下仍使用 `DROP_FILES`

## 浮层：命中路径 vs 传播路径

浮层同时属于两棵树（ADR 0004）：

| 路径 | 依据 | 结果 |
|:---|:---|:---|
| **命中 / 布局 / 绘制 / 悬停** | `parent`（宿主层） | 按条目插入序自顶向下命中；barrier 条目未命中 → `None`（不穿透其下方条目与内容） |
| **捕获 / 目标 / 冒泡** | `logical_parent`（声明处） | 浮层内部事件可冒泡回声明它的页面；捕获同样从声明链根向下 |

```python
page.on(EventType.MOUSE_DOWN, lambda e: print("page 收到"))
page.add_child(Modal(title="提示", content="内容"))
modal.show()                  # parent = modal 层，logical_parent = page
# 点击 modal 面板内部 → target 在 modal 子树 → 冒泡经过 modal → page
```

**焦点与 Tab**：

- 内容区组件被可见 barrier 条目遮挡时，`FocusManager` 自动清除/拒绝焦点；
- 条目内组件只受其上方条目（插入序更大）的 barrier 影响；
- `focus_trap` 条目（默认 `modal` / `loading` / `fullscreen`）把 Tab / Shift+Tab
  限制在该条目及其上方条目内；
- 浮层出现、隐藏、重排后框架统一校正焦点、鼠标捕获与 hover 状态。

**局部坐标**：`event.local_x` / `event.local_y` 相对 `event.current_target`；
命中解析用窗口坐标（`event.mouse.x/y`），handler 内不要再手工换算。

## 相关文件

- `src/tiny_gui/ui/core.py` — Component 基类，`on()` API 定义
- `src/tiny_gui/ui/window/event_dispatcher.py` — 三阶段事件流与悬停追踪（`EventDispatcher`）
- `src/tiny_gui/ui/window/click_synthesizer.py` — CLICK / DOUBLE_CLICK / TRIPLE_CLICK 合成（`ClickSynthesizer`）
- `src/tiny_gui/ui/window/window.py` — Window 事件分发入口（`handle_event` / `_route_event`，分发委托给 EventDispatcher）
- `src/tiny_gui/core/events.py` — Event 基类，`event_phase` / `stop_propagation` / `prevent_default` 定义
- `src/tiny_gui/ui/navigation/menu.py` — Menu 项激活与 `info` 载荷（`_select_key` / `_item_info`），
  以及跳过基类 `on_click` 便捷注册的钩子（`_auto_register_convenience_callbacks`）
- `src/tiny_gui/ui/overlay/host.py` — 宿主命中 / barrier / 条目插入序 / 外点关闭

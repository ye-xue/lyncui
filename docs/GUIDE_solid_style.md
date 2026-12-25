# LyncUI Solid 风格使用指南

> 对齐 SolidJS 的响应式与组件范式：细粒度响应式、store、
> 控制流组件。常用且核心 API 入口：`from lyncui import ...`
> （具体组件按层级从 `lyncui.ui` 导入）。
>
> 快速映射表见 [CHEATSHEET_solid.md](CHEATSHEET_solid.md)；
> 响应式原语深入教程见 [GUIDE_reactive.md](GUIDE_reactive.md)。

## 📋 目录

- [设计理念](#设计理念)
- [快速开始](#快速开始)
- [响应式原语](#响应式原语)
- [createSelector 选择器](#createselector-选择器)
- [Context 跨层级注入](#context-跨层级注入)
- [createStore 细粒度状态](#createstore-细粒度状态)
- [ErrorBoundary 错误边界](#errorboundary-错误边界)
- [控制流对照](#控制流对照)
- [与 SolidJS 的差异](#与-solidjs-的差异)
- [常见陷阱](#常见陷阱)

---

## 设计理念

| SolidJS 概念 | lyncui 实现 |
|:---|:---|
| `createSignal` | `create_signal` → `(getter, setter)` |
| `createMemo` | `create_memo`（懒加载 + 缓存 + 链式依赖） |
| `createEffect` / `createRoot` / `onCleanup` | `create_effect` / `create_root` / `on_cleanup` |
| `createStore` | `create_store` → `(store, set_store)`（路径级订阅 Proxy） |
| `createSelector` | `create_selector`（key 化选择，列表选中态 O(1) 更新） |
| `createContext` / `useContext` / `<Ctx.Provider>` | `create_context` / `use_context` / `Provider` |
| `<For>` / `<Index>` / `<Show>` / `<Switch>` | `For` / `Index` / `Show` / `Switch`+`Match` |
| `<ErrorBoundary>` | `ErrorBoundary`（声明式浮层用 `Overlay`） |
| JSX 声明树 | Python 构造树（组件实例即模板） |
| DOM 事件 `onClick={}` | 构造参数 `on_click=` + `Component.on()` 方法（见 [差异](#与-solidjs-的差异)） |

**核心原则**

1. **细粒度更新**：状态变化只通知读到该路径的订阅者，不重建整棵树。
2. **组件树只构造一次**：构造器 / `on_mount` 只执行一次，数据变化经响应式属性绑定传播，
   不重建树。
3. **不留兼容层**：旧 API 已直接改名（`create_computed` → `create_memo`、
   `ForEach` → `For`、旧 `Match(cases=[...])` → `Switch` + `Match`）。

---

## 快速开始

```python
from lyncui import Button, Row, Text, create_memo, create_signal, render


class Counter(Row):
    """组合组件：子类化现有 widget（标准复用方式），构造器只执行一次"""

    def __init__(self, label="计数", initial=0, **kwargs):
        count, set_count = create_signal(initial)
        super().__init__(
            children=[
                Text(text=create_memo(lambda: f"{label}: {count()}")),
                Button(text="+1", on_click=lambda e=None: set_count.update(lambda c: c + 1)),
            ],
            **kwargs,
        )


if __name__ == "__main__":
    render(lambda: Counter(label="计数", initial=5), title="Counter", width=480, height=200)
```

`render(root, **window_kwargs)` 是便利层：创建 `Window` → 调用 root 工厂（或使用传入的
组件实例）→ `window.run()` → 返回退出码。

> 顶层 `lyncui` 导出常用且核心的 API（响应式原语 / store /
> 控制流 + 常用组件 + `render()`）；完整组件库从 `lyncui.ui` 按层级导入。
> 表单开关 Switch 与控制流 Switch 重名：顶层 `lyncui.Switch` 是**表单开关**；
> 控制流 `Switch` / `Match` 成对从 `lyncui.ui.control_flow` 导入。

---

## 响应式原语

```python
from lyncui import (
    create_signal, create_memo, create_effect, create_root, on_cleanup,
    on, batch, untrack,
)

count, set_count = create_signal(0)
double = create_memo(lambda: count() * 2)

# setter 直接赋值；显式 .update(fn) 做基于旧值的更新（不误调用可调用值）
set_count(5)
set_count.update(lambda c: c + 1)

# effect：立即执行一次，依赖变化时重跑；返回清理函数
dispose = create_effect(lambda: print(count()))
dispose()

# create_root：脱离组件树的生命周期入口；on_cleanup 注册清理
def setup():
    create_effect(lambda: print("listening", count()))
    on_cleanup(lambda: print("cleaned"))
dispose_root = create_root(setup)
dispose_root()

# batch：多次写入合并通知；untrack：读取不建立依赖
with batch():
    set_count(1)
    set_count(2)
```

要点：

- 组件属性直接接收 getter（`Text(text=double)`），框架自动订阅；组件内部零感知。
- 普通 `lambda` 不是响应式值（`is_reactive` 为 False），会按静态值存储。
- 响应式系统主线程独占（读/写路径均断言）；后台线程通过 `run_in_background` 回主线程。

---

## createSelector 选择器

列表选中态的 O(1) 更新原语：N 个条目各自订阅自己的选中态，切换选中项时
只有「旧选中」与「新选中」两处重跑，与列表长度无关。

```python
from lyncui import create_selector, create_signal

selected_id, set_selected_id = create_signal(1)
is_selected = create_selector(selected_id)          # 条目本身即 key

# 或从条目提取 key（必须可哈希）
is_selected = create_selector(selected_id, key_of=lambda item: item["id"])

# 行内读取：只有选中态翻转的行重跑
Text(text=create_memo(lambda: "✓" if is_selected(item_id) else ""))
```

要点：

- `source` 直接产出 key；值为 `None` 表示「未选中任何 key」（此时所有读取为 False）。
- 与 Solid 的差异（有意偏差）：`key_of` 是 **key 提取器**（`item -> hashable key`），
  而非 `(key, item) -> boolean` 比较器；与 Python dict 语义一致。
- 首次读取某 key 时惰性创建该 key 的布尔节点；未读取过的 key 零开销。
- 在组件 setup / `create_root` 内创建时随 owner 自动清理；否则用 `selector.dispose()`。
- key 必须可哈希，否则抛 `TypeError`。

---

## 组合与复用（类组件）

widget（Button/Text/Row 等 60+ 内建组件）保持**类实现**，等价于 Solid 的内建 HTML
元素；组合与复用的标准答案是**子类化现有 widget**——构造器只执行一次（setup），
数据变化经响应式属性绑定传播，子树不重建。

```python
from lyncui import Column, Text


class Card(Column):
    """组合组件：子类化现有 widget，构造器只执行一次"""

    def __init__(self, title, **kwargs):
        super().__init__(
            children=[
                Text(text=title, bold=True),
                Text(text="内容", type="info"),
            ],
            spacing=8,
            padding=12,
            **kwargs,
        )


Card(title="标题")
```

要点：

- 响应式值（Signal/Memo getter）直接传给子组件属性，自动订阅：
  `Text(text=create_memo(lambda: ...))`；普通 `lambda` 不是响应式值。
- 需要 context 时在 `on_mount`（setup 阶段）内用 `use_context` 捕获，再把结果
  memo 绑定到属性或据此构造子树（见 [Context 跨层级注入](#context-跨层级注入)）。
- 条件分支交给 `Show` / `Switch`，列表交给 `For`——不要依赖构造器 / `on_mount`
  重跑（见 [常见陷阱](#常见陷阱)）。
- 继承的效果组件（`Opacity` / `Transform` / `ClipRect` 等）与布局组件同样可包装子树。

---

## Context 跨层级注入

`create_context` / `use_context` / `Provider` 提供 Solid 风格的依赖注入，
避免主题、i18n、服务句柄等逐层透传构造参数。

```python
from lyncui import (
    Column, Provider, Text, create_context, create_memo, create_store, use_context,
)

ThemeContext = create_context("light", name="Theme")
LangContext = create_context("zh", name="Lang")


class Header(Text):
    """on_mount（setup 阶段）捕获注入值，memo 绑定到自身 text 属性"""

    def __init__(self, **kwargs):
        super().__init__(text="", **kwargs)
        self._theme = None
        self._lang = None

    def on_mount(self):
        self._theme = use_context(ThemeContext)   # store 代理：字段级响应
        self._lang = use_context(LangContext)     # 普通值：setup 快照
        self.text = create_memo(lambda: f"{self._theme['name']} / {self._lang}")


# 提供：value 可为普通值、store、或含 getter 的容器
theme_store, set_theme_store = create_store({"name": "light"})

root = Provider(
    context=ThemeContext,
    value=theme_store,
    child=lambda: Column(children=[Header(), ...]),
)
```

要点：

- **调用契约**：`use_context` 只在 setup 阶段调用——类组件 `on_mount` 内、
  控制流 builder 内。返回值一次性捕获；在 render / 事件回调等
  作用域之外调用返回 `default`（显式契约，不做隐式回退）。
- **响应式值**：`value` 传 getter 会被属性绑定解析为当时的纯值，已捕获的消费方
  不会自动更新。需要细粒度响应时把 store / 含 getter 的容器放进值里
  （对齐 Solid 习惯用法）：`value=theme_store` 或 `value={"sig": getter}`，
  消费侧在 memo 中读取。
- **嵌套**：沿作用域链查找**最近** Provider，内层覆盖外层。
- `Provider` 是控制流组件（单 child builder、布局透传）；`value` 变化会同步到
  作用域节点，对**后续**读取（晚到重建等）生效。
- 晚到重建（Show 的 when 翻转、Switch 分支切换、
  For 数据刷新）仍在正确的 context 作用域内构建与挂载。

---

## createStore 细粒度状态

### 基本用法

```python
from lyncui import create_store, produce, reconcile, unwrap

todos, set_todos = create_store([
    {"id": 1, "text": "学习", "done": False},
])

todos[0]["done"] = True                  # 就地字段更新（只通知订阅该路径的读者）
todos.append({"id": 2, "text": "编码", "done": False})
todos.remove({"id": 1, "text": "学习", "done": True})
```

- `store` 是 Proxy：dict 支持 `store.key` / `store[key]`，list 支持索引与
  `append` / `insert` / `remove` / `pop` / `del`。
- 读取自动建立**路径级订阅**：改 `a.b.c` 不会触发只订阅 `a.b.d` 的 effect。
- 嵌套容器懒包装且缓存 wrapper：`store["todos"][0] is store["todos"][0]`。
- 整体替换（`store[0] = {...}`）产生新的子代理身份；字段突变保持身份。
- `is_reactive(store)` 为 False；`Text(text=store.x)` 是构造时快照。

### set_store 家族

```python
set_todos(0, "done", True)                    # 路径 set
set_todos(0, {"text": "新文本"})               # 浅合并写（逐 key 通知）
set_todos(produce(lambda draft: draft.append({"id": 3, "text": "测试"})))  # draft 批量突变
set_todos(reconcile([{"id": 3, "text": "测试"}]))  # 引用保留式整体替换（按 id 对齐）
raw = unwrap(todos)                            # 原始数据引用（序列化/调试）
```

### 与 For 集成（推荐绑定模式）

```python
todos, set_todos = create_store([{"id": 1, "text": "学习", "done": False}])

Column(children=[
    For(
        each=todos,
        key=lambda item: item["id"],
        builder=lambda item: Row(children=[
            Text(text=create_memo(lambda: f"{'✓' if item['done'] else '○'} {item['text']}")),
            Button(text="切换", on_click=lambda e=None: item.__setitem__("done", not item["done"])),
        ]),
    ),
    Text(text=create_memo(lambda: f"共 {len(todos)} 项")),
])
```

- 结构变化（append/remove/移动）自动增删子组件；字段突变**不重建行**。
- 行内字段级更新由 builder 内的 memo 模式承担（`create_memo(lambda: item["text"])`），
  这是推荐的 D5 绑定模式：不引入 `store.ref()` 之类的新概念。
- `key` 对齐的移动复用行；整体替换 item 只重建该行。

---

## ErrorBoundary 错误边界

### 用法

```python
from lyncui import ErrorBoundary

boundary = ErrorBoundary(
    fallback=lambda e: Text(text=f"出错：{e}", type="error"),
    child=lambda: TodoList(),
)

boundary.error()   # 异常信号 getter
boundary.reset()   # 清除错误并重建 child
```

捕获范围：子树内 effect 异常（owner 链 error_handler 路由）+ 控制流/builder 构造异常；
**不捕获**用户事件回调（`on_click` 等）中的异常。

---

## 控制流对照

| SolidJS | lyncui | 语义 |
|:---|:---|:---|
| `<For each={list}>` | `For(each=..., builder=lambda item: ...)` | keyed 复用（key + item 身份）；支持 `(item, index)` |
| `<Index each={list}>` | `Index(each=..., builder=lambda item, i: ...)` | 按**索引**复用；`item` 为每索引信号 getter，移动不重建行 |
| `<Show when={} fallback={}>` | `Show(when=..., builder=..., fallback=...)` | 条件渲染；`keyed=True` 时 builder 接收 when 当前值 |
| `<Switch><Match when={}>` | `Switch(cases=[Match(when=..., builder=...)])` | 多分支；`when=None` 为 else；支持 `fallback` 兜底 |
| `<Overlay>` | `Overlay(child=..., layer="modal")` | 挂载到命名层（语义层级） |
| `<ErrorBoundary fallback={}>` | `ErrorBoundary(child=..., fallback=lambda e: ...)` | 错误边界，`reset()` 恢复 |

```python
from lyncui import For, Index, Overlay, Show
from lyncui.ui import Modal  # 具体组件按层级导入
from lyncui.ui.control_flow import Match, Switch  # 顶层 Switch 是表单开关

# For：keyed 复用
For(each=todos, key=lambda t: t["id"], builder=lambda t: Text(text=t["text"]))

# Index：按索引复用（item 为响应式 getter，可直接绑定）
Index(each=values, builder=lambda item, i: Text(text=item))

# Show：fallback + keyed 传值
Show(when=user, keyed=True, builder=lambda u: Text(text=u["name"]), fallback=lambda: Text(text="未登录"))

# Switch + Match
Switch(
    cases=[
        Match(when=is_loading, builder=lambda: Text(text="加载中...")),
        Match(when=None, builder=lambda: Text(text="内容")),
    ],
    fallback=lambda: Text(text="兜底"),
)

# Overlay：渲染进浮层命名层
Overlay(child=Modal(title="浮层"), layer="modal")
```

> 控制流组件采用 builder 模式：传**构造函数**（thunk）而非预构造实例；仅命中分支
> 的 builder 被调用，未命中分支零实例化。

---

## 与 SolidJS 的差异

| 差异点 | 说明 |
|:---|:---|
| **setter 更新函数** | Python setter 必须允许存可调用值本身，因此基于旧值的更新用显式 `set_count.update(fn)`（Solid 为 `setCount(fn)`） |
| **`on` 双语义** | 模块级 `on(deps, fn)`（响应式依赖包装，收窄依赖 + 新旧值）与 `Component.on(event_type, cb)`（DOM 事件注册）**共存**：一个是模块函数、一个是组件方法。事件注册请用构造参数 `on_click=` 或 `Component.on()`；响应式监听用 `on()` |
| **无 JSX** | Python 构造树即模板（`Row(children=[...])`）；无需编译器 |
| **无 SSR / hydration** | 桌面原生渲染，不做服务端渲染 |
| **Store 代理** | 基于 Python `__getattr__` / `__getitem__` 实现；`store.keys` 等方法名会优先解析为方法（避免用同名 key） |
| **Switch 重名** | 表单开关 `Switch` 在 `lyncui.ui`；控制流 `Switch` / `Match` 成对从 `lyncui.ui.control_flow` 导入 |
| **effect 上下文** | `create_effect`/`create_memo`/`create_root`/`on_cleanup` 与组件生命周期 owner 集成；`detached=True` 供框架内部使用 |
| **Context 查找机制** | 基于「挂载遍历 + builder 执行期的作用域链」，而非 Solid 的 owner 链（本框架 owner 树不镜像组件树）；`use_context` 只在 setup 阶段有效 |
| **Selector key 提取** | `create_selector(source, key_of=item -> key)`：key 提取器 + 可哈希要求（Solid 为比较器 + `===` 语义） |

---

## 常见陷阱

1. **普通 lambda 不是响应式值**
   `Text(text=lambda: count())` 会把函数对象当静态文本；请用
   `create_memo(lambda: ...)` 或传 signal getter。

2. **忘记调用 getter**
   `Text(text=create_memo(...))` 传 getter 本身（自动订阅）；
   在 memo 内读取信号要调用 getter（`count()`），不要缓存到局部变量再比较。

3. **构造器 / `on_mount` 里做"每次渲染"的工作**
   构造器与 `on_mount` 只执行一次；条件分支应交给 `Show` / `Switch`，列表交给
   `For`，不要依赖它们重跑。

4. **store 快照读**
   `Text(text=store.count)` 是构造时快照；响应式展示用
   `Text(text=create_memo(lambda: store.count))`。

5. **在 builder 里做副作用 / 读信号**
   控制流 builder 在 untrack 中执行，读取信号不会订阅（构造结果是静态快照）；
   需要持续更新时把 getter 传给子组件属性。

6. **on_cleanup 无 owner**
   在 `create_effect` / `create_memo` / `create_root` / 组件 `on_mount` 之外调用
   会抛 `RuntimeError`（显式失败优于静默泄漏）。

7. **use_context 在 setup 之外调用**
   在 render / 事件回调里调用 `use_context` 会拿到 `default`——作用域只在
   挂载遍历与 builder 执行期间存在。请在 `on_mount` / builder 内读取并保存。

8. **Provider 传纯值后期望实时刷新**
   `use_context` 返回的是读取瞬间的值；值变化只对后续读取生效。需要实时更新时
   把 store / signal getter 放进 value，消费侧在 memo 中读取。

---

## 参考示例

| 主题 | 示例 |
|:---|:---|
| store 全特性 Todo（路径 setter / produce / reconcile / unwrap） | `examples/core/demo_store.py` |
| Context 注入 + createSelector | `examples/core/demo_context.py` |
| 控制流（Show/Switch+Match/For/Index） | `examples/control_flow/` |
| 响应式原语深入 | `docs/GUIDE_reactive.md` |

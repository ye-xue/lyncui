# LyncUI 控制流组件使用指南

## 📋 目录

- [设计理念](#设计理念)
- [快速开始](#快速开始)
- [Show 组件](#show-组件)
- [Switch + Match 组件](#switch--match-组件)
- [For 组件](#for-组件)
- [最佳实践](#最佳实践)
- [常见问题](#常见问题)

---

## 🎯 设计理念

LyncUI 的控制流组件采用**直接实例化 + builder 模式**的设计。

### 使用方式

```python
# ✅ 推荐：直接实例化，builder 是"构造函数"而非预构造实例
Show(when=show_flag, builder=lambda: Text(text="内容"))
For(each=todos, builder=lambda item: Text(text=item))
Switch(cases=[Match(when=cond, builder=lambda: Text(text="A"))])
```

**原因：**

1. **内部管理响应式**：控制流组件通过 `_wrap_property_setter` 自动绑定 Signal/Memo
2. **参数直接接受响应式值**：`when`、`each` 直接传 Signal getter，组件属性走基类自动绑定管道
3. **builder 惰性构造**：仅命中/显示时才调用 builder，未命中分支不产生任何实例与副作用
4. **动态子组件管理**：组件自己负责添加/移除子组件，不依赖外部更新机制

---

## 🚀 快速开始

### 导入组件

```python
from lyncui.ui import Show, For
from lyncui.ui.control_flow import Switch, Match  # 控制流 Switch/Match 在子包中
from lyncui.core import create_signal
```

> ⚠️ `lyncui.ui` 顶层的 `Switch` 是**表单开关**组件。控制流 Switch 与表单开关重名，
> 且 `Match` 仅配合 `Switch` 使用：两者统一从 `lyncui.ui.control_flow` 成对导入。

### 基本用法

```python
show_details, set_show = create_signal(False)

window = Window(
    title="示例",
    width=400,
    height=300,
    children=[
        Column(
            children=[
                Show(
                    when=show_details,             # 直接传 Signal getter
                    builder=lambda: Text(text="详情"),
                ),
                Button(
                    text="切换",
                    on_click=lambda e=None: set_show(not show_details()),
                ),
            ]
        )
    ],
)
```

---

## 🎭 Show 组件

条件渲染组件，类似 Vue 的 `v-if` / SolidJS 的 `<Show>`。

### API

```python
Show(
    when: bool | Callable[[], Any] = True,
    builder: Callable[[], Component] = None,     # 条件为真时的构造函数
    fallback: Callable[[], Component] = None,    # 条件为假时的占位构造函数
    keyed: bool = False,                          # True 时 builder 接收 when 当前值
    key=None,
)
```

### 基本示例

```python
from lyncui.ui import Show, Text, Button
from lyncui.core import create_signal

is_logged_in, set_login = create_signal(False)

Show(
    when=is_logged_in,
    builder=lambda: Text(text="欢迎回来！"),
    fallback=lambda: Text(text="请先登录"),
)
```

- `when=True` → 调用 `builder` 显示主内容
- `when=False` → 有 `fallback` 时显示占位；无 `fallback` 时整体隐藏（不占布局空间）
- 条件翻转时旧分支子组件自动销毁、新分支重新构建

### keyed Show（builder 接收当前值）

`keyed=True` 对齐 SolidJS keyed Show：builder 接收 `when` 的**当前值**，
且值变化（即使仍为真值）也会重建：

```python
user, set_user = create_signal({"name": "Alice"})

Show(
    when=user,
    keyed=True,
    builder=lambda u: Text(text=f"你好，{u['name']}"),
)

set_user({"name": "Bob"})  # 重建并显示 "你好，Bob"
```

`keyed=False`（默认）只关心真假翻转：`1 → 2` 不重建，`1 → 0` 销毁、
`0 → 3` 重建。builder 无参调用。

### 分支内数据响应

builder 内直接读取的信号不会建立依赖（构造结果是该次分支的静态快照）。
若分支内容需要随数据持续更新，把 getter 传给子组件属性：

```python
count, set_count = create_signal(0)

Show(
    when=flag,
    builder=lambda: Text(text=create_memo(lambda: f"count={count()}")),  # ✅ 持续更新
    # builder=lambda: Text(text=f"count={count()}")                     # ❌ 仅构造时快照
)
```

### 多个子组件

Show 只返回**单个 Component**（控制流组件不承担布局职责）。
需要多子组件时用 Column/Row 包裹：

```python
Show(
    when=show_details,
    builder=lambda: Column(
        children=[
            Text(text="第一条"),
            Text(text="第二条"),
        ],
        spacing=5,
    ),
)
```

---

## 🔀 Switch + Match 组件

多分支条件渲染，类似 Vue 的 `v-if/v-elif/v-else` / SolidJS 的 `<Switch>` + `<Match>`。

### API

```python
Switch(
    cases: List[Match],                    # 按顺序评估，第一个命中生效
    fallback: Callable[[], Component] = None,  # 全部未命中时的兜底（默认不显示）
    key=None,
)

Match(
    when: bool | Callable[[], Any] | None = None,  # None = else 分支
    builder: Callable[[], Component] = None,
)
```

### 示例

```python
from lyncui.ui.control_flow import Switch, Match
from lyncui.core import create_memo, create_signal

status, set_status = create_signal("loading")
is_loading = create_memo(lambda: status() == "loading")
is_success = create_memo(lambda: status() == "success")
is_error = create_memo(lambda: status() == "error")

Switch(
    cases=[
        Match(when=is_loading, builder=lambda: Text(text="加载中...")),
        Match(when=is_success, builder=lambda: Text(text="加载成功")),
        Match(when=is_error, builder=lambda: Text(text="加载失败")),
        Match(when=None, builder=lambda: Text(text="未知状态")),  # else 分支
    ],
    fallback=lambda: Text(text="无匹配"),  # 可选：连 else 都没有时的兜底
)
```

### 语义细节

- 仅**命中分支**的 builder 被调用；未命中分支不构造实例
- **分支重建判据**：命中分支的索引变化才销毁重建；同一分支内条件值变化
  （两个 truthy 值之间切换）保留现有子组件（对齐 Solid 非 keyed 语义）
- `Match.builder` 返回 `None` 视为**放弃该分支**，继续尝试后续分支
- `Match.when=None` 是 else 分支（恒为真，通常放最后）
- builder 在 untrack 中执行：builder 内读取的信号不建立依赖、不触发重建
- `cases` 必须是 `Match` 描述符列表；旧元组形态 `(cond, builder)` 会抛 `TypeError`

### 运行期替换条件

`cases` / `fallback` 是 property，运行期赋值立即重建订阅与分支：

```python
switch.cases = [
    Match(when=is_a, builder=lambda: Text(text="A")),
    Match(when=is_b, builder=lambda: Text(text="B")),
]
```

---

## 📋 For 组件

列表渲染组件，类似 Vue 的 `v-for` / SolidJS 的 `<For>`。

### API

```python
For(
    each: List | Callable[[], List],          # 列表数据源（列表或 Signal/Memo getter）
    builder: Callable[[Any, int], Component], # 渲染函数：item（可选第二参数 index）→ 组件
    key: Callable[[Any], Any] = None,          # 可选，key 生成函数，用于复用优化
)
```

### 数据源

| 数据源 | 说明 |
|:---|:---|
| 普通列表 | `each=["A", "B"]`，静态渲染 |
| **Signal getter（推荐）** | `each=todos`（`create_signal` 返回的 getter），通过 setter 构造新列表触发更新 |

### 示例

```python
from lyncui.ui import For, Text, Button
from lyncui.core import create_signal

todos, set_todos = create_signal([
    {"id": 1, "text": "学习", "done": False},
    {"id": 2, "text": "编码", "done": True},
])

For(
    each=todos,  # 直接绑定 Signal getter
    key=lambda item: item['id'],
    builder=lambda item, index: Text(
        text=f"{index + 1}. {'✓' if item['done'] else '○'} {item['text']}"
    ),
)
```

builder 的 arity 自动探测：`(item)` 与 `(item, index)` 两种签名都支持
（按 `inspect.signature` 参数个数判断）。

### 动态更新（通过 setter 构造新列表）

```python
# 追加
set_todos(todos() + [{"id": 3, "text": "测试", "done": False}])

# 移除
set_todos([t for t in todos() if t is not todo])

# 单项更新
set_todos([t if t is not todo else {**todo, "done": True} for t in todos()])

# 清空
set_todos([])
# For 会自动更新 UI
```

> 若使用 Signal 数据源，则需不可变更新（构造新列表后 `set_items(...)`）。

### 空状态占位（使用 Show 组件）

For 只负责列表渲染，空列表占位推荐用 Show 组件控制：

```python
from lyncui.ui import Show
from lyncui.core import create_memo

is_empty = create_memo(lambda: len(todos) == 0)

Column(
    children=[
        For(
            each=todos,
            builder=lambda item: Text(text=item['text']),
        ),
        Show(
            when=is_empty,
            builder=lambda: Text(text="暂无数据", type="info"),
        ),
    ]
)
```

列表为空时 Show 显示占位组件，非空时自动隐藏。

### key 与复用

`key` 函数帮助 For 识别列表项（类似 Vue 的 `:key`）：

- key 相同、item 引用未变且 index 未变 → 复用子组件，保留状态
- key 相同但 item 是新对象（数据已更新）→ 重新调用 builder 替换该项
- builder 使用 index 且列表移动导致 index 变化 → 重建该项，保证序号正确
- key 新增/移除 → 创建/卸载子组件
- 重复 key → 第 2 次及之后的项按新增处理并记录 warning（每项独立槽位）

---

## 💡 最佳实践

### 1. 直接实例化控制流组件

```python
# ✅ 推荐：直接实例化
Show(when=show_flag, builder=lambda: Text(text="内容"))
For(each=todos, builder=lambda item: Text(text=item))
```

### 2. 嵌套控制流

```python
# 可以嵌套使用
Show(
    when=show_flag,
    builder=lambda: For(
        each=todos,
        builder=lambda item: Text(text=item)
    )
)
```

### 3. 配合 create_memo 使用

```python
from lyncui.core import create_memo

# 计算过滤后的列表
filtered_items = create_memo(lambda: [
    item for item in items() if item['visible']
])

For(
    each=filtered_items,
    builder=lambda item: Text(text=item['name'])
)
```

### 4. 避免在 builder 中执行副作用

```python
# ❌ 错误
For(
    each=items,
    builder=lambda item: Text(text=process(item))  # 可能有副作用
)

# ✅ 正确
processed_items = create_memo(lambda: [
    process(item) for item in items()
])

For(
    each=processed_items,
    builder=lambda item: Text(text=item)
)
```

### 5. 组件复用注意事项

For 根据 `key` + 引用相等性决定复用或重建子组件。列表项更新时：

```python
# ✅ 推荐：更新 item 时返回新对象（不可变更新），For 自动重渲染该项
todos[todos.index(todo)] = {**todo, "done": True}

# ⚠️ 注意：不要复用同一个组件实例
shared_component = Text(text="共享")
For(
    each=items,
    builder=lambda item: shared_component  # 所有项共享同一实例，可能有问题
)
```

### 6. 使用 index 时的注意事项

```python
# ✅ 显示序号、交替背景色等场景
For(
    each=items,
    builder=lambda item, index: Text(text=f"{index + 1}. {item}")
)
```

注意：`on_click` 等闭包中若捕获 `index`，删除中间项后索引会漂移。推荐用 item 引用定位（如 `lambda: todos.remove(item)`），或通过 `key` 函数保持稳定。For 会在列表移动时自动重建依赖 index 的项，保证序号渲染正确。

---

## ⚠️ 常见问题

### Q: 为什么 `render` 参数改名成了 `builder`？

A: 组件的 `render(context)` 是框架渲染方法（绘制入口），旧参数名 `render` 与其同名冲突，导致该 property 失效（运行时修改不生效）。`builder` 与 Show/Switch 组件统一，语义为"构造子组件"（Flutter `ListView.builder` 风格）。

### Q: Show 的分支内容为什么不随信号自动更新？

A: builder 在 untrack 上下文中执行，构造结果是该次分支的静态快照（防止 builder 内的读取触发无谓重建）。需要持续更新的内容，请把 Signal/Memo getter 传给子组件属性，或使用 `keyed=True` 让 when 值变化时重建。

### Q: 控制流的 Switch 和表单开关 Switch 重名怎么办？

A: 从 `lyncui.ui.control_flow` 导入控制流版本：

```python
from lyncui.ui.control_flow import Switch, Match   # 控制流
from lyncui.ui import Switch                        # 表单开关（toggle）
```

控制流 `Switch` / `Match` 不进入顶层（`Match` 单独无用途），请从 `lyncui.ui.control_flow` 成对导入。

### Q: 性能如何？

A: 控制流组件基于响应式系统细粒度更新，For 通过 key + 引用相等性复用子组件，仅重建变化项；Show/Switch 仅监听条件信号，同分支内条件值变化不重建。分支 builder 惰性调用，未命中分支零实例化。

### Q: 为什么 Match 内部没有 `Switch` 组件自动注册浮层？

A: `Switch` 是纯控制流组件，不承担布局与浮层职责；直接透传父约束给子组件。若需分支内多个子组件，请在 builder 内用 Column/Row 包裹。

---

## 📚 总结

LyncUI 的控制流组件提供了声明式的条件渲染和列表渲染能力：

- **Show** - 条件渲染（支持 `fallback` 占位与 `keyed` 传值）
- **Switch + Match** - 多分支条件（`Match(when=None)` 为 else，支持 `fallback` 兜底）
- **For** - 列表渲染（配合 `create_signal(list)` 通过 setter 构造新列表触发更新）

它们通过响应式系统自动追踪数据变化，无需手动调用 setState 或重建组件树。

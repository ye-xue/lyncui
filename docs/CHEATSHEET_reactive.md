# 响应式系统速查表

> 完整教程见 [GUIDE_reactive.md](GUIDE_reactive.md)。本表仅列出常用 API 与模式。

## 📋 快速参考

### 三个核心原语

```python
from lyncui.core import create_signal, create_memo, create_effect

# 1. signal — 独立状态（SolidJS 风格，返回 getter/setter 元组）
count, set_count = create_signal(0)

# 2. memo — 派生状态（自动追踪依赖，懒加载 + 缓存）
double = create_memo(lambda: count() * 2)

# 3. effect — 副作用（依赖变化时自动重跑，返回 cleanup 函数）
cleanup = create_effect(lambda: print(f"count={count()}"))
cleanup()  # 停止监听
```

### on — 指定依赖的监听（watch 语义）

```python
from lyncui.core import create_effect, on

count, set_count = create_signal(0)

# 惰性监听（≈ Vue watch 默认）：首轮只记录，变化时触发
create_effect(on(count, lambda v, prev, pv: print(prev, "->", v), defer=True))

# 多源：任一变化触发，input / prev_input 为列表
create_effect(on([a, b], lambda vals, prevs, pv: print(vals)))
```

| 参数 | 含义 |
|------|------|
| `input` | 本次源值（多源为列表） |
| `prev_input` | 上次源值（首轮 `None`；defer 首跳后为创建时初始值） |
| `prev_value` | 上次 `fn` 的返回值（首轮 `None`） |

### 响应式列表

```python
from lyncui.core import create_signal

todos, set_todos = create_signal([{"id": 1, "text": "学习", "done": False}])

# ✅ 通过 setter 构造新列表触发更新
set_todos(todos() + [{"id": 2, "text": "编码", "done": False}])           # 追加
set_todos([t for t in todos() if t is not item])                          # 移除
set_todos([t if t is not item else {**item, "done": True} for t in todos()])  # 单项更新
set_todos([])                                                             # 清空

# ✅ 直接作为 For(each=todos) / 组件属性绑定
For(each=todos, builder=lambda item: Text(text=item["text"]))
```

### 访问与修改

| 操作 | signal | memo | effect |
|------|--------|----------|--------|
| 读值 | `count()` | `double()` | — |
| 写值 | `set_count(10)` / `set_count.update(...)` | 只读 | — |
| 立即执行 | — | 懒（首次访问才计算） | 是（创建即执行一次） |
| 清理 | — | 自动随依赖 | 调用返回的 `cleanup()` |

---

## 🧩 绑定到组件属性（最常用）

**核心原则：把 signal/memo 的 getter 直接赋给组件 property，框架自动创建订阅。** 组件内部零感知（AGENTS.md §4）。

```python
from lyncui.core import create_memo, create_signal
from lyncui.ui import Button, Column, Text

count, set_count = create_signal(0)
label = create_memo(lambda: f"计数：{count()}")   # 派生展示用 memo

# ✅ getter（signal/memo）作为属性值，自动订阅
layout = Column(children=[
    Text(text=label),                                 # count 变化时自动更新文字
    Button(text="+1", on_click=lambda e: set_count(count() + 1)),
])
```

| 模式 | 示例 | 说明 |
|------|------|------|
| 普通静态值 | `Text(text="标题")` | 无响应式 |
| signal getter | `Text(text=count)` | count 变化自动重绘 |
| memo getter | `Text(text=double)` | 派生状态 |

> Demo 中**需要响应式更新的属性**用 `create_signal()` 创建并把 getter 传给组件；**需要响应变化的展示**用 `create_memo()` 派生后传 getter。**不要**把普通 `lambda` 当动态属性值——`is_reactive(普通 lambda)` 为 False，会按静态值存储（渲染出函数 repr）。

---

## ⚠️ 注意事项

### 组件内部严禁自行处理响应式订阅

```python
# ❌ 错误：组件内部判断 callable
def _get_text(self):
    if callable(self.text):
        return self.text()

# ❌ 错误：组件 import is_reactive 处理属性绑定
from ...core.reactive import is_reactive

# ✅ 正确：直接赋值，框架的 _wrap_property_setter 自动处理
self.text = text
```

### 例外：控制流组件

`Switch/Match` / `Show` / `For` 的子组件列表随响应式条件增删重建，使用 `create_effect` 是正确的（AGENTS.md §4 明确豁免）。

### 组件内 `create_effect` 的两种场景

| 场景 | 是否允许 |
|------|----------|
| 属性绑定（替代 `_wrap_property_setter`） | ❌ 禁止（框架已自动处理） |
| 生命周期副作用（`on_mount` 中监听外部数据、日志） | ✅ 允许（卸载自动清理） |

```python
# ✅ 正确：on_mount 中创建生命周期副作用
class CounterComponent(Column):
    def on_mount(self):
        self.create_effect(lambda: self._on_count_change())
```

---

## 💡 最佳实践

### 何时用哪个？

| 需求 | 用什么 |
|------|--------|
| 独立可变状态 | `create_signal` |
| 基于其他状态派生 | `create_memo`（有缓存） |
| 同步外部系统/日志/埋点 | `create_effect` |
| 监听特定源、需要新旧值/惰性触发 | `create_effect(on(dep, fn, defer=True))` |
| 只是更新 UI | `memo` + getter 绑定（不要用 effect） |

### 命名规范

```python
# ✅ 好：成对的 getter/setter 命名
user_name, set_user_name = create_signal("")

# ✅ 好：memo 用名词
full_name = create_memo(lambda: f"{first_name()} {last_name()}")

# ✅ 好：effect 表达动作
create_effect(lambda: save_to_storage(data()))
```

### 链式依赖

```python
count, set_count = create_signal(1)
double = create_memo(lambda: count() * 2)
quadruple = create_memo(lambda: double() * 2)  # 自动链式追踪

set_count(3)
print(quadruple())  # 12
```

---

## 📖 更多信息

- 完整教程：[GUIDE_reactive.md](GUIDE_reactive.md)
- 架构规范：[AGENTS.md §4 响应式数据驱动](../AGENTS.md)

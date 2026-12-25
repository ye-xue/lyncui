# 响应式系统使用指南

## 📚 目录

- [快速开始](#快速开始)
- [create_signal - SolidJS 风格的响应式原语](#create_signal---solidjs-风格的响应式原语)
- [create_memo - 自动计算派生状态](#create_memo---自动计算派生状态)
- [create_effect - 副作用管理](#create_effect---副作用管理)
- [on - 指定依赖的监听包装器](#on---指定依赖的监听包装器)
- [create_selector - key 化选择](#create_selector---key-化选择列表选中态-o1-更新)
- [最佳实践](#最佳实践)
- [迁移指南](#迁移指南)

---

## 快速开始

### 安装（无需额外安装）

新的响应式系统已经集成到框架中，直接使用即可：

```python
from lyncui.core import create_signal, create_memo, create_effect
```

### 基础示例

```python
from lyncui.core import create_signal, create_memo

# 创建响应式状态
count, set_count = create_signal(0)
double_count = create_memo(lambda: count() * 2)

# 修改值，自动通知
set_count(10)
print(count())  # 输出: 10
print(double_count())  # 输出: 20
```

---

## create_signal - SolidJS 风格的响应式原语

### 基本用法

```python
from lyncui.core import create_signal

# ✅ 创建信号，返回 (getter, setter) 元组
count, set_count = create_signal(0)
name, set_name = create_signal("Alice")
items, set_items = create_signal([])

# 访问值（通过函数调用）
print(count())  # IDE 知道这是 int 类型

# 修改值
set_count(10)

# 使用 updater 函数（显式 .update，避免与可调用值歧义）
set_count.update(lambda c: c + 1)
```

### 在组件中使用

```python
from lyncui.ui import Component
from lyncui.core import create_signal

class CounterComponent(Component):
    def __init__(self):
        super().__init__()
        self.count, self.set_count = create_signal(0)

    def on_mount(self):
        # 绑定到组件生命周期：unmount 时自动清理，无需手动保存清理函数
        self.create_effect(self._on_count_change)

    def _on_count_change(self):
        print(f"Count updated: {self.count()}")
        self.request_layout()  # 已包含 request_repaint()
```

---

## create_memo - 自动计算派生状态

### 基本用法

```python
from lyncui.core import create_signal, create_memo

# 基础信号
first_name, set_first_name = create_signal("John")
last_name, set_last_name = create_signal("Doe")

# 计算属性 - 自动追踪依赖
full_name = create_memo(lambda: f"{first_name()} {last_name()}")

print(full_name())  # "John Doe"

# 修改依赖，自动重新计算
set_first_name("Jane")
print(full_name())  # "Jane Doe"（自动更新）
```

### 链式依赖

```python
count, set_count = create_signal(1)
double = create_memo(lambda: count() * 2)
quadruple = create_memo(lambda: double() * 2)

print(quadruple())  # 4

set_count(3)
print(double())     # 6（自动更新）
print(quadruple())  # 12（自动更新）
```

### 性能优化

create_memo 具有**懒加载**和**缓存**特性：

```python
expensive_computation = create_memo(lambda: heavy_calculation())

# 只在首次访问或依赖变化时计算
print(expensive_computation())  # 执行计算
print(expensive_computation())  # 使用缓存，不重复计算
```

---

## create_effect - 副作用管理

### 基本用法

```python
from lyncui.core import create_signal, create_effect

count, set_count = create_signal(0)

# 当 count 变化时自动执行
cleanup = create_effect(lambda: print(f"Count is now: {count()}"))
# 立即执行一次，输出: Count is now: 0

set_count(1)  # 输出: Count is now: 1
set_count(2)  # 输出: Count is now: 2

# 停止监听
cleanup()
set_count(3)  # 不再输出
```

### 实际应用场景

```python
# 场景1: 日志记录
user_name, set_user_name = create_signal("Guest")
create_effect(lambda: log_to_file(f"User changed to: {user_name()}"))

# 场景2: 同步到本地存储
settings, set_settings = create_signal({})
create_effect(lambda: save_to_localstorage(settings()))

# 场景3: API调用
search_query, set_search_query = create_signal("")
create_effect(lambda: fetch_results(search_query()) if search_query() else None)
```

---

## on - 指定依赖的监听包装器

`on(deps, fn, defer=)` 返回一个包装函数，传给 `create_effect` / `create_memo` 使用，
提供 **收窄依赖 + 新旧值 + 惰性触发** 的监听语义（对齐 SolidJS 的 `on`）。

### 与 Vue 的对照

| Vue 3 | lyncui |
|-------|----------|
| `watchEffect(fn)` | `create_effect(fn)` |
| `watch(dep, cb)` | `create_effect(on(dep, cb, defer=True))` |
| `watch([a, b], cb)` | `create_effect(on([a, b], cb, defer=True))` |
| `onCleanup` | `fn` 返回清理函数 |

### 基本用法

```python
from lyncui.core import create_signal, create_effect, on

count, set_count = create_signal(0)

# 即时：首轮执行一次（prev 为 None），之后每次变化触发
create_effect(on(count, lambda v, prev, pv: print(f"{prev} -> {v}")))

# defer 惰性（≈ Vue watch 默认行为）：首轮只记录初始值不回调，
# 第二次触发时 prev_input 即创建时的初始值
create_effect(
    on(count, lambda v, prev, pv: print(f"{prev} -> {v}"), defer=True)
)

# 多源：任一变化触发，input / prev_input 为列表
a, set_a = create_signal(1)
b, set_b = create_signal(2)
create_effect(on([a, b], lambda vals, prevs, pv: print(vals)))
```

### 三参数回调

| 参数 | 含义 |
|------|------|
| `input` | 本次源值（多源为列表） |
| `prev_input` | 上次源值（首轮为 `None`） |
| `prev_value` | 上次 `fn` 的返回值（首轮为 `None`） |

```python
count, set_count = create_signal(1)

def on_change(value, prev_input, prev_result):
    print(f"{prev_input} -> {value}，上次返回 {prev_result}")
    return value * 2  # 返回值成为下一次触发的 prev_value

create_effect(on(count, on_change))
```

### 依赖收窄

effect 的依赖被收窄为 `deps` 本身；`fn` 内部读取的其他响应式值**不会**建立依赖：

```python
count, set_count = create_signal(0)
keyword, set_keyword = create_signal("初始")

create_effect(on(count, lambda v, prev, pv: print(v, keyword())))

set_keyword("更新")  # 不触发（依赖已收窄）
set_count(1)        # 触发，且读到最新 keyword
```

### 在组件中使用

```python
class CounterComponent(Component):
    def on_mount(self):
        # 随组件 unmount 自动清理，无需手动保存清理函数
        self.create_effect(on(self.count, self._on_count_changed, defer=True))

    def _on_count_changed(self, value, prev_input, prev_value):
        print(f"Count: {prev_input} -> {value}")
        self.request_layout()
```

### 注意事项

- `on` 不做等值过滤：每次触发都执行 `fn`（信号层 `set_value` 已做 `is`/`==` 短路，等值写入本身不会通知）
- `fn` 返回可调用值时，按 `create_effect` 的约定成为 effect 清理函数（重跑前与停止时执行）
- 命名区分：响应式 `on()` 是模块级函数（配合 effect 使用）；`Component.on()` 是事件注册方法，二者无关

---

## create_selector - key 化选择（列表选中态 O(1) 更新）

`create_selector(source, key_of=None)` 返回谓词 `selected(item) -> bool`：
在 tracking scope 内读取时只订阅**该 item 对应 key** 的布尔节点；`source`
变化时只通知「旧 key」与「新 key」的订阅者（与列表长度无关，对齐 SolidJS `createSelector`）。

### 基本用法

```python
from lyncui.core import create_selector, create_signal

selected_id, set_selected_id = create_signal(1)

# 条目本身即 key（source 直接产出 key）
is_selected = create_selector(selected_id)

# 或从条目提取 key（必须可哈希）
is_selected = create_selector(selected_id, key_of=lambda item: item["id"])

is_selected(1)          # True
set_selected_id(2)
is_selected(1)          # False（旧 key 订阅者被通知）
is_selected(2)          # True（新 key 订阅者被通知）
set_selected_id(None)   # 取消选中：所有 key 均为 False
```

### 为什么需要它（对比"选中项塞进 signal"）

```python
# ❌ 全表 memo：任何选中变化都会让所有行重算
Text(text=create_memo(lambda: "✓" if selected_id() == item["id"] else ""))

# ✅ selector：只有选中态翻转的行重跑（旧/新两个 key）
is_selected = create_selector(selected_id, key_of=lambda item: item["id"])
Text(text=create_memo(lambda: "✓" if is_selected(item) else ""))
```

### 要点

- **同一机制不重复造**：让 `item` 本身当 key 时（默认 `key_of`）直接 `is_selected(item_id)`；传完整条目时用 `key_of` 提取。
- **惰性节点**：首次读取某 key 时才创建该 key 的布尔节点，未读取的 key 零开销。
- **生命周期**：在组件 setup / `create_root` / effect 上下文中创建时随 owner 自动清理；无 owner 场景用 `selected.dispose()`。
- **key 可哈希**：`key_of`/`source` 产生不可哈希值抛 `TypeError`（显式失败）。
- 与 Solid 的差异：`key_of` 是 key 提取器而非 `(key, item) -> boolean` 比较器（对齐 Python dict 语义）。

---

## 最佳实践

### 1. 何时使用 create_signal？

✅ **应该使用 create_signal：**
- 需要响应式更新的独立状态
- 需要在多个组件间共享的状态
- 需要追踪变化的状态

❌ **不应该使用 create_signal：**
- 不会变化的常量
- 只在局部使用的临时变量
- 不需要响应式的配置项

### 2. 何时使用 create_memo？

✅ **应该使用 create_memo：**
- 基于其他信号计算的派生状态
- 计算成本较高的值（有缓存）
- 需要自动同步的关联数据

❌ **不应该使用 create_memo：**
- 简单的属性访问（直接用 signal）
- 有副作用的操作（用 create_effect）

### 3. 何时使用 create_effect？

✅ **应该使用 create_effect：**
- 需要同步到外部系统（API、localStorage）
- 需要记录日志或埋点
- 需要触发非UI的副作用

❌ **不应该使用 create_effect：**
- 只是更新UI（用 memo + 订阅）
- 纯计算逻辑（用 memo）

### 4. 命名规范

```python
# ✅ 好的命名
user_name, set_user_name = create_signal("")
is_loading, set_loading = create_signal(False)
user_list, set_user_list = create_signal([])

full_name = create_memo(lambda: f"{first_name()} {last_name()}")
is_valid = create_memo(lambda: len(user_name()) > 0)

# ❌ 不好的命名
data, set_data = create_signal("")  # 不明确
flag, set_flag = create_signal(False)  # 不明确
result = create_memo(...)  # 不明确
```

### 5. 避免常见陷阱

```python
# ❌ 陷阱1: 在 memo 中产生副作用
bad_memo = create_memo(lambda: api_call())  # 不要这样做！

# ✅ 正确: 用 effect 处理副作用
good_signal, set_good_signal = create_signal("")
create_effect(lambda: api_call(good_signal()))

# ❌ 陷阱2: 忘记清理 effect 导致内存泄漏
create_effect(lambda: do_something())
# 组件销毁时无人清理，全局信号会持续持有组件引用

# ✅ 正确: 组件内用 create_effect 创建（自动绑定组件生命周期，unmount 时清理）
def on_mount(self):
    self.create_effect(lambda: do_something())
```
```

---

## 迁移指南

### 从旧 Signal 类迁移到 create_signal

#### 旧代码

```python
from lyncui.core import Signal

count = Signal[int](0)  # Any类型

def on_change(v):
    print(v)

unsubscribe = count.subscribe(on_change)
# 需要手动取消订阅
unsubscribe()
```

#### 新代码

```python
from lyncui.core import create_signal

count, set_count = create_signal(0)  # ✅ 函数式 API

# 使用 create_effect 替代 subscribe
cleanup = create_effect(lambda: print(count()))
# ✅ 返回清理函数
cleanup()
```

### 迁移步骤

1. **替换导入**
   ```python
   # 旧
   from lyncui.core import Signal
   
   # 新
   from lyncui.core import create_signal, create_memo, create_effect
   ```

2. **改用函数式 API**
   ```python
   # 旧
   count = Signal[int](0)
   count.value = 10
   print(count.value)
   
   # 新
   count, set_count = create_signal(0)
   set_count(10)
   print(count())
   ```

3. **利用返回值**
   ```python
   # 旧
   unsubscribe = count.subscribe(callback)
   unsubscribe()
   
   # 新
   cleanup = create_effect(lambda: callback(count()))
   cleanup()
   ```

4. **引入 create_memo**
   ```python
   # 旧
   count = Signal[int](0)
   double = Signal[int](0)
   
   def sync_double(v):
       double.value = v * 2
   
   count.subscribe(sync_double)
   
   # 新
   count, set_count = create_signal(0)
   double = create_memo(lambda: count() * 2)  # 自动同步
   ```

### 向后兼容

旧的 `Signal` 类已不再推荐使用，请使用新的 `create_signal` API。

---

## 响应式列表

列表型数据使用 `create_signal` 管理，通过 setter 构造新列表触发更新：

```python
from lyncui.core import create_signal
from lyncui.ui import For, Text

todos, set_todos = create_signal([{"id": 1, "text": "学习", "done": False}])

# ✅ 通过 setter 构造新列表触发更新
set_todos(todos() + [{"id": 2, "text": "编码", "done": False}])   # 追加
set_todos([t for t in todos() if t is not todo])                   # 移除
set_todos([t if t is not todo else {**todo, "done": True} for t in todos()])  # 单项更新
set_todos([])                                                      # 清空

# ✅ 读取在 Memo/Effect 中自动追踪依赖
active_count = create_memo(lambda: sum(1 for t in todos() if t["done"]))
print(len(todos()), todos()[0])

# ✅ 直接绑定 For
For(each=todos, builder=lambda item: Text(text=item["text"]))
```

---

## 完整示例

### 待办事项应用

```python
from lyncui.core import create_signal, create_memo, create_effect
from lyncui.ui import Window, Column, Row, Button, Text

class TodoItem:
    def __init__(self, text: str):
        self.text = text
        self.completed, self.set_completed = create_signal(False)

# 创建状态
todos, set_todos = create_signal([])
filter_type, set_filter_type = create_signal("all")  # all, active, completed

# 计算属性
active_count = create_memo(
    lambda: sum(1 for t in todos() if not t.completed())
)

filtered_todos = create_memo(lambda: _get_filtered())

def _get_filtered():
    if filter_type() == "active":
        return [t for t in todos() if not t.completed()]
    elif filter_type() == "completed":
        return [t for t in todos() if t.completed()]
    return todos()

def add_todo(text: str):
    new_todo = TodoItem(text)
    set_todos(todos() + [new_todo])

def toggle_todo(todo: TodoItem):
    todo.set_completed(not todo.completed())

# 添加一些待办
add_todo("学习响应式系统")
add_todo("编写文档")
add_todo("测试功能")

# 监听变化
create_effect(lambda: print(f"Active todos: {active_count()}"))

print(f"Total: {len(todos())}")
print(f"Active: {active_count()}")
print(f"Filtered: {len(filtered_todos())}")
```

---

## 常见问题

### Q: create_signal 和旧的 Signal 类有什么区别？

A: `create_signal` 是 SolidJS 风格的函数式 API，主要改进：
- 返回 (getter, setter) 元组，更符合函数式编程风格
- 通过函数调用访问值，自动追踪依赖
- 与 create_memo/create_effect 集成更好
- 更清晰的依赖关系

### Q: create_memo 什么时候重新计算？

A: create_memo 采用**懒加载**策略：
1. 首次访问时计算
2. 依赖的信号/memo 变化时标记为脏
3. 下次访问时如果为脏则重新计算

这样可以避免不必要的计算。

### Q: 如何调试响应式系统？

A: 可以使用以下方法：

```python
# 1. 打印 signal 的值
count, set_count = create_signal(0)
create_effect(lambda: print(f"[DEBUG] count = {count()}"))

# 2. 检查 memo 是否被标记为脏
memo_node = create_memo(lambda: count() * 2)
# 注意：memo 节点内部状态不直接暴露
```

### Q: 性能如何？

A: 新的响应式系统经过优化：
- create_memo 有缓存，避免重复计算
- 依赖追踪精确，只更新必要的部分
- 细粒度更新，减少不必要的重绘

对于大多数应用，性能完全足够。如果遇到性能问题，可以考虑：
1. 合理拆分状态
2. 避免在 memo 中执行昂贵操作
3. 使用 create_effect 时注意清理

---

## 总结

新的响应式系统提供了：

✅ **SolidJS 风格** - 函数式 API  
✅ **自动计算** - create_memo 派生状态  
✅ **副作用管理** - create_effect 自动追踪  
✅ **性能优化** - 懒加载 + 依赖追踪  
✅ **清晰语义** - getter/setter 分离  

开始使用吧！🚀

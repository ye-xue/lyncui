# LyncUI Solid 风格速查表

> SolidJS 概念 ↔ lyncui 实现映射（含坑位提示）。完整教程见
> [GUIDE_solid_style.md](GUIDE_solid_style.md)。

## 常用且核心导入

```python
from lyncui import (
    # 响应式原语
    create_signal, create_memo, create_effect, create_root, on_cleanup,
    on, batch, untrack, is_reactive,
    # key 化选择（列表选中态 O(1) 更新）
    create_selector,
    # 上下文注入
    create_context, use_context,
    # store
    create_store, produce, reconcile, unwrap,
    # 控制流（Switch/Match 见下方：顶层 Switch 是表单开关）
    Show, For, Index, ErrorBoundary,
    Provider,
    # 常用组件
    Window, Text, Button, Row, Column, Input, ListView,
)

# 具体组件按层级导入（Tag / Select / Tabs / Spin / Table ...）
from lyncui.ui import Select, Spin, Tag
from lyncui.ui.control_flow import Match, Switch   # 控制流成对导入

render(lambda: App(), title="App", width=800, height=600)   # 一行启动
```

## 原语映射

| SolidJS | lyncui | 备注 / 坑位 |
|:---|:---|:---|
| `createSignal(v)` | `create_signal(v)` → `(getter, setter)` | 读取必须 `count()`；getter 可传给组件属性自动订阅 |
| `setCount(5)` | `set_count(5)` | 直接赋值；可调用值也能存入 |
| `setCount(c => c + 1)` | `set_count.update(lambda c: c + 1)` | ⚠️ 不用 `set_count(fn)`（歧义）；`.update()` 是唯一更新函数入口 |
| `createMemo(fn)` | `create_memo(fn)` | 懒加载 + 缓存；链式依赖自动追踪 |
| `createEffect(fn)` | `create_effect(fn)` → cleanup | 立即执行一次；返回 disposer |
| `createRoot(fn)` | `create_root(fn)` → disposer | fn 无参（不接收 dispose 参数） |
| `onCleanup(fn)` | `on_cleanup(fn)` | 无 owner 上下文时抛 `RuntimeError` |
| `on(deps, fn)` | `on(deps, fn, defer=)` | ⚠️ 与 `Component.on(event, cb)`（事件注册）同名不同物 |
| `batch(fn)` | `with batch():` | 退出时统一通知 |
| `untrack(fn)` | `untrack(fn)` | 读取不建立依赖 |

## Context 映射

| SolidJS | lyncui | 备注 / 坑位 |
|:---|:---|:---|
| `createContext(default)` | `create_context(default, name=)` | 返回 Context 令牌（按身份查找） |
| `<Ctx.Provider value={...}>` | `Provider(context=, value=, child=lambda: ...)` | 控制流组件：单 child builder，布局透传 |
| `useContext(Ctx)` | `use_context(Ctx)` | ⚠️ 只在 **setup 阶段**调用：`on_mount` 内 / 控制流 builder 内；返回值一次性捕获，其他时机返回 `default` |
| context 值内放 signal/store | `Provider(value=store)` / `value={"sig": getter}` | 细粒度响应由值内 Signal/store 承担；纯值切换只对**后续**读取生效 |
| 嵌套 Provider 内层优先 | 同左 | 沿作用域链查找最近 Provider |
| Provider value 变化 | property 绑定更新节点 | 已捕获旧值的消费方不自动更新（值内放 getter/store） |

## 选择器映射（createSelector）

| SolidJS | lyncui | 备注 / 坑位 |
|:---|:---|:---|
| `createSelector(source)` | `create_selector(source)` | source 直接产出 key；`None` = 未选中任何 key |
| `createSelector(source, (key, item) => ...)` | `create_selector(source, key_of=lambda item: ...)` | ⚠️ Python 版用 **key 提取器**（返回可哈希 key），非比较器 |
| `selected(item)` | `selected(item)` | tracking scope 内只订阅该 key 的布尔节点，选中切换仅旧/新两处重跑（O(1)） |
| 手动 cleanup / owner | `selector.dispose()` / owner 生命周期 | 在组件 setup / create_root 内创建时随 owner 自动清理 |

```python
selected_id, set_selected_id = create_signal(1)
is_selected = create_selector(selected_id)          # 条目本身即 key
# 或：create_selector(selected_id, key_of=lambda item: item["id"])

# 行内 memo 读取：只有选中态翻转的行重跑
Text(text=create_memo(lambda: "✓" if is_selected(item_id) else ""))
```

## Store 映射

| SolidJS | lyncui | 备注 / 坑位 |
|:---|:---|:---|
| `createStore(obj)` | `create_store(obj)` → `(store, set_store)` | 初始值必须是 dict/list |
| `store.a.b` | `store.a.b` | 路径级订阅：改 `a.b.c` 不触发只读 `a.b.d` 的 effect |
| `setStore("a", "b", v)` | `set_store("a", "b", v)` | 路径 set |
| `setStore("a", {x: 1})` | `set_store("a", {"x": 1})` | 浅合并写（逐 key 通知） |
| `setStore(produce(fn))` | `set_store(produce(fn))` | draft 快照批量突变 + 浅 diff 落盘 |
| `setStore(reconcile(data))` | `set_store(reconcile(data))` | 按 `id`/`key` 对齐，未变项保留子代理 |
| `unwrap(store)` | `unwrap(store)` | 原始数据引用（序列化/调试）；写它不通知 |
| `store.items[0]` | `store["items"][0]` | 嵌套 wrapper 缓存在同一 key 上，身份稳定 |
| `store.items = newList` | `store.items = new_list` / `store["items"] = [...]` | 整体替换 → 子代理身份变化（下游重建） |
| — | `store.append/insert/remove/pop/clear` | list 专用就地操作；结构变化通知 `len`/迭代订阅者 |
| `isReactive(store)` | `is_reactive(store)` → `False` | ⚠️ store 不是 getter；`Text(text=store.x)` 是快照 |

## 组件范式映射

| SolidJS | lyncui | 备注 / 坑位 |
|:---|:---|:---|
| JSX `<Comp label={sig()}/>` | `Comp(label=sig)` | 传 getter 而非值；响应式 getter 由包装 setter 自动订阅 |
| JSX `<Comp>{child}</Comp>` | `Comp(children=[child])` / `Comp(child=child)` | 类组件子组件用实例列表 / 单个实例 |
| `{sig()}` 静态化 | `create_memo(lambda: ...)` | 普通 lambda 不是响应式值，按静态存储 |
| 组件 `onClick` prop | 构造参数 `on_click=` / `Component.on()` | ⚠️ 事件不走 `on()` 模块函数 |
| `Show` | `Show(builder=..., fallback=..., keyed=)` | 无 `child` 属性，是 builder thunk |
| `Switch`/`Match` | `Switch(cases=[Match(when=, builder=)])` | 旧 `Match(cases=[(cond, fn)])` 形态已删除 |
| `<For>` | `For(each=, key=, builder=)` | builder 支持 `(item)` 或 `(item, index)`（arity 自动探测） |
| `<Index>` | `Index(each=, builder=)` | `item` 是每索引 signal getter；移动不重建行 |
| `<Overlay>` | `Overlay(child=..., layer="modal")` | 渲染进窗口浮层宿主（浮层是窗口树组件）；卸载销毁 |
| `<ErrorBoundary fallback={(e)=>}>` | `ErrorBoundary(child=, fallback=lambda e: ...)` | `reset()` 恢复；不捕获事件回调异常 |

## 坑位速查

| 坑 | 症状 | 解法 |
|:---|:---|:---|
| 传普通 lambda 当动态值 | 渲染函数 repr、永不更新 | 用 `create_memo` / signal getter |
| `Text(text=store.x)` | 快照，不随 store 更新 | `Text(text=create_memo(lambda: store.x))` |
| builder 内直接读信号 | 不订阅、不更新（快照） | 把 getter 传给子组件属性（builder 在 untrack 中执行） |
| `on_cleanup` 在无 owner 处调用 | `RuntimeError` | 放进 `create_effect`/`create_memo`/`create_root`/`on_mount` |
| resource 在 Window 前创建 | `no event_loop available` | 在 `render` 的 root 工厂内创建（Window 先建） |
| `set_count(fn)` 想走更新函数 | 存入了函数对象 | 用 `set_count.update(fn)` |
| 表单开关 vs 控制流 Switch | 拿到错误的 Switch | `lyncui.Switch` / `lyncui.ui.Switch` = 表单开关；控制流用 `lyncui.ui.control_flow.Switch` |
| store 里用 `keys`/`items`/`get` 作为 key | 方法遮蔽 key | 改用 `store["keys"]` 访问（`__getitem__` 不走方法查找） |
| effect 内写自身依赖的信号 | `RuntimeError: 反馈循环` | 用 `untrack` 包裹读取或调整写入时机 |
| `use_context` 在 render / 事件回调里调用 | 拿到 `default`，不是 Provider 值 | 在 setup 阶段调用（fn / `on_mount` / builder），把结果存起来用 |
| Provider 传纯值后想实时更新消费方 | 界面不刷新 | 值内放 store/signal getter（`value=store` / `value={"sig": getter}`），消费侧 memo 读取 |
| selector 的 key 不可哈希 | `TypeError: key 必须是可哈希值` | key_of 返回 str/int/tuple 等；列表先转元组 |

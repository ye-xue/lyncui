# 迁移到 0.23：关闭件统一与默认裁剪策略变化

> 状态：**已发布**（`pyproject.toml` = 0.23.0）。
> 适用范围：0.22.x → 0.23.0。完整新增能力与修复见 [CHANGELOG](../CHANGELOG.md#0230---2026-12-20)。
> 本版有破坏性 API / 行为变化：两类浮层的焦点归属、全屏退出件的具体类型、
> 原生关闭回调的事件目标，以及 `Card` 的默认裁剪行为。只用到常规属性 / 回调且不依赖这些细节的代码
> 可以不改；路由过渡等新增能力直接按新接口使用，无需迁移。

## 0. 变更总览

| 变化 | 影响范围 | 处理入口 |
|:---|:---|:---|
| `Drawer` / `PerformanceOverlay` 不再自身可聚焦，启用的关闭件 `CloseButton` 承接焦点、键盘与焦点环 | 直接聚焦或查询宿主的代码、覆盖宿主焦点方法的子类、检查焦点身份的测试 | §1 |
| `Fullscreen.close_button` 返回 `CloseButton` 而非 `Icon` | 读取 / 写入退出件的 `Icon` 专属属性、依赖其类型的标注或测试 | §2 |
| Alert / Tag / Modal / Drawer 等原生关闭回调的 `event.target`、`current_target` 与 `event.local_x/y` 的参照对象改为 `CloseButton` | 按事件目标 / 坐标判定点击来源的 `on_close`、`on_cancel`、`on_click` | §3 |
| `Card` 内容区默认不再裁剪子组件；各布局容器新增 `clip_content`，部分构造器的 `key` 位置变化 | 依赖卡片 / 容器裁掉外溢绘制的布局；按位置传 `key` 的调用 | §4 |

## 1. Drawer / PerformanceOverlay：焦点从宿主移至关闭件

**0.22：** `Drawer(open=True)` 自身混入 `FocusableMixin`，`closable=True` 时返回的关闭件是宿主上的
一个子组件；打开抽屉把焦点移到宿主 `Drawer`，由宿主画焦点环并处理 Enter / Space。
`PerformanceOverlay` 同理，自身是焦点目标。可通过 `drawer.is_focused()` 等查询（从混入继承）。

**0.23：** 两者只保留浮层职责；`closable=True` 的 Drawer 与性能浮层各有一个公开能力完整的
`CloseButton` 子组件。打开的抽屉把焦点放入自己的关闭件，性能浮层经 Tab 聚焦到关闭件；
焦点环画在关闭件上，Enter / Space 由关闭件合成原生点击，再走原有 `on_close` / `on_close()`。
关闭件有 `focusable=True` 属性，禁用时不可交互。

**没有变的：** `Drawer` 的键盘 ESC 关闭、遮罩点击与 `prevent_default()`、打开前后的焦点归还；
`PerformanceOverlay` 的 `on_close` 调用、定时采样及点击 / hover / ≥24×24 命中；两者 `disabled`
仍阻断关闭。`closable=False` 的 Drawer 从未需要保留独立 Tab 停靠点，现在根本不注册自身。

### 1.1 查焦点与触发关闭

```python
# 0.22：宿主自身是焦点目标，可通过混入方法查询
assert drawer.is_focused()

# 0.23：焦点目标是关闭件，用公开的 FocusManager 或 CloseButton 方法查询
assert window.focus_manager.has_focus(close_button)
assert close_button.is_focused()
```

`Drawer` / `PerformanceOverlay` 没有新增独立的关闭件公开 property；需要引用实际焦点目标时，
可按类型从直接子组件中定位，不要读取旧私有字段或猜固定下标。以下 helper 已在 0.23 验证：

```python
from tiny_gui.ui import CloseButton

def close_button_of(host):
    return next((child for child in host.children if isinstance(child, CloseButton)), None)

# 例如验证打开的 Drawer 是否把焦点落在自己的关闭件上
button = close_button_of(drawer)
assert button is not None and window.focus_manager.has_focus(button)
```

常规应用无需直接操作焦点：打开 Drawer 或按 Tab 到性能浮层关闭件即可。不要通过再次请求宿主
焦点来修键盘关闭，宿主不再是关闭件的替代焦点目标。若已有测试断言
`window.focus_manager.get_focused() is drawer`、`focus_next() is overlay` 或
`drawer in window.focus_manager._focusable_components`，改为断言关闭件，见
[焦点回归用例](../tests/ui/feedback/test_focus_rollout_close_b.py)（Drawer 与性能浮层段）。

### 1.2 覆盖宿主焦点钩子的子类

`Drawer` / `PerformanceOverlay` 上不再有 `is_focused()`、`is_focus_visible()`、
`paint_focus_ring()`、`_init_focusable()`、`_register_focus()` / `_unregister_focus()` 等焦点混入方法。
删除对宿主这些方法的调用，并把自定义焦点环 / 键盘激活移到 `CloseButton` 背景、状态色、
`on_click` 或独立组件中；不要再依赖 `super().on_mount()` 自动给宿主注册焦点。

## 2. Fullscreen：`close_button` 是 `CloseButton`

**0.22：** `Fullscreen.close_button` 是 `Optional[Icon]`（内部由 `Close(...)` 工厂创建的关闭图标）。
**0.23：** 同一个公开属性仍存在，仍只在全屏激活时可见，仍是可聚焦、可按键退出的右上角按钮，
但运行时对象是 `CloseButton`。其 `size` / `box_size` / `radius` / `color` / `hover_color` /
`active_color` / `background` 等改为按钮属性；未显式指定的样式通过对应的 `effective_*`
读取实际生效值。

| 0.22 写法 | 0.23 |
|:---|:---|
| `isinstance(fs.close_button, Icon)` | `isinstance(fs.close_button, CloseButton)` |
| `button.size`, `button.color` 读写图标属性 | 读取生效值用 `button.effective_size` / `effective_color` / `effective_hover_color` / `effective_active_color`；实例显式样式配置走 `CloseButton` 的同名 property |
| `button.text = "×"` / `button.svg = ...` / `button.paths` | `CloseButton` 内置 `Close` 图标，不提供这些图标接口。需要自定义退出按钮的字形 / 文案时，改用自己组合的 `Button` / `Icon` 与浮层，而不是调用已不存在的图标接口 |

`Fullscreen.close_button` 每次布局时由组件按 `Fullscreen.close_size` / `Icon` token 重新同步；
临时改实例的 `color` / `size` 会在下次布局被覆盖。全局或作用域样式优先改主题的
`Fullscreen.close_size` 与 `Icon` 的 `color` / `hover` / `active` token：

```python
# 按新类型读取退出件；实际生效样式从 effective_* 读取
from tiny_gui.ui import CloseButton

button = fullscreen.close_button
assert button is None or isinstance(button, CloseButton)
if button is not None:
    print(button.effective_size, button.effective_color)
```

`Fullscreen` 的退出入口仍保留 ESC 与焦点归还；普通使用 `Fullscreen(child=...)` 的代码无需改。

## 3. 原生关闭回调：使用事件目标前先确认它是谁

关闭件现在在各自组件树中都是真正的 `CloseButton` 子节点，而不是旧实现拼出来的外层盒、直线或
内部 `_FeedbackCloseButton` / `_NotificationCloseButton`。**回调签名不变，原生 `Event` 不变，**
`event.prevent_default()` 仍可阻止受控关闭。变化的是事件数据：

| 场景 | 0.22 可能观察到的目标 | 0.23 |
|:---|:---|:---|
| Alert / Message / Tag / Modal / Drawer / Notification / Fullscreen / PerformanceOverlay 的关闭件 | 内部私有关闭类、`Container`、图标或宿主捕获的点击 | `CloseButton` 自身为 `target`；到达其自身派发时为 `current_target` |
| Picture preview 的关闭件 | 私有操作按钮 | `CloseButton`（仍是预览操作件的语义样式） |
| `event.local_x` / `event.local_y` 在关闭件触发的回调内 | 相对旧内部组件或宿主 | 相对当前目标 `CloseButton`，通常落在图标 / 按钮盒范围内 |

```python
from tiny_gui.ui import CloseButton

def handle_close(event):
    # 原写法常隐含旧内部结构，例如 event.target is alert._close_button 的旧实例
    if isinstance(event.target, CloseButton):
        ...  # 关闭件触发的来源（也覆盖鼠标 / Enter / Space 合成点击）
    if event.current_target is not event.target:
        ...  # 事件处于捕获 / 冒泡传播，不要把 current_target 当最初目标
```

如果回调只读取 `event.is_handled`、调用 `prevent_default()` 或做业务记录，无需迁移。若根据
`event.target` 判断来源，改为判断 `CloseButton` 类型或应用自己传进来的业务标识；若按点击
位置分支，需按新的事件目标重新核对局部坐标，不要沿用旧实现的 `event.local_x/y` 假设。
键盘 Enter / Space 经 `CloseButton` 合成一次 `MOUSE_CLICK`；不要同时在外层再加一份键盘关闭
处理，否则可能重复触发。

## 4. 裁剪：默认不裁，需要时显式开启

**0.22：** `Card` 内部内容区固定 `Stack(clip_behavior=True)`，卡内 Button 的点击光晕 / 焦点环、
Badge 角标等画到内容区外的部分会被截断。`Stack` 默认不裁，其他布局容器一般不裁。
**0.23：** `Card` 内容区默认 `clip_content=False`，原样显示子组件外溢；需要严格把内容限制在
卡片内容区内时显式开启。`Row` / `Column` / `Flexible` / `Expanded` / `Wrap` / `Align` /
`Center` / `Padding` / `SizedBox` / `Container` / `Stack` 同样支持 `clip_content`，默认不裁。

```python
# 0.22：卡里内容固定被裁；升级后若仍需要旧边界，加一个参数
card = Card(title="标题", child=body)                         # 0.22 自动裁内容
card = Card(title="标题", child=body, clip_content=True)      # 0.23：按需开启内容裁剪

# 自定义叠放内容 / 绘制在固定边界的内部列表
Stack(children=[content, overlay], clip_content=True)
Container(child=inner, clip_content=True)
```

- `Stack(clip_behavior=True)` 仍可用，读写的是 `clip_content` 的同一设置；新旧参数同时传入时
  以 `clip_content` 为准。旧 `clip_behavior=False` 不等于强制不裁：`clip_content=True` 优先。
- 各组件仍只裁**子组件绘制**到自身布局矩形，不裁自己的背景、边框、阴影；命中不因视觉外溢而扩大。
  `ClipRect` / `ClipPath` 与 `ScrollView` / `ListView` / `GridView` / `SplitterPanel` 等滚动 / 视口
  继续按自己的语义裁剪，不受 `clip_content` 影响。真正需要超出普通容器表面显示的浮层，应放在
  `Overlay` / `AnchoredPanel` 或窗口浮层中；容器外溢不能被窗口边缘裁切规则绕过。
- 容器自带 `paint_bounds()` 的外溢范围随开关变化，供剔除与脏区使用；自定义组件若覆盖 `paint_bounds()`，
  仍须自行并入自身可见绘制范围，不能假定父容器会自动扩大或缩小重绘边界。
- `Card.clip_content` 可运行期修改，但会重建内部布局并触发重新布局；不要依赖内部包装节点的
  身份或序号跨切换保持不变。布局容器的同名开关是绘制期变化，只请求重绘；`Card` 也保留
  自己的阴影边界。

### 4.1 同时检查按位置的 `key`

`Row` / `Column` / `Flexible` / `Expanded` / `Wrap` / `Align` / `Center` / `Padding` /
`SizedBox` / `Container` 的构造器把 `clip_content` 插在 `key` **之前**。关键字调用不受影响；
原先按位置传 `key` 的代码必须改为 `key=...`，否则该值会被当成 `clip_content`（非空字符串
会开启裁剪）。`Stack` 保留原参数次序与 `clip_behavior` 位置，新的 `clip_content` 在尾部；
`Card` 也接受关键字 `clip_content=`，不要按旧参数表的位置猜新增参数。

```python
# 旧：key 放在最后一个位置参数；0.23 会被当成 clip_content
# Row(children, main_axis_align, cross_axis_align, main_axis_size, spacing, padding, child, "my-key")

# 新：key 与裁剪都推荐用关键字
Row(children, key="my-key", clip_content=True)
Flexible(child, key="my-flexible")
```

## 5. 升级验收

1. 用 0.23 重建并运行应用，确认抽屉 / 性能浮层 / 全屏仍可通过键盘到达退出件并退出；
   Drawer 打开前的焦点在关闭后归还，性能浮层的 `on_close` 仍只调用一次。
2. 自定义 `on_close` / `on_cancel`：鼠标、Enter / Space 与 `prevent_default()` 路径检查事件目标 /
   坐标和业务分支；不要把旧内部对象的身份判断保留为唯一关闭路径。
3. 目视检查 Card 内容区不再截断光晕 / 角标；需要旧裁剪的卡片加 `clip_content=True`；按位置
   传 `key` 的调用改为关键字。
4. 回归入口：[CloseButton 行为](../tests/ui/display/test_close_button.py)、[浮层焦点与键盘](../tests/ui/feedback/test_focus_rollout_close_b.py)、
   [Card / 布局裁剪与边界](../tests/ui/test_paint_culling.py)。完整改动见 [CHANGELOG](../CHANGELOG.md#0230---2026-12-20)。

## 6. 兼容保留与可直接使用的新能力

- **动态 `Router` 仍兼容**：`RouterView()` 默认 `transition="none"`，原有 `router.push` / `replace` /
  `back`、守卫、参数解析和浮层归属不变；自定义 `on_navigate` 回调仍可用。想启用过渡只需
  `RouterView(transition="slide_left")` 或给路由配 `transition`，详见 [路由指南](GUIDE_router.md#路由动画)。
- **旧布局开关兼容**：`Stack.clip_behavior` 参数 / 属性仍有效，只有依赖 `Card` 固定截断外溢的
  界面需显式填 `True`。
- **可直接使用的新增与修复**：Steps 描述预留高度、Tabs 内容底边预留标题栏下间距修复被裁切；
  Badge 补齐离场 / 子组件绘制边界。以上是让绘制完整、剔除不漏，不要求调整公开调用。
- 取消 `Alert` / `Message` / `Notification` / `Modal` / `Drawer` / `Tag` 等组件的 `closable`、改颜色 /
  尺寸主题 token、或替换 `on_close` 业务回调的写法均保留；只有直接对旧私有类 / 图标实现编程时
  才需要按上述章节迁移。

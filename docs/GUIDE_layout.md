# Tiny GUI 布局指南

> 布局词汇为 **Flutter 语义**：`Row` / `Column` / `Flexible` / `Expanded` / `Spacer` /
> `Wrap` / `Stack` / `Align` 等；引擎为单趟约束协议（constraints → layout → position）。
> 0.14 起 AntD 栅格与布局词汇（`Col` / `Flex` / `Space` / `Layout` 族）已删除，
> 见 [MIGRATION_0.14.md](MIGRATION_0.14.md)。

## 1. 布局词汇（Flutter）

| 组件 | 语义 |
|:---|:---|
| `Row` | 水平排列；`spacing` / `padding` / `main_axis_align` / `cross_axis_align` / `main_axis_size` / `flex` |
| `Column` | 垂直排列；参数与 `Row` 对称 |
| `Flexible` / `Expanded` | 主轴剩余空间按 `flex` 比例分配（`Expanded` = `Flexible(fit=TIGHT)`） |
| `Spacer` | 占据剩余空间的弹性占位 |
| `Wrap` | 流式换行布局（一组子组件放不下时换行） |
| `Stack` / `Positioned` | 层叠布局与绝对定位 |
| `Align` / `Center` | 对齐 / 居中 |
| `Padding` / `SizedBox` / `Container` | 内边距 / 固定尺寸 / 通用容器（背景、边框、圆角、内边距） |
| `ListView` / `GridView` / `ScrollView` | 虚拟列表 / 网格 / 单子滚动视口 |

```python
Row(spacing=12, main_axis_align="center", children=[icon, Text("标题"), Spacer()])
Column(cross_axis_align="stretch", spacing=8, children=[header, Expanded(child=body)])
```

- **单次约束协议**：`layout(constraints)` 是唯一布局入口；约束向下、尺寸向上、父组件定位。
- **栅格替代**：等分/比例分配用 `Expanded(flex=...)`；固定宽度用 `SizedBox(width=...)` /
  `Container(width=...)`；响应式用 `MediaQuery` / `LayoutBuilder` 自行计算。
- **间距**：`Row` / `Column` 的 `spacing` 提供子项间距；`padding` 提供容器内边距。

---

## 2. BoxConstraints

```python
class BoxConstraints:
    def __init__(self, min_width=0, max_width=float('inf'),
                 min_height=0, max_height=float('inf')):

    def constrain(width, height):  # 根据约束限制尺寸
    def is_tight():                # min == max？
    def tight(width, height):      # 静态工厂：创建紧约束
    def loose(width, height):      # 静态工厂：创建松约束
    def expand():                  # 静态工厂：无限扩展约束
```

- **紧约束（Tight）**：`min == max`，子组件必须精确为此尺寸
- **松约束（Loose）**：`min == 0, max == N`，子组件最大不超过 N
- **无限约束**：`max == inf`，子组件可以任意大

---

## 3. 布局入口

每个组件的 `layout(constraints)` 方法是唯一布局入口。调用链从 Window 的 `_on_paint()` 启动：

```
Window._on_paint()
  → window.layout(BoxConstraints.tight(window_w, window_h))
    → child.layout(child_constraints)
      → 递归布局整棵组件树
```

**条目级布局根（relayout boundary，ADR 0008）**：分层渲染（DComp/headless 分层桩）下，
`request_layout()` 归因到视觉组——内容区归 `BASE_LAYER`、浮层条目归该条目根。布局帧
只重排被归因的组：

```
request_layout()（条目内组件）
  → OverlayHost.layout_entry(条目根)          # 只测量该条目
  → OverlayLayer.layout_entry()              # 解析 anchored placement
  → 重新定位全部 anchored 条目               # 锚点可能在 base 或另一个条目内
  → 只把该条目视觉组标脏

request_layout()（base 内容）
  → OverlayHost.layout_base()                # 只测量内容区
  → 重新定位 anchored 条目
  → 只把 BASE_LAYER 标脏
```

结构性变化（窗口 resize、DPI/缩放、主题切换、新建层、宿主/窗口自身请求、归因路径含
绘制期变换）仍整窗布局并全量失效。单层渲染器（D2D）保持整窗布局语义不变。

---

## 4. 单次布局流程（Row / Column）

Flutter 的 `RenderFlex.performLayout()` 中每个子组件只 layout 一次。Tiny GUI 的 `Row` 和 `Column` 采用相同的单次策略：

```
┌─ Phase 1: 测量（Measure）────────────────────────────┐
│  对所有非 flex 子组件：                                 │
│    child.layout(cross_axis_constraints)                │
│      → 交叉轴约束第一遍即为最终约束：                     │
│        STRETCH：cross_min == cross_max（tight）         │
│        其他对齐：cross_min = 0（loose）                 │
│      → 子组件返回的尺寸即最终尺寸                         │
│                                                        │
│  max_child_cross = max(所有子组件交叉轴尺寸)             │
│  final_cross = max_child_cross + 2 * padding           │
├───────────────────────────────────────────────────────┤
│  Phase 2: 布局 flex 子组件（单次）                      │
│  按 flex 比例分配剩余主轴空间，每个子组件 layout 一次      │
├───────────────────────────────────────────────────────┤
│  Phase 3: 定位（Position）                             │
│  对所有子组件：                                         │
│    根据 cross_axis_align 计算交叉轴位置                  │
│    child.set_bounds_internal(x, y, w, h)               │
│      → 尺寸 = layout() 返回值（不做任何覆盖）             │
└───────────────────────────────────────────────────────┘
```

### Phase 1：测量

以 **Row** 为例，Phase 1 对所有非 flex 子组件调用 `layout()` 一次：

```python
# Row.layout() 中 Phase 1
available_cross = constraints.max_height - 2 * self.padding
# available_cross 可能是 inf（因为 Row 的父容器可能高度无限）

# STRETCH 时交叉轴 tight，其他对齐时 loose
if cross_align == CrossAxisAlignment.STRETCH and available_cross != float('inf'):
    cross_min = cross_max = available_cross
else:
    cross_min, cross_max = 0, available_cross

for i in non_flex_indices:
    child = self._children[i]
    child_constraints = BoxConstraints(
        min_width=0,
        max_width=float('inf'),   # 主轴方向宽松
        min_height=cross_min,
        max_height=cross_max,     # 交叉轴：第一遍即最终约束
    )
    child_w, child_h = child.layout(child_constraints)
    child_sizes[i] = (child_w, child_h)  # 即最终尺寸
    max_child_cross = max(max_child_cross, child_h)
```

- **STRETCH**：交叉轴直接传 tight 约束（`min == max`），子组件第一遍就返回拉伸后的尺寸，无需事后覆盖 bounds
- **其他对齐**：交叉轴 loose（`min = 0`），子组件保持自然尺寸
- 交叉轴无限（`max == inf`）时 STRETCH 退化为 loose——无法构造 tight 的无限约束
- 需要"撑满可用交叉轴"的组件（如 `Divider`）**自行在 `layout()` 中处理约束**：有限交叉轴时填满可用空间，无限约束时使用自身首选尺寸

### Phase 2：flex 子组件分配

剩余主轴空间按 flex 比例分配，每个 flex 子组件只 layout 一次：

```python
# Row.layout() 中 Phase 2
remaining = max(0, main_max - total_non_flex_main_with_spacing)
for idx, fc in enumerate(flex_children):
    alloc_main = int(remaining * fc.flex / total_flex)
    child_constraints = BoxConstraints(
        min_width=alloc_main if fc.fit == FlexFit.TIGHT else 0,  # TIGHT：主轴 tight
        max_width=alloc_main,
        min_height=cross_min,
        max_height=cross_max,
    )
    child_w, child_h = fc.layout(child_constraints)
    child_sizes[flex_indices[idx]] = (child_w, child_h)
```

### Phase 3：定位

根据 `cross_axis_align` 计算每个子组件在交叉轴上的坐标，调用 `set_bounds_internal`：

```python
# Row.layout() 中 Phase 3
for i, child in enumerate(self._children):
    child_w, child_h = child_sizes[i]

    if cross_align == CrossAxisAlignment.CENTER:
        child_y = self.padding + (avail_cross - child_h) // 2
    elif cross_align == CrossAxisAlignment.END:
        child_y = self.padding + (avail_cross - child_h)
    else:  # START / STRETCH
        child_y = self.padding

    # 尺寸 = layout() 返回值，不做任何覆盖
    child.set_bounds_internal(current_x, child_y, child_w, child_h)
```

### Column 的对称逻辑

`Column` 的流程与 `Row` 完全对称，只是主轴和交叉轴互换：

| | Row | Column |
|---|---|---|
| 主轴 | 水平（宽度） | 垂直（高度） |
| 交叉轴 | 垂直（高度） | 水平（宽度） |
| Phase 1 cross | `available_height`（可能 inf） | `available_width`（可能 inf） |
| Phase 3 cross | 计算 y 坐标 | 计算 x 坐标 |
| STRETCH | Phase 1 交叉轴 tight（`min == max == available_height`） | Phase 1 交叉轴 tight（`min == max == available_width`） |
| 单次布局 | 每子组件 `layout()` 一次 | 每子组件 `layout()` 一次 |

---

## 5. 单个组件的布局（以 Divider 为例）

组件在 `layout()` 中根据约束决定自身尺寸，不依赖父容器的已计算尺寸。

### 水平分割线（HORIZONTAL）

```python
# 宽度：撑满父容器
self.width = constraints.max_width if constraints.max_width != float('inf') else pref_w
# 高度：使用首选值（由 margin + line_width/text 计算）
self.height = max(constraints.min_height, min(pref_h, constraints.max_height))
```

水平分割线高度固定（margin × 2 + 内容高度），不随约束变化。

### 垂直分割线（VERTICAL）

```python
if constraints.max_height != float('inf'):
    height = max(pref_h, constraints.max_height)  # 撑满父容器交叉轴
else:
    height = pref_h                                # 无界交叉轴：首选占位高度
self.width, self.height = constraints.constrain(width, height)  # 约束闭合
```

| 场景 | 交叉轴约束 | 返回高度 | 说明 |
|---|---|---|---|
| Row 中的垂直 Divider（有限高度） | `max_height = 500` | 500 | 自行撑满可用交叉轴 |
| Row 中的垂直 Divider（无限高度） | `max_height = inf` | `line_height_base`（无文字）/ 文字总高 + 上下线长 | 使用可见的首选占位尺寸 |
| 有文字且有限高度 | `max_height = 200` | 200（不低于文字最小高度） | clamp 到约束范围 |

Divider 不重写 `set_bounds_internal`，也不依赖父容器二次布局——父容器的
`set_bounds_internal(x, y, w, h)` 传入的尺寸恒等于 `layout()` 返回值。

---

## 6. 与 Flutter 的对比

| 维度 | Flutter | Tiny GUI |
|---|---|---|
| 布局阶段 | 单次布局（constraints → layout → position） | 单次（Phase 1 测量 → Phase 2 flex 分配 → Phase 3 定位） |
| Phase 1 约束 | 子组件收到交叉轴 loose / STRETCH 时 tight 约束 | 相同 |
| 二次 re-layout | 不存在（RenderFlex 单次布局） | 不存在（每子组件每帧 layout 一次） |
| VerticalDivider 高度 | `IntrinsicHeight` / 显式 `SizedBox` 约束 | `layout()` 中根据 `constraints.max_height` 自行决定 |
| Flexible | 通过 `RenderFlex` 的 flex 分配机制 | 同样的按比例分配，每个子组件 layout 一次 |
| SizedBox 固定尺寸 | `tightFor(...).enforce(parent)` | 相同（`manual.enforce(constraints)`） |
| 约束闭合 | `constraints.constrain(size)` | 相同（所有 layout 出口统一 constrain） |

---

## 7. 其他布局容器

### Padding

```python
def layout(self, constraints):
    # 减少约束 → 布局子组件 → 尺寸 + padding → constrain 返回
    child_constraints = BoxConstraints(
        max_width = constraints.max_width - padding_horizontal,
        max_height = constraints.max_height - padding_vertical,
    )
    child_w, child_h = child.layout(child_constraints)
    child.set_bounds_internal(padding_left, padding_top, child_w, child_h)
    return constraints.constrain(child_w + pad_h, child_h + pad_v)
```

### ListView（虚拟滚动）

ListView 是特殊的滚动容器，不支持 STRETCH 交叉轴对齐。子组件按自身尺寸排列，超出视口的部分通过 `scroll_offset` 偏移渲染。水平模式同时支持原生水平滚轮与 Shift+垂直滚轮（自动映射为水平滚动）。

### ScrollView（单子滚动视口）

`ScrollView` 对应 Flutter 的 `SingleChildScrollView`：只有一个 `child`，适合包裹整页内容。

- **视口尺寸**：填满父约束的有限轴；若父约束滚动轴无界，则收缩为内容尺寸（不产生滚动）。
- **子组件约束**：滚动轴收到无界约束（内容可自然增长），非滚动轴仍受视口限制。因此子组件不能依赖滚动轴有界（例如 `Expanded` / `Spacer` 在无界轴下无意义）。
- **滚动偏移**：直接烤进 `child.offset`（与 ListView 一致），绘制与命中都裁剪到视口矩形。
- **滚动条**：overlay 覆盖在视口右缘/底部，不挤占内容空间；`scrollbar_mode` 与 ListView 相同。默认 `THUMB_ONLY` 在白底上颜色较淡，演示/截图场景可用 `ALWAYS`。
- **滚轮**：原生水平增量（倾斜滚轮 / 触控板）优先；Windows 下 Shift+垂直滚轮不会产生水平消息，组件统一把它取反映射为水平增量。垂直模式下 Shift+滚轮不会误触发纵向滚动。
- **双轴滚动**：`scroll_direction="both"` 时两条滚动条都贴在同一个视口的右缘与底缘，右下角自动让位不重叠；普通滚轮控制垂直轴，Shift+滚轮控制水平轴。`both` 模式下子组件两轴均无界，内容需要显式尺寸。`ListView` / `Scrollbar` 仍只接受单轴方向。
- **嵌套滚动**：需要互相独立滚动、各自带滚动条的子区域时，仍可嵌套两个单轴 `ScrollView`。
- **局部滚动**：用 `SizedBox` / `Container` 给 `ScrollView` 一个有界尺寸，即可得到滚动区域。

```python
# 整页滚动：Window 内容区仍然是普通组件树，滚动由 ScrollView 负责
window.add_child(ScrollView(padding=20, child=page_column))

# 水平滚动
ScrollView(scroll_direction="horizontal", child=wide_row)

# 双轴滚动：两条滚动条对齐同一视口
ScrollView(scroll_direction="both", child=large_canvas)
```

### Stack

`Stack` 对所有子组件传入相同的约束（Stack 的自身尺寸）。每个子组件独立计算尺寸，`Positioned` 子组件通过 `top/left/right/bottom` 精确定位。

### 裁剪策略：默认不裁，需要时再裁（`clip_content`）

标准布局容器（`Row` / `Column` / `Flexible` / `Expanded` / `Wrap` / `Align` / `Center` / `Padding` / `SizedBox` / `Container` / `Stack`，以及 `Card` 内容区）默认 `clip_content=False`：

- 子组件画到容器布局矩形之外的部分（Button 点击光晕 / 焦点环、Badge 角标、阴影等）原样可见，不会被父容器截断；
- 容器的 `paint_bounds()` 会并入可见子组件的绘制边界，供视口剔除与分层脏区保守使用；
- 命中仍由各子组件自身决定，视觉外溢不扩大命中。

需要严格边界（叠放裁到容器矩形、圆角表面对齐等）时显式传 `clip_content=True`：

```python
Stack(children=[content, overlay], clip_content=True)   # 只裁子组件绘制到 (0, 0, w, h)
Container(child=child, clip_content=True)                # 不裁自身背景 / 边框 / 阴影
Card(child=body, clip_content=True)                      # 内容区 Stack 裁剪
```

- `clip_content` 是纯绘制期开关：运行期切换只请求重绘、不触发重排；裁剪只作用于子组件绘制，容器自身的装饰（阴影 / 边框）不受影响，`ClipRect` / `ClipPath` 效果器不在限制内。
- `Stack` 的旧参数 / 属性名 `clip_behavior` 保留为等价别名（读写同一存储）；`Card` 也提供同名属性。
- 滚动视口（`ScrollView` / `ListView` / `GridView` / `SplitterPanel`）与 `ClipRect` / `ClipPath` 始终按其自身语义裁剪，不受此开关影响。窗口客户区仍由系统裁剪。
- 若希望内容永远不被外层容器裁掉，除设置 `clip_content=False` 外，还需把内容放进覆盖整窗的 `Overlay` / `AnchoredPanel` 浮层条目，或预留足够的内边距让装饰落在容器内。

### Wrap

`Wrap` 对子组件进行流式布局，当一行放不下时自动换行。支持 `Flexible` / `Expanded` 子组件：行内剩余空间按 `flex` 比例分配，`flex` 子项不额外计入行内 `spacing`（见 `examples/layouts/demo_wrap.py` 的 1:2:1 演示）。

---

## 8. 布局生命周期

```
属性变化 (property.setter)
  → request_layout()
    → 归因到布局脏组（BASE_LAYER / 条目根；分层渲染）
    → Window 收到 WM_PAINT
      → _on_paint()
        → _ensure_layout()
          → 整窗：window.layout(tight_constraints)   ← 结构性变化
          → 部分：OverlayHost.layout_base()          ← 只重排内容区
                  OverlayHost.layout_entry(条目)     ← 只重排该条目
          → 重新定位 anchored 条目 + update_absolute_position(受影响子树)
        → render()                                   ← 只重绘受影响的视觉组
```

### 关键方法

| 方法 | 作用 |
|---|---|
| `layout(constraints)` | 接收约束，计算并返回自身尺寸。容器组件递归调用子组件 |
| `OverlayHost.layout_base()` / `layout_entry(component)` | 条目级布局根入口（内部）：只重排内容区 / 单个条目 |
| `OverlayHost.relayout_anchored_entries()` | 布局后按最新锚点几何重新放置 anchored 条目 |
| `set_bounds_internal(x, y, w, h)` | 设置最终位置和尺寸（父组件调用），同时更新绝对坐标缓存 |
| `get_preferred_size()` | 返回组件无约束时的首选尺寸（用于估算） |
| `request_layout()` | 标记所属布局脏组，触发下次 WM_PAINT |

---

## 9. 迁移速查（0.13 → 0.14）

| 0.13 写法（AntD 布局） | 0.14 写法（Flutter） | 说明 |
|---|---|---|
| `Row(gutter=..., children=[Col(span=...), ...])` | `Row(spacing=.../padding=...)` | 栅格列用 `Expanded` / 固定宽度替代 |
| `Col(span=8, offset=4, child=...)` | `Expanded(flex=..., child=...)` / `SizedBox(width=..., child=...)` | 无 24 栅格系统 |
| `Col(xs=24, md=12, lg=8, ...)` | `LayoutBuilder` / `MediaQuery` 自行选择尺寸 | 响应式需显式计算 |
| `Flex(justify=..., align=..., gap=...)` | `Row` / `Column`（`main_axis_align` / `cross_axis_align` / `spacing`） | Flutter 语义 |
| `Space(children=[...], size=...)` | `Row(spacing=...)` / `Column(spacing=...)` | 间距由容器 `spacing` 提供 |
| `Layout` / `Header` / `Sider` / `Content` / `Footer` | `Column` / `Row` + `Container` 自行组合 | 页面骨架自行搭建 |
| `HBox` / `VBox` | `Row` / `Column` | 恢复 Flutter 命名 |

完整对照见 [MIGRATION_0.14.md](MIGRATION_0.14.md)。

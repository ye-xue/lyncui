# 布局容器契约（src/tiny_gui/ui/layouts）

> 上级契约：[根 AGENTS.md](../../../../AGENTS.md) §5 §19（通用底线与路由）· [ui/AGENTS.md](../AGENTS.md)。本文件承接布局容器细则；本目录内以本文为准，与代码不一致时以代码为准并记录差异。
> 适用：`layouts/`（`row` / `column` / `flexible` / `expanded` / `spacer` / `wrap` / `stack` / `align` /
> `center` / `padding` / `sized_box` / `container` / `scroll_view` / `list_view` / `grid_view` /
> `splitter` / `scrollbar` 及 `_flex_container` / `_virtual_scroll_container`）。

## 1. 单次约束驱动（整个目录的核心前提）

> **Constraints go down. Sizes go up. Parent sets position.**

每个子组件**每帧只 `layout()` 一次**：

```python
child_size = child.layout(child_constraints)        # 1. 约束下传，拿尺寸
child.set_bounds_internal(x, y, w, h)               # 2. 父决定位置（四参数齐全）
return constraints.constrain(total_w, total_h)      # 3. 出口闭合
```

**严禁**：

- 用 `layout()` 返回值再回头改约束重算（那是两趟布局）；
- 在 `render()` 里算尺寸；
- 在 `layout()` 里遍历父链（父链信息应由构造参数或 context 传入）；
- 只设 `offset_x` / `offset_y` 而不设尺寸（依赖父尺寸的子组件会 0×0 渲染）。

## 2. 交叉轴与约束收紧

- **flex STRETCH**：第一遍就必须给子组件传 **tight 交叉轴**约束，不要先松后紧。
- **固定尺寸容器**（`SizedBox` / `Container` 带尺寸）：用 `constraints.additional.enforce(parent)` 取**交集**，
  避免子组件突破父约束。
- **用户尺寸**（`preferred_width` / `preferred_height`）经 `effective_xxx` 在 `get_preferred_size()` 返回，
  **不要**在 `layout()` 里直接读用户参数绕过 `effective_xxx`。

## 3. 测量与分配（内容驱动容器）

- **先测内容，再定分配**：内容驱动容器（Tabs 头、Tag 组、Breadcrumb、Steps）必须先 `get_preferred_size()`
  量真实内容宽，**不得用可用宽度均分代替测量**——均分会把两字标签拉到 250px。
- 放不下时才退**等分兜底**，且必须实现溢出提示（`+N`）。
- 窄宽下放不下可见文本的元素**不绘制**，禁止画空白块。

## 4. 虚拟滚动（唯一允许偏离标准流程的地方）

**例外仅限视口外条目**：

- 视口外：只更新主轴 `offset`，尺寸沿用上一帧（省掉重排成本）。
- 视口内或需重新测量的条目：**必须走标准流程**（`layout()` + `set_bounds_internal()` 全量设置）。
- **禁止**把该例外扩大到可见条目——那会得到陈旧尺寸导致的错位。

## 5. 滚动：偏移必须在 layout 阶段处理

- 滚动偏移**烤进子组件 offset**（layout 阶段），**禁止**新增绘制期平移或 `get_child_offset()`。
- **禁止**在 `find_component_at` 里重复减偏移——命中要与视觉同源，否则点击与画面错位。
- 效果组件（`effects/`）若施加了绘制期变换，必须同步覆写 `find_component_at()`。

## 6. 视口剔除与 paint_bounds

- 容器本身按布局矩形绘制，通常**不需要** `paint_bounds()`。
- 但若容器自身绘制超出布局矩形（阴影 / 分隔线外扩 / 吸附指示条），**必须**重写 `paint_bounds()`。
- 对子树施加绘制期变换的容器置 `_allows_subtree_culling = False`。

### 6.1 裁剪策略：默认不裁，需要时再裁（`clip_content`）

- 标准布局容器（`Row` / `Column` / `Flexible` / `Expanded` / `Wrap` / `Align` / `Center` / `Padding` / `SizedBox` / `Container` / `Stack`，以及 `Card` 内容区）默认 `clip_content=False`：子组件的外溢绘制（点击光晕、焦点环、角标、阴影等）原样可见，容器 `paint_bounds()` 并入可见子组件边界（[`_overflow.py`](_overflow.py) 的 `children_paint_bounds` / `paint_children`）。
- 需要严格边界时显式传 `clip_content=True`：仅把**子组件绘制**裁到容器局部矩形 `(0, 0, width, height)`（`save_clip` / `clip_rect` / `restore_clip` 成对），不裁容器自身的背景 / 边框 / 阴影；此时 `paint_bounds()` 只保留自身矩形（及自身装饰）。
- `Stack` 的旧名 `clip_behavior` 仍作为参数与 property 别名可用（读写同一存储）；新代码统一用 `clip_content`。`Card` 的 `clip_content=True` 作用于内容区内部 Stack。
- 命中不随视觉外溢或裁剪扩大；滚动视口（`ScrollView` / `ListView` / `GridView` / `SplitterPanel`）与 `ClipRect` / `ClipPath` 仍按其自身语义裁剪。

## 7. 效果器的透明代理（effects/ 共用）

包装型组件（`effects/` 的 `_SingleChildEffectBase` 及 `AnimatedProps`）遵循同一条铁律：

```python
def layout(self, constraints):
    if self._child is None:
        self.width, self.height = constraints.constrain(0, 0)
        return (self.width, self.height)
    child_w, child_h = self._child.layout(constraints)   # 父约束原样下传
    self.width, self.height = constraints.constrain(child_w, child_h)
    self._child.set_bounds_internal(0, 0, child_w, child_h)
    return (self.width, self.height)
```

**父约束原样下传**——按自身收缩会让填充型子组件（`Align` / `Container`）没有可用空间。
`disabled` 的效果器在 `find_component_at` 里返回自身并阻断下传（只禁交互，不改布局）。

## 8. 禁止项

- **禁止**在 `layout()` 中调用 `request_layout()`（自我失效循环）。
- **禁止**在布局阶段读 `current_theme` 之外的全局可变状态；主题值动态读，不缓存。
- **禁止**让布局结果依赖 `render()` 的副作用——两者必须可独立调用。
- **禁止**同一次 `layout()` 里对同一子组件调用两次 `layout()` 以求"最终尺寸"。

> 教程见 [GUIDE_layout](../../../../docs/GUIDE_layout.md) · 虚拟滚动与 paint_bounds 见
> [GUIDE_rendering](../../../../docs/GUIDE_rendering.md)。

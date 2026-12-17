# 效果器契约（src/tiny_gui/ui/effects）

> 上级契约：[根 AGENTS.md](../../../../AGENTS.md) §8.3 §18 §19（通用底线与路由）· [ui/AGENTS.md](../AGENTS.md)。本文件承接效果器细则；本目录内以本文为准，与代码不一致时以代码为准并记录差异。
> 适用：`effects/`（`background` / `border` / `clip_path` / `clip_rect` / `disabled` / `opacity` /
> `shadow` / `transform` / `visible`）与共用基类 `_base.py`。

## 1. 布局透明代理（红线 11）

所有单子组件效果器继承 `_SingleChildEffectBase`，其布局契约是**不可改写的前提**：

- **父约束原样下传**给子组件，不收缩、不放大。
- 自身尺寸 = 子组件经 `constraints.constrain()` 后的尺寸。
- 子组件定位到局部 `(0, 0)`，用 `set_bounds_internal(0, 0, w, h)` 四参数齐全。

**为什么不能按自身收缩**：按自身收缩会让填充型子组件（`Align` / `Container`）没有可用空间，
表现为动画或裁剪区域失效。这是历史事故（对齐动画不生效）的根因。

新增效果器**必须**复用或照抄 `_SingleChildEffectBase.layout()`，不要自己写一套。

## 2. 绘制：只覆写 render()

- **只覆写 `render()`，不覆写 `paint()`**——框架的 `paint()` 负责可见性、视口剔除、
  `save → translate(offset) → render → restore`。
- 容器内直接 `child.paint(context)`；**禁止** `child.render(context)`。
- **禁止**在 `render()` 里自己 `save/translate(offset)/restore`——偏移已由 `paint()` 施加。

## 3. paint_bounds 与子树剔除

| 效果器 | 是否超出布局矩形 | 处置 |
|:---|:---|:---|
| `opacity` / `background` / `border` / `clip_rect` / `clip_path` / `visible` | 否 | 无需处理 |
| `shadow` | **是**（阴影外扩） | **必须**重写 `paint_bounds()` 返回含模糊半径的保守边界 |
| `transform` | **是**（旋转 / 缩放后外扩） | 重写 `paint_bounds()`，并置 `_allows_subtree_culling = False` |
| `disabled` | 否 | 仅命中层变化 |

对子树施加绘制期变换的效果器（`transform`）**必须**置 `_allows_subtree_culling = False`，
否则子组件会被错误的视口剔除裁掉。

## 4. 命中与 disabled

- `disabled` 效果器在 `find_component_at` 中**返回自身**并阻断下传——**只禁交互，不改布局、不覆盖语义色**。
- 施加绘制期变换的效果器（`transform` / `clip_path`）**必须**同步覆写 `find_component_at()`，
  把命中坐标反变换回子组件局部空间，保证视觉与点击同源。
- **禁止**只改绘制不改命中——那会出现"看得见点不到"或"点得到看不见"。

## 5. 属性与失效

- 样式参数默认 `None`，经 `effective_xxx` 出口；具体值优先于档位默认。
- **invalidates 判定**：`opacity` / `border_color` 等纯视觉 → `"repaint"`；
  改变子组件可用空间的（不应存在，效果器不改布局）→ 若确实需要，必须先确认不是设计错误。
- 主题值（颜色 / 边框宽）**render 时动态读**，**禁止**在 `__init__` 默认参数或类属性缓存。

## 6. 动画

- `opacity` / `transform` 的动画**只用绘制期属性**，**动画帧禁止 `request_layout()`**（根 §8.7）。
- 需要逐帧变化的 `Animatable` 实现，必须在 `on_animation_frame` 里对本帧变化区域 `request_repaint()`。
- 动效开关 / 时长走 `ui/motion.py`，不自建快照。

## 7. 禁止项

- **禁止**效果器改布局（除透明代理本身的尺寸传导）。
- **禁止**只覆写 `paint()`、只覆写绘制而不覆写命中。
- **禁止**超出布局矩形绘制却不重写 `paint_bounds()`。
- **禁止**对子树施加绘制期变换却不置 `_allows_subtree_culling = False`。
- **禁止**在 `disabled` 时把语义色灰化到不可辨识。

> 坐标与剔除细节见 [GUIDE_rendering](../../../../docs/GUIDE_rendering.md) · 动效见 [GUIDE_animation](../../../../docs/GUIDE_animation.md)。

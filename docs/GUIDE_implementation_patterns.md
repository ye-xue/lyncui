# 实现细节与示例（AGENTS.md 配套）

> 本文承接从 `agents.md` 移出的**代码示例、实现细节与对照表**。
> **规则以 [AGENTS.md](../agents.md) 为准**；本文只解释"怎么做"和"为什么"。
> 相关教程：[GUIDE_layout.md](GUIDE_layout.md)、[GUIDE_animation.md](GUIDE_animation.md)、
> [GUIDE_event.md](GUIDE_event.md)、[GUIDE_overlay.md](GUIDE_overlay.md)、
> [GUIDE_reactive.md](GUIDE_reactive.md)。

---

## 目录

- [4. 响应式属性传递](#4-响应式属性传递)
- [5. 单次约束驱动布局](#5-单次约束驱动布局)
- [6. 主题令牌与组件状态色](#6-主题令牌与组件状态色)
- [7. 平台后端现状](#7-平台后端现状)
- [8. 帧调度与动画实现](#8-帧调度与动画实现)
- [9. 事件处理实现](#9-事件处理实现)
- [10. 参数三层定义示例](#10-参数三层定义示例)
- [11. 属性赋值模式](#11-属性赋值模式)
- [12. Property 定义模式](#12-property-定义模式)
- [13. 浮层宿主模型与生命周期](#13-浮层宿主模型与生命周期)
- [14–16. children / convert_enum / 颜色](#1416-children--convert_enum--颜色)
- [17. effective_xxx 完整示例](#17-effective_xxx-完整示例)
- [18. 坐标、绘制与命中测试](#18-坐标绘制与命中测试)
- [19. 子组件布局完整性](#19-子组件布局完整性)
- [20. 模块依赖与导入源](#20-模块依赖与导入源)
- [21. store 与 resource](#21-store-与-resource)
- [22. on 双语义](#22-on-双语义)
- [23. Context 与 create_selector](#23-context-与-create_selector)
- [0.13 公共 API 收口](#013-公共-api-收口antd-6)
- [Enum 全量与尺寸/语义色解析](#enum-全量与尺寸语义色解析)
- [日志使用示例](#日志使用示例)

---

## 4. 响应式属性传递

**核心原则：组件不自行解析 callable，所有响应式绑定由 `_wrap_property_setter` 自动处理。**

框架通过 `__init_subclass__` 元类机制，在组件类定义时自动包装所有带 setter 的 property。
包装后的 setter 在赋值时自动检测值是否为响应式（Signal/Memo getter），是则创建订阅，
否则直接调用原始 setter。

- 组件构造器中直接对 property 赋值即可（如 `self.text = text`），无需调用额外方法。
- 组件内部实现（如 `_get_text()`、`render()`）**不得**自行判断 `callable()` 并调用，
  这会导致双重解析和不可预期的行为。
- 组件属性只接收两种值：**普通静态值**（`str`、`int` 等）或**响应式对象**
  （Signal/Memo getter）；不接受普通 `lambda` 作为动态值。
- 包装后的 setter 自动区分：响应式值创建订阅并同步初始值，非响应式值直接调用原始 setter。

```python
# ✅ 正确：直接赋值，_wrap_property_setter 自动处理响应式绑定
class Input(Component):
    def __init__(self, value="", ...):
        ...
        super().__init__(**kwargs)
        self.value = value  # 如果 value 是 Signal getter，自动创建订阅
        self.size = size  # 如果 size 是普通值，直接调用原始 setter

# ❌ 错误：组件内部自行判断 callable
def _get_text(self):
    if callable(self.value):
        return str(self.value())  # 组件不应关心这个
    return str(self.value)
```

**自动包装机制原理：**

```
__init_subclass__(cls)                        ← 类定义时自动调用
  → 遍历 cls 所有带 setter 的 property
  → _wrap_property_setter(cls, prop_name, prop_obj)
    → 将原始 setter 替换为包装 setter
    → 包装 setter 逻辑：
      if is_reactive(value):                  ← 自动检测
        旧绑定清理()
        bind(self, prop=value)                ← 创建订阅 + 同步初始值
      else:
        原始 setter(self, value)              ← 普通值直接赋值
```

**运行时动态切换：** 包装 setter 支持运行时在静态值和响应式值之间切换
（如 `comp.text = "静态"` → `comp.text = signal_getter`），旧绑定自动清理，新绑定自动创建。

**Demo 代码规范：**

- Demo 中需要响应式更新的属性，使用 `create_signal()` 创建，将 getter 传给组件。
- 需要响应信号变化的展示，使用 `create_memo()` 派生后把 getter 传给组件
  （如 `Text(text=display)`）。普通 `lambda` 不是响应式值（`is_reactive` 为 False），
  会按静态值存储。
- 不要在 demo 中将普通 `lambda` 作为组件的动态属性值。

### 严禁组件自行处理响应式订阅

所有响应式绑定的判断和处理**必须**只由框架的 `_wrap_property_setter`
（`ui/core.py`）→ `bind()`（`core/binding.py`）管道自动完成。组件内部只接收
最终解析后的普通值。

```
                      ┌─── 框架自动处理，组件无需关心 ────┐
                      │                                    │
self.text = signal_getter                                 │
  → 包装 setter 被触发（由 __init_subclass__ 自动安装）   │
    → is_reactive(value)?  ← 只在包装 setter 中判断       │
      Yes → 旧绑定清理()                                  │
           bind(self, prop=value)  ← create_effect 订阅   │
      No  → 原始 setter(self, value)  → property setter   │
                      │                                    │
                      └────────────────────────────────────┘
                              ↓
          组件 property setter 收到的是纯值（list / bool / str）
          无需关心它来自信号还是静态赋值
```

```python
# ✅ 正确：组件零感知，直接赋值，响应式逻辑由包装 setter 自动处理
class Select(Component):
    def __init__(self, options=None, value=None, **kwargs):
        super().__init__(**kwargs)
        self._selected_label = ""
        self._on_change = on_change
        # 直接赋值，包装 setter 自动处理响应式绑定
        self.options = options
        self.value = value
        self.placeholder = placeholder

    @options.setter
    def options(self, val):
        self._options = self._normalize_options(val)  # val 已是纯 list
        self.request_layout()

# ❌ 错误：组件自行 import is_reactive 并判断
from ...core.reactive import is_reactive

class Select(Component):
    def __init__(self, options=None, **kwargs):
        if is_reactive(options):              # ❌ 组件不应做这个判断
            self._options = options()
            self._raw_signal = options         # ❌ 组件不应持有信号引用
            self.create_effect(lambda: ...)    # ❌ 组件不应在属性绑定中调用 create_effect
        else:
            self._options = options

    @options.setter
    def options(self, val):
        if is_reactive(val):                  # ❌ setter 也不应做此判断
            ...
```

**禁止清单：**

| 禁止行为 | 说明 |
|:---|:---|
| `from ...core.reactive import is_reactive` | 组件不应导入响应式判断函数 |
| `if is_reactive(value):` | 只有 `ui/core.py` 的 `_wrap_property_setter` 和 `core/binding.py` 的 `bind` 可以做这个判断 |
| `self.create_effect(...)` 用于属性绑定 | 属性绑定由框架自动处理；`on_mount` 中创建生命周期副作用是允许的 |
| `self._raw_xxx_signal = signal` | 组件不应持有原始信号引用 |
| `self._reactive_xxx = True` | 普通组件不应追踪"是否响应式"的状态（控制流组件除外） |

**`self.create_effect()` 的两种使用场景：**

| 场景 | 是否允许 | 说明 |
|:---|:---|:---|
| **属性绑定**（替代 `_wrap_property_setter` 的功能） | ❌ 禁止 | 框架已自动处理，组件不应重复创建 |
| **生命周期副作用**（`on_mount` 中监听外部数据、日志等） | ✅ 允许 | `Component.create_effect()` 会自动绑定到组件生命周期，卸载时自动清理 |

```python
# ✅ 正确：on_mount 中创建生命周期副作用
class CounterComponent(Column):
    def on_mount(self):
        self.create_effect(lambda: self._on_count_change())
```

**例外：控制流组件（Switch / Match / Show / For）**

控制流组件的直接子组件列表随响应式条件变化而**增删重建**，这是框架级的行为，
不属于普通组件的属性绑定范畴。这些组件的响应式子组件重建使用 `create_effect`
是正确的；它们也使用 `self._is_reactive` 标记自身状态，这是合理的框架内部实现。

---

## 5. 单次约束驱动布局

> 黄金规则：**Constraints go down. Sizes go up. Parent sets position.**
> 完整布局教程见 [GUIDE_layout.md](GUIDE_layout.md)。

### 5.1 单次布局（Row / Column）

```
┌─ Phase 1: 测量（Measure）────────────────────────────┐
│  对所有非 flex 子组件：                                 │
│    child.layout(loose_cross_axis_constraints)          │
│      → 交叉轴约束第一遍即为最终约束：                     │
│        STRETCH：cross_min == cross_max（tight）         │
│        其他对齐：cross_min = 0（loose）                 │
│      → 子组件返回的尺寸即最终尺寸                         │
│                                                        │
│  max_child_cross = max(所有子组件交叉轴尺寸)             │
├───────────────────────────────────────────────────────┤
│  Phase 2: 布局 flex 子组件（单次）                      │
│  按 flex 比例分配剩余主轴空间，每个子组件 layout 一次      │
├───────────────────────────────────────────────────────┤
│  Phase 3: 定位（Position）                             │
│  根据 cross_axis_align 计算交叉轴位置                   │
│  child.set_bounds_internal(x, y, w, h)                 │
│    → 位置 = 父组件决定；尺寸 = layout() 返回值            │
└───────────────────────────────────────────────────────┘
```

- 每个子组件每帧只 `layout()` 一次，深层嵌套成本 O(depth) 而非 O(2^depth)。
- STRETCH 在 Phase 1 直接传 tight 交叉轴约束，**不做任何事后 bounds 覆盖**。
- 交叉轴无限（`max == inf`）时 STRETCH 退化为 loose（无法 tight）。
- 组件在 `layout()` 中根据 `constraints.max_height` 决定交叉轴尺寸，不依赖父容器状态。
- 需要"撑满兄弟高度"的组件（如 `Divider`）必须自行处理约束：有限交叉轴时填满，
  无限约束时用自身首选尺寸，**不得依赖父容器二次布局**。

### 5.2 组件布局行为分类

| 分类 | 典型组件 | 布局策略 |
|:---|:---|:---|
| **Flex 容器** | Row, Column | 单次：测量 → flex 分配 → 定位 |
| **约束传递** | Container, Padding | 减少约束 → 布局子组件 → 加回 margin/padding |
| **叠加布局** | Stack | 统一约束 → 先布局非 Positioned → 再布局 Positioned；LOOSE 尺寸取子组件最大值，EXPAND 填满约束 |
| **流式布局** | Wrap | 单阶段：测量子组件 → 分行 → 定位 |
| **网格布局** | GridView | 单阶段：tight 列宽 → 测量子组件 → 定位 |
| **滚动容器** | ListView | 虚拟/普通：按主轴排列，交叉轴宽度固定 |
| **叶子组件** | Text, Button, Divider | 根据约束和内容直接计算尺寸 |

### 5.3 BoxConstraints 与调用链

```python
class BoxConstraints:
    tight(w, h)     # min==max，子组件必须精确为此尺寸
    loose(w, h)     # min==0, max==N，子组件最大不超过 N
    expand()        # min==0, max==inf，子组件可以任意大
    constrain(w, h) # 将尺寸 clamp 到约束范围内
    enforce(other)  # 将自身 min/max 各自 clamp 到 another 约束范围（交集）
```

```
Window._on_paint()
  → window.layout(BoxConstraints.tight(window_w, window_h))
    → child.layout(child_constraints)
      → Row.layout()                        ← Phase 1/2: 每个子组件 layout 一次
      → child.set_bounds_internal(x,y,w,h)  ← Phase 3: 定位（尺寸 = layout 返回值）
    → update_absolute_position(force=True)
    → render()
```

### 5.4 尺寸计算优先级

用户显式设置的 `width`/`height` 通过 `get_preferred_size()` 在 `layout` 阶段参与
约束计算，而非在 `set_bounds_internal` 中事后覆盖：

```
用户设置 width/height
       ↓
get_preferred_size()  ← 返回用户设定值（通过 effective_xxx 属性）
       ↓
layout(constraints)   ← 在约束范围内选择尺寸：
│                      final = max(min_constraint, min(pref, max_constraint))
│                      self.width = final_w
│                      self.height = final_h
       ↓
set_bounds_internal(offset_x, offset_y, width, height)
                       ← 父组件分配的位置和尺寸
                       ← 子组件直接接受，不做任何修改
```

**`set_bounds_internal` 原则：由父组件调用，子组件直接接受，不做任何修改。**

```python
# ✅ 正确：子组件不重写 set_bounds_internal，直接使用基类实现

# ❌ 错误：子组件在 set_bounds_internal 中修改父组件的决定
def set_bounds_internal(self, offset_x, offset_y, width, height):
    pref_width, pref_height = self.get_preferred_size()
    final_width = min(pref_width, width)  # 子组件否决了父组件的分配
    super().set_bounds_internal(offset_x, offset_y, final_width, final_height)
```

子组件修改 `set_bounds_internal` 参数的后果：

1. 父组件的布局计算失效（如 Row/Column 的对齐逻辑）；
2. 组件无法被 SizedBox 等容器强制约束；
3. 嵌套布局中的尺寸不一致。

**用户设定的 `width`/`height` 如何生效？**

```python
# Button 的 effective_height 优先返回用户设定值
@property
def effective_height(self) -> int:
    if self._height is not None:
        return self._height  # 用户设定值
    return control_metrics(self._size)['height']  # 共享三档映射（AGENTS.md §10）

# get_preferred_size 使用 effective_height
def get_preferred_size(self):
    button_height = self.effective_height  # 已包含用户设定值
    return (button_width, button_height)

# layout 在约束范围内选择尺寸
def layout(self, constraints):
    pref_w, pref_h = self.get_preferred_size()
    self.width = max(constraints.min_width, min(pref_w, constraints.max_width))
    self.height = max(constraints.min_height, min(pref_h, constraints.max_height))
    return (self.width, self.height)
```

与 Flutter 的 `SizedBox` → `BoxConstraints.tightFor(...)` →
`additional.enforce(parentConstraints)` → `child.layout(...)` 机制一致。

---

## 6. 主题令牌与组件状态色

> 模型裁决见 [ADR 0006](adr/0006-theme-token-layers.md)。

### 6.1 四层模型

```text
SeedTokens（颜色 / 尺寸种子 + components 组件覆盖）
    │  generate（AntD generate / darkAlgorithm）
    ▼
Map tokens（X_bg / X_bg_hover / X_border / X_border_hover / X_hover /
            X_active / X_text_hover / X_text / X_text_active + 中性 map token）
    │  curate
    ▼
Alias tokens（Theme 公开集合：5 基色 / 中性语义 / 字号 / 行高 / 圆角 /
              spacing / 阴影 / 动画 / 断点）
    │  resolve
    ▼
Component tokens（ui/_component_tokens.py 颜色 + ui/_metrics.py 尺寸/间距）
    │
    ▼
组件 render() / layout()
```

| 层 | 归属 | 谁可以读 |
|:---|:---|:---|
| Seed | `SeedTokens` | 主题内部 |
| Map | `Theme` 的 `X_bg` / `X_hover` … | 仅 `_component_tokens.py` / `_semantic_colors.py` / `_metrics.py` |
| Alias | `Theme` 公开集合（`primary` / `text` / `font_size_*` / `spacing_*` …） | 组件可直接读（无组件级语义时） |
| Component | `_component_tokens.py` / `_metrics.py` | 组件唯一入口 |

**规则：**

- 组件颜色一律走 `button_colors` / `tag_colors` / `alert_colors` 等 resolver；
  尺寸/间距一律走 `control_metrics` / `tag_metrics` / 标量 metrics。
- **Map 可覆盖不可读**：`SeedTokens.overrides` 可覆盖 `primary_bg` 等 token；
  组件不得 `getattr(theme, f"{prefix}_...")` 拼名读取。
- resolver / metrics 显式接收 `theme` 或按当前 `Theme` identity 缓存；主题切换后重新解析。
- 选中面统一 `primary_bg`（AntD `colorPrimaryBg`）。

### 6.2 AntD 默认种子与 map token

默认种子采用 Ant Design v6：`#1677ff` / `#52c41a` / `#faad14` / `#ff4d4f`，
`info` 同 `primary`。色板由 `theme/palette.py` 移植 `@ant-design/colors` v8 与
`darkAlgorithm`；参考值见 `tests/theme/antd_reference_data.py`（antd 6.6.8）。

| 角色 | light（primary） | dark（primary） |
|:---|:---|:---|
| `primary` | `#1677ff` | `#1668dc` |
| `primary_bg` | `#e6f4ff` | `#15325b`（dark = `primary_border`） |
| `primary_bg_hover` | `#bae0ff` | `#15417e` |
| `primary_border` | `#91caff` | `#15325b` |
| `primary_border_hover` | `#69b1ff` | `#15417e` |
| `primary_hover` | `#4096ff` | `#3c89e8` |
| `primary_active` | `#0958d9` | `#1554ad` |
| `text` | `rgba(0,0,0,0.88)` | `rgba(255,255,255,0.85)` |
| `bg_container` | `#ffffff` | `#141414` |
| `bg_elevated` | `#ffffff` | `#1f1f1f` |
| `border` | `#d9d9d9` | `#424242` |
| `fill_tertiary` | `rgba(0,0,0,0.04)` | `rgba(255,255,255,0.08)` |

- 自定义种子：`SeedTokens(color_primary=...)` 仍可用，全部 map token 按同一算法派生。
- 自定义 `color=` 路径：`make_variants(base, theme=...)` 返回
  `bg/bg_hover/border/border_hover/hover/active/text_hover/text/text_active`。
- 暗色主题中性基色为 AntD darkAlgorithm 默认的 `#000000` / `#FFFFFF`：
  `SeedTokens(is_dark=True)` 未显式给出 `color_bg_base` / `color_text_base`
  时自动派生，才能得到 `bg_container #141414` / `bg_elevated #1F1F1F`；
  自定义暗色底/字色时显式传入即可。

### 6.3 组件状态矩阵（新增/改组件必须遵循）

| 组件 | 常规 | 悬停 | 点击 | 禁用 |
|:---|:---|:---|:---|:---|
| Button 实底 DEFAULT | `bg_container` / `border` / `text` | `bg_container` / `primary_hover` / `primary_hover` | `bg_container` / `primary_active` / `primary_active` | `fill_tertiary` / `border_disabled` / `text_disabled` |
| Button 实底 类型X | `X` / `X` / `white` | `X_hover` / `X_hover` / `white` | `X_active` / `X_active` / `white` | `X_border` / `X_border` / `white` |
| Button plain 类型X（扩展） | `X_bg` / `X_border` / `X` | `X` / `X` / `white` | `X_active` / `X_active` / `white` | `X_bg` / `X_border` / `text_disabled` |
| Button only_text | 无底 / `text` 或 `X` | `fill_tertiary` / 文字不变 | `fill_secondary` / 文字不变 | 无底 / `text_disabled` |
| Tag（默认） | `X_bg` / `X_border` / `X` | 关闭钮：`X` 圆底 + 白图标 | 圆底加深 20% | — |
| Tag `light=True`（扩展） | `bg_container` / `X_border_hover` / `X` | 同左 | 同左 | — |
| Tag `dark=True`（扩展） | `X` / `X` / `white` | 关闭钮：`X_hover` | 圆底加深 | — |
| Alert | `X_bg` / `X_border` / `X` | — | — | — |
| Text | DEFAULT → `text`，类型 → 语义色 | — | — | — |
| Select / Menu / Tree | 选中 `primary_bg` + `primary`；悬停 `fill_tertiary` | | | |
| Tabs | 激活 `primary`；悬停 `primary_hover`；指示条 `primary` | | | |
| Pagination | 激活 border/text `primary`；悬停 border/text `primary` | | | |
| Checkbox / Radio | 选中 `primary`；选中悬停 `primary_hover`；禁用 `fill_tertiary` + `text_disabled` | | | |
| Switch | 开 `primary` / 悬停 `primary_hover`；关 `text_quaternary` / 悬停 `text_tertiary`；禁用 65% alpha | | | |
| Slider | rail `fill_tertiary`；handle `primary`（静止 `bg_container`） | | | |
| Input / DatePicker | hover border `primary_hover`；focus border `primary`；禁用 `fill_tertiary` + `text_disabled` | | | |
| Message / Notification / Modal | 语义 icon `X`；表面 `bg_elevated`；边框 `border_secondary` / `border` | | | |

按钮/标签/警告的状态色统一由 `ui/_component_tokens.py` 解析；自定义 `color`
按同一 AntD 色板现算，不在组件内拼 token 名。

### 6.4 组件 token 命名与覆盖

| 类别 | 语法 | 示例 |
|:---|:---|:---|
| 颜色 Map / Alias | `{part}_{element}_{state?}` | `primary_bg_hover`、`text_secondary`、`border` |
| 颜色 Component | schema 内平铺 `{role}_{element}_{state?}` | `ButtonColors.bg_hover`、`TagColors.close_hover_bg` |
| 尺寸/间距 Alias | `spacing_{size}` / `{family}_{size}` | `spacing_sm`、`font_size_base`、`border_radius_sm` |
| 尺寸/间距 Component | schema 内平铺 `{part?}_{dimension}_{size?}` | `height`、`padding_x`、`close_size`、`item_height` |

```python
# 颜色：resolver 显式接收 theme
from .._component_tokens import button_colors
colors = button_colors(
    theme_manager.current_theme,
    self.type,
    custom_color=self.color,
    plain=self.plain,
    only_text=self.only_text,
    state=state,          # disabled > active > hover > normal 由组件判定
)

# 尺寸/间距：metrics 按 size 三档解析
from .._metrics import control_metrics, tag_metrics
height = control_metrics(self.size, component="Button")["height"]
tag_h = tag_metrics(self.size)["height"]
```

**组件级覆盖：**

```python
SeedTokens(
    components={
        "Button": {"bg": "#1677ff", "height": 40, "padding_x": 20},
        "Tag": {"height": 24},
        "Alert": {"padding_v": 4},
    }
)
```

- 优先级：**实例参数 > 组件覆盖 > size 档位 / 组件 schema 默认**。
- 颜色接受 `Color` 或 `"#RRGGBB"`；尺寸接受 `int` / `float`（非 bool、有限、≥ 0）。
- 未知组件 / key / 类型抛 `ValueError`；校验由 `theme_manager.set_component_validator`
  （`ui/__init__.py` 注册）与 resolver / metrics 兜底共同完成。

**多 schema 组件（Phase 0）**：`components` 的 key 是**消费该 schema 的组件名**。
`COMPONENT_METRICS_SCHEMAS` 登记每个组件实际读取的 schema 并集，校验器按并集放行；
组件消费时 `_table(schema, component)` 只合并本 schema 的 key，因此一份覆盖会落到
组件真正读取的每个 schema（例：`Button.loading_gap` 落 `button`，`Button.height` 落 `control`）：

| 组件 | 覆盖名 | 可覆盖 schema（并集） |
|:---|:---|:---|
| Button | `Button` | `control` + `button`（`loading_gap` / `loading_icon_size`） |
| Segmented | `Segmented` | `segmented` + `control`（`font_size` 走 control） |
| TreeSelect | `TreeSelect` | `tree_select` + `control`（触发器 `height` / `font_size` / `padding_x`） |
| Console | `Console` | `console` + `control`（「跳到最新」按钮几何） |
| Skeleton | `Skeleton` | `skeleton` + `control`（SkeletonButton / SkeletonInput 高度） |

**没有独立 schema 的公开组件名**（Phase 0.2 / Phase 3 收口）：校验器给出明确替代入口，
不静默接受无效覆盖；`COMPONENT_METRICS_ALIASES` 是唯一清单，`COMPONENT_METRICS_PENDING`
在 Phase 3 已清空（`Svg` / `Spin` / `SimpleLoading` / `DotLoading` / `ModalMask` 均补了
真实 schema）。

| components 中写的名字 | 行为 | 应写 |
|:---|:---|:---|
| `CheckboxGroup` / `RadioGroup` / `RadioButton` | 复用父组件 metrics | `Checkbox` / `Radio` |
| `CheckableTag` | 复用 Tag 颜色 / metrics | `Tag` |
| `StatisticCountdown` | 复用 Statistic metrics | `Statistic` |
| `RangePicker` | 复用 DatePicker 的 picker schema | `DatePicker` |

- `InputNumber` 自己的 schema 只有 `stepper_width`；`height` / `font_size` / `padding_x`
  等控件几何由内部 `Input` 提供，写 `components={"Input": {...}}`（写 `InputNumber.height`
  会得到指向 `Input` 的错误提示）。
- `Notification.padding_right` 已废弃为 `group_right` 的别名（组件一直只读 `group_right`）；
  新代码只写 `group_right`，旧配置仍可用。

#### 6.4.1 ComponentToken 层与 pilot 公开子集（Phase 1）

Phase 1 在「扁平 metrics + 4 个颜色 schema」之上补了统一的 **ComponentToken 解析层**
（`docs/PLAN_component_token_system.md` Phase 1），试点组件 Button / Input / Card /
Table / Select 的公开视觉值都有稳定 token key：

| 层 | 位置 | 职责 |
|:---|:---|:---|
| 元数据 | `ui/_token_meta.py` | `TokenMeta(kind, invalidates, public, stability)` + `TOKEN_META`（pilot 全量登记） |
| 尺寸 / 字号 / 圆角默认 | `ui/_metrics.py` `_build(theme)` | 从 Alias 派生（`spacing_*` / `font_size_*` / `border_radius_*`），紧凑主题自动跟随 |
| 颜色默认 | `ui/_component_tokens.py` `prepare_component_colors()` | `InputColors` / `CardColors` / `TableColors` / `SelectColors`（零视觉迁移） |
| 解析入口 | `ui/_metrics.py` | `build_component_tokens()` → `apply_component_overrides()` → `resolve_component_tokens()` |

```python
from .._metrics import resolve_component_tokens, select_tokens

tokens = select_tokens(self.size)      # 默认 → theme.components（只读 Mapping）
radius = int(tokens["border_radius"])
bg = tokens["option_selected_bg"]      # Color

# 通用入口（任意组件名 + size）
resolved = resolve_component_tokens("Table", self.size)
```

- **先派生、后覆盖**：`build_component_tokens()` 纯派生（不含 `theme.components`），
  `apply_component_overrides()` 只做最终值 merge，不重算依赖 token。
- **优先级**：显式实例参数 > `theme.components[组件]` > 派生默认。
- **状态矩阵组件**（Button / Tag / Alert / Result）的颜色依赖 variant / state，仍由
  `button_colors()` 等 resolver 解析；`resolve_component_tokens()` 返回它们的几何 token。
- **迁移期**：`TOKEN_META` 的 `public=False` 只作标注，校验器仍接受 schema 全量 key；
  收紧到 public 子集在后续批次。新增公开 key 必须补 `TOKEN_META` 与
  `tests/theme/test_component_tokens_phase1.py`。
- 组件读取纪律：pilot 的公开 token 不再直读 Alias（静态断言见同文件
  `test_public_tokens_have_no_direct_alias_reads`）；共享语义（`primary` / `error` /
  `warning` / `white` / 文本语义）仍可直接读主题。

#### 6.4.2 Phase 2：高价值组件 token 与公开子集

Phase 2 把 ComponentToken 层从 5 个试点扩到 20 个组件，并补齐 3 个全局 token
（`docs/PLAN_component_token_system.md` Phase 2）：

| 层 | Phase 2 落地 |
|:---|:---|
| 全局 token | `Theme.line_width` / `line_width_bold` / `font_weight_normal` / `medium` / `strong` / `bold` |
| 颜色 schema | Menu / Tabs / Modal / Drawer / Message / Notification / Steps / Timeline / Pagination / Tree / Upload / Transfer / Chart / Image / PreviewGroup / Fullscreen（静态颜色表 `_STATIC_COLOR_DEFAULTS`） |
| 尺寸 / 字号 | 上列组件 + Table 扩展；默认值全部在 `_build(theme)` 中由 Alias 派生 |
| 缺失 schema | Form / FormItem / FormList / Image / PreviewGroup / Fullscreen 从 `COMPONENT_METRICS_PENDING` 移入真实 schema |
| 解析缓存 | `resolve_component_tokens()` 按 `(theme identity, component, size)` 缓存；切主题自动重建 |

**公开 token 表**（`public` 由列分组表达；`internal` 只给组件内部 / 非契约）：

| 组件 | 颜色 token | 尺寸 / 字号 token（public） | internal |
|:---|:---|:---|:---|
| Menu | `bg` `panel_bg` `panel_border` `item_color` `item_hover_bg` `item_selected_bg` `item_selected_color` `item_disabled_color` `item_danger_color` `item_danger_hover_bg` `divider` `arrow` `shortcut` `shortcut_disabled` | `item_height` `item_pad_x` `bar_pad_x` `bar_gap` `icon_gap` `icon_slot` `shortcut_gap` `hover_inset` `item_margin_y` `indent` `base_indent` `bar_item_min_width` `popup_min_width` `popup_max_width` `arrow_size` `divider_height` `font_size` `shortcut_font_size` `item_border_radius` `panel_border_radius` `divider_width` `indicator_height` | `font_weight` `selected_font_weight` |
| Tabs | `card_bg` `card_bg_active` `card_border` `item_color` `item_selected_color` `item_hover_color` `item_disabled_color` `close_color` `close_hover_color` `add_bg` `add_bg_hover` `add_color` `add_color_hover` `ink` | `tab_height` `indicator_height` `gap` `card_gap` `card_padding_x` `icon_gap` `extra_gap` `add_button_width` `min_tab_width` `font_size` `card_border_width` `card_border_radius` `close_icon_size` `close_gap` `add_icon_size` | `font_weight` `selected_font_weight` |
| Modal | `bg` `title` `content` `close` `close_hover` `close_pressed` `mask` | `width` `padding_v` `padding_h` `header_gap` `title_icon_gap` `content_gap` `footer_gap` `close_size` `title_font_size` `content_font_size` `icon_size` `border_radius` | — |
| Drawer | `bg` `title` `close` `close_hover` `border` `mask` | `width` `large_width` `padding_h` `padding_v` `footer_padding_v` `header_height` `close_size` `close_gap` `title_font_size` `border_radius` `border_width` | `title_weight` |
| Message | `bg` `text` `close` | `top` `padding_x` `padding_y` `icon_gap` `item_gap` `stack_peek` `max_width` `edge_margin` `border_radius` `font_size` `icon_size` `close_size` | — |
| Notification | `bg` `title` `text` `close` `close_hover` | `width` `padding_top` `padding_bottom` `padding_left` `icon_size` `close_size` `group_left` `group_right` `desc_gap` `close_inset` `item_gap` `stack_gap` `title_font_size` `text_font_size` `desc_line_height` `border_radius` | `title_weight` `text_weight` |
| Steps | `finish_bg` `finish_text` `active_border` `wait_bg` `wait_text` `title` `title_hover` `description` `line` | `step_height` `circle_radius` `step_width` `preferred_height` `circle_gap` `title_gap` `desc_gap` `line_gap` `vertical_text_gap` `vertical_width` `check_size` `number_size` `icon_slot` `title_font_size` `desc_font_size` `number_font_size` `line_width` `active_border_width` `check_line_width` | `title_weight` `number_weight` `desc_weight` |
| Timeline | `tail` `dot` `title` `content` `time` | `dot_radius` `left_margin` `content_gap` `item_gap` `line_width` `row_gap` `min_height` `title_font_size` `content_font_size` `time_font_size` `dot_offset_y` | `title_weight` `content_weight` `time_weight` |
| Pagination | `item_bg` `item_border` `item_color` `item_active_color` `item_hover_color` `item_disabled_color` `total_color` `widget_color` | `btn_size` `font_size` `gap` `simple_label_pad` `total_gap` `jump_gap` `extra_gap` `arrow_size` `size_select_width` `jump_input_width` `border_width` `item_border_radius` | `font_weight` `active_font_weight` |
| Tree | `text` `selected_color` `disabled_text` `arrow` `hover_bg` `selected_bg` `check_border` `check_border_disabled` `check_bg` `check_mark` | `indent` `search_pad_y` `search_height` `text_gap` `checkbox_gap` `checkbox_size` `arrow_size` `row_height` `font_size` `item_border_radius` `checkbox_radius` `check_border_width` `check_mark_width` | `font_weight` |
| Upload | `drop_bg` `drop_bg_hover` `drop_border` `drop_border_hover` `text` `row_bg` `progress_track` `remove_bg` `remove_bg_active` `remove_color` `remove_color_active` `error` `success` `primary` | `drop_height` `row_height` `pad` `row_padding_x` `row_padding_y` `status_width` `bar_width` `bar_height` `remove_size` `row_gap` `font_size` `row_font_size` `row_text_line_height` `border_width` `row_border_radius` `remove_icon_size` `remove_icon_width` | `font_weight` |
| Transfer | `panel_bg` `panel_border` `header_bg` `title` `item_color` `item_disabled` `item_selected_bg` `item_selected_color` `item_hover_bg` `check_border` `check_bg` `check_mark` `track` `thumb` `button_bg` `button_bg_disabled` `button_icon` `button_icon_disabled` | `header_height` `item_height` `header_padding_x` `check_padding_x` `label_offset_x` `scrollbar_margin` `gap_width` `scrollbar_width` `check_size` `button_size` `font_size` `panel_border_width` `border_radius` `check_border_width` `track_width` `title_offset_y` `thumb_min_size` | `header_font_weight` `item_font_weight` |
| Chart | `background` `grid` `axis_text` `title` `subtitle` `legend_text` `label_text` `label_text_inverse` `reference` | `title_height` `subtitle_height` `legend_height` `x_axis_height` `y_label_gap` `axis_top_margin` `char_width` `paint_margin` `legend_swatch_size` `legend_swatch_radius` `legend_gap` `legend_item_gap` `legend_padding_y` `title_padding_y` `subtitle_padding_y` `x_label_gap` `background_radius` `bar_radius` `title_font_size` `subtitle_font_size` `axis_font_size` `legend_font_size` `grid_width` `axis_width` | `axis_font_weight` `legend_font_weight` `label_font_weight` `title_font_weight` `subtitle_font_weight` |
| Table（Phase 2 扩展） | 同 Phase 1 13 色 | Phase 1 + `surface_border_radius` `cell_line_height` `focus_ring_radius` `header_indicator_radius` `selection_check_radius` `sort_number_font_size` `edit_error_font_size` | 同 Phase 1 |
| Form | — | `spacing` `padding` `label_width`（`0` = 标签在控件上方） | — |
| FormItem | — | `label_gap` `body_gap` `help_gap` `horizontal_gap` | — |
| FormList | — | `spacing` | — |
| Image | `placeholder_bg` `border` | `border_width` | — |
| PreviewGroup | `preview_text` `preview_operation_bg` `preview_operation_bg_hover` `preview_operation_color` `preview_operation_color_disabled` | `thumb_width` `thumb_height` `spacing` `border_radius` `preview_gap` `preview_row_gap` `preview_control_size` `preview_control_icon_size` `preview_control_margin` `preview_footer_offset` `preview_image_max_height_ratio` | — |
| Fullscreen | `bg` | `close_size` `corner_margin` | — |

- **默认来源**：颜色默认值来自 `_component_tokens._STATIC_COLOR_DEFAULTS`（Alias 名或
  `surface_colors()` 派生）；尺寸 / 字号默认值来自 `_metrics._build(theme)` 的
  `_phase2_tokens`（`spacing_*` / `font_size_*` / `border_radius_*` / `line_width*` /
  `font_weight_*`），默认值与迁移前字面量一致（零视觉迁移）。
- **状态**：以上 key 均为 `stable`；`internal` 列 `public=False`（迁移期校验器仍接受，
  但非公开契约）。
- **覆盖**：与 Phase 1 相同——`SeedTokens(components={"Steps": {"title_font_size": 18}})`
  或 `Theme(overrides=...)`；显式实例参数仍优先于组件 token。
- **测试**：`tests/theme/test_component_tokens_phase2.py`（238 例，3 例无颜色
  token 的组件跳过颜色覆盖）覆盖 meta、覆盖、读取层、主题 / compact / 缓存、字面量扫描。

```python
# 单组件覆盖（组件 token）
SeedTokens(components={
    "Steps": {"title_font_size": 18, "line_width": 3},
    "Menu": {"item_selected_bg": "#E6F4FF"},
    "Chart": {"axis_font_size": 11, "grid": "#F0F0F0"},
})

# 全局排版 / 描边（影响所有消费方）
SeedTokens(overrides={"line_width": 2, "font_weight_strong": 600})
```

#### 6.4.3 Phase 3：剩余组件 token 与公开子集

Phase 3 把 ComponentToken 层从 20 个组件扩到**全部公开组件**：`TOKEN_META` 不再有
「有 schema 无 meta」的组件，`COMPONENT_METRICS_PENDING` 清空
（`docs/PLAN_component_token_system.md` Phase 3.1）：

| 层 | Phase 3 落地 |
|:---|:---|
| 元数据 | `TOKEN_META` 全量覆盖：显式登记 + `_fill_missing_meta()` 自动补缺（`*_font_size` → font，`*_weight` → internal size，其余 → size）；新增 schema key 不需要两处维护 |
| 颜色 schema | Checkbox / Radio / Switch / Slider / Rate / Progress / Segmented / Avatar / Badge / Collapse / Divider / Carousel / Empty / Icon / Scrollbar / Skeleton / Breadcrumb / Tooltip / Popover / Splitter（+ `Svg` / `Spin` / `SimpleLoading` / `DotLoading` / `ModalMask`）；Dropdown 沿用 Menu 同色板，保留独立 `components["Dropdown"]` 覆盖入口 |
| 尺寸 / 字号 | 上列组件补圆角 / 描边 / 字号 / 字重 / 内边距；默认值全部在 `_build(theme)` 中由 Alias 派生；Dropdown 消费独立 `dropdown` schema（对齐 antd Dropdown 32px 紧凑菜单），不再复用 `menu` schema |
| 组件读取 | 上列组件改为读 `resolve_component_tokens()`；剩余直读 Alias 只限共享语义（派生字号 / 焦点环 / 圆角几何），由静态预算锁住 |
| 测试 | [tests/theme/test_component_tokens_phase3.py](../tests/theme/test_component_tokens_phase3.py)：meta 全覆盖 × 覆盖解析 × 读取层 × 主题 / compact / 快照 × raw style × 直读预算 |

**公开 token 表**（颜色 + 尺寸 / 字号；`internal` 列只给组件内部用）：

| 组件 | 颜色 token | 尺寸 / 字号 token（public） | internal |
|:---|:---|:---|:---|
| Checkbox | `bg` `border` `border_hover` `check_mark` `checked_bg` `checked_bg_hover` `disabled_bg` `disabled_border` `disabled_mark` `label` `label_disabled` | `border_radius` `border_width` `box_size` `font_size` `label_gap` | — |
| Radio | `bg` `border` `border_hover` `checked_bg` `checked_bg_hover` `dot` `dot_hover` `disabled_bg` `disabled_border` `disabled_dot` `label` `label_disabled` `button_bg` `button_bg_hover` `button_bg_active` `button_border` `button_text` `button_checked_bg` `button_checked_bg_active` `button_checked_text` `button_disabled_bg` `button_disabled_border` `button_disabled_checked_bg` `button_disabled_text` | `border_radius` `border_width` `dot_size` `font_size` `label_gap` | — |
| Switch | `track` `track_hover` `track_checked` `track_checked_hover` `thumb` `inner_text` `loading_icon` `label` `label_disabled` | `border_radius` `border_width` `font_size` `height` `label_gap` `thumb_size` `width` | — |
| Slider | `rail` `track` `thumb_bg` `thumb_border` `mark` `mark_label` `value_text` `disabled_rail` `disabled_thumb` | `font_size` `mark_font_size` `thumb_border_width` `thumb_size` `track_height` `value_gap` `value_text_width` | — |
| Rate | `star` `star_void` | `border_radius` `border_width` `gap` `star_size` | — |
| Progress | `bg` `remaining` `text` | `bar_height` `circle_size` `info_gap` `info_pad` | — |
| Segmented | `track_bg` `track_bg_disabled` `item_hover_bg` `thumb_bg` `thumb_shadow` | `track_border_radius` `item_border_radius` `border_width` + control schema（height / padding）；`font_size` 走 control | — |
| Avatar | `bg` `text` | `border_radius` `size` | `text_weight` |
| Badge | `bg` `text` `ring` | `count_size` `dot_size` `font_size` `offset` `padding` `text_width_ratio` | `font_weight` |
| Collapse | `header_bg` `header_bg_hover` `header_bg_disabled` `header_text` `header_text_disabled` `arrow` `border` | `header_height` `header_font_size` `border_radius` `border_width` `arrow_size` `text_pad_x` 等 | `header_font_weight` |
| Divider | `line` `title` | `line_width` `title_font_size` `plain_title_font_size` `margin_*` `dash_*` | `title_font_weight` `plain_title_font_weight` |
| Carousel | `arrow` `arrow_active` `indicator` `indicator_hover` `indicator_active` | `arrow_size` `dot_size_active` `dot_size_inactive` `dot_gap` `indicator_offset` | — |
| Empty | `bg` `border` `graphic` `description` `details` | `icon_size` `padding` `gap` `description_font_size` `details_font_size` `border_width` `graphic_radius` | `description_weight` `details_weight` |
| Icon | `color` `hover` `active` | `border_radius` `size` | — |
| Scrollbar | `thumb` `thumb_hover` `track` | `size` `min_thumb_size` | — |
| Skeleton | `bg` `row_bg` `control_bg` `highlight` | `title_height` `row_height` `row_gap` `avatar_size` `block_radius` + control schema | — |
| Breadcrumb | `link` `link_hover` `separator` `last` | `font_size` `line_height` `separator_margin_x` `border_radius` | — |
| Dropdown | 同 Menu 默认色板（未显式覆盖的颜色沿用 Menu 已解析值；支持 `components["Dropdown"]` 独立覆盖，旧 `panel_bg` / `border_radius` 兼容） | 独立 `dropdown` schema（对齐 antd Dropdown：`item_height` 32、`panel_pad_y` 4、`item_margin_y` 0、`item_pad_x` 12、`item_border_radius` 4、`panel_border_radius` 8；旧的 `border_radius` 映射到 `panel_border_radius`） | — |
| Tooltip | `bg` `text` | `font_size` `padding_h` `padding_v` `min_width` `border_radius` | `font_weight` |
| Popover | `bg` `text` `divider` | `title_font_size` `content_font_size` `arrow_size` `border_radius` + padding / gap | `title_weight` `content_weight` |
| Splitter | `bar` `bar_active` `handle` `handle_active` `collapse_bg` `collapse_bg_hover` `collapse_icon` `collapse_icon_hover` | `bar_size` `handle_size` `handle_thickness` `icon_size` `button_size` `border_radius` | — |
| Svg | `color` | — | — |
| Spin / SimpleLoading / DotLoading | `color` `mask` | `size` | — |
| ModalMask | `mask` | — | — |

- **默认来源**：颜色默认值来自 `_component_tokens._STATIC_COLOR_DEFAULTS`（Alias 名或
  `surface_colors()` 派生）；尺寸 / 字号默认值来自 `_metrics._build(theme)`，默认值与
  迁移前直读 Alias 完全一致（零视觉迁移）。
- **状态矩阵组件**（Checkbox / Radio / Switch / Slider / Rate / Progress）仍由组件
  按状态判定；token 覆盖的是**该状态的目标色**，不会隐式派生别的状态。
- **显式实例参数优先**：`Checkbox(color=...)` / `Slider(color=...)` / `Switch(active_color=...)`
  等 typed 参数优先于组件 token；未设置时才读 token。
- **共享语义仍走 Alias**：`primary` / `error` / `warning` / `white` / `text_*` / `border_*`
  的跨组件语义读取不要求 token 化；组件专属值已全部有 key。
- **Picker 家族（DatePicker / TimePicker / RangePicker / Calendar / TimePanel /
  Cascader / TreeSelect）与 InputNumber**：本轮只补 `TOKEN_META` 覆盖（几何 / 字号），
  颜色沿用 `Input` / `Select` 组件 token 与共享 `surface_colors` / 语义 Alias
  （箭头 `text_quaternary`、分隔符等属跨组件共享语义，按 §2.1 边界不单点 token 化）。
- **Console / PerformanceOverlay**：Console 的颜色入口是 `console_colors(theme,
  dark_surface=...)` resolver（`bg_code` 深色表面语义）；PerformanceOverlay 是调试
  浮层（颜色随 `bg_elevated` / 语义色读取，不进用户组件覆盖契约）。
- **直读预算**：`test_direct_alias_reads_within_budget` 对 Phase 3 迁移文件锁定剩余
  直读次数（只能减少）；新增直读会失败。

**raw style 颜色入口（Phase 3.2）**：以下绘制期 style 字典接受**语义色名**
（任意 `Theme` 上 `Color` 类型的 token 名，如 `"primary"` / `"text_secondary"` /
`"warning_bg"`）或颜色字面量，统一经 `ui/_color.py` 的 `resolve_style_color()`
解析（跟随主题切换；非法 token 记 warning 并回退默认色）：

| 入口 | 支持的 key |
|:---|:---|
| `TableColumn.cell_style` | 颜色类：`color`、`bg_color`、`border_color`；另支持 `font_size`、`font_weight`、`italic`、`underline`、`strikeout`、`align`、`border_width`、`border_radius` |
| `Table.row_classes` / `row_class_name` | `bg_color` |
| `RowSeriesNumber.style` / `header_style` | `color` |
| `DescriptionsItem.label_style` / `content_style` | `color`（经 `Text` 的语义名通道） |

`TableColumn.cell_style` 口径：盒样式（`bg_color` / `border_*`）对所有数据单元格生效，
背景在条件格式与内容之前绘制、边框在条件格式之后绘制；文字样式（`color` / 字形键 /
`align`）作用于文本单元格（空值占位 `-` 与 `link` 单元格同样生效）。`render` 返回字典
优先于 `cell_style`；未知键忽略，非法值记 warning 并忽略该键（不中断整帧绘制）。

#### 6.4.4 antd 组件 token parity（锁定 6.6.8）

数据与校验：

- 完整活跃 token 名基线：[antd_component_tokens_668.py](../tests/theme/antd_component_tokens_668.py)，由
  [gen_antd_component_tokens.py](../tools/gen_antd_component_tokens.py) 从锁定版本的官方 npm 声明生成。
  它覆盖官方 `ComponentTokenMap` 的全部 **69 个入口 / 585 个未标 `@deprecated` 的字段**（已展开继承），
  不是“本仓已实现”清单。
- 映射与状态：[antd_component_token_map.py](../tests/theme/antd_component_token_map.py) 是
  **精选代表样本**（44 个组件 / 506 项），不是完整覆盖表。结构与状态回归见
  [test_antd_component_token_map.py](../tests/theme/test_antd_component_token_map.py)。
- 版本：antd **6.6.8**；tarball 的 SHA-512 integrity（npm `dist.integrity`）、sha1 shasum 与
  tarball SHA-256 固化在基线文件。通常测试不要求 Node/npm/网络；维护时运行
  `python tools/gen_antd_component_tokens.py --tgz <antd-6.6.8.tgz>`。
  `--from-es <package/es> --check` 只离线核对声明集合，不验证 npm 来源，也不借用旧产物哈希；生成基线必须用 `--tgz`。
  完整声明共 626 字段，其中 41 个带官方 `@deprecated` 注释的字段及 12 个空入口不进入活跃清单。视觉规范仍以
  [GUIDE_design.md](GUIDE_design.md)（6.7.2 基准）为准；升级版本须同步参考数据、基线、映射与统计。

**状态口径**：

| 状态 | 含义 |
|:---|:---|
| `covered` | 同名同义的独立公开 token，覆盖值有实际消费路径；默认值恰巧相等不算证明 |
| `renamed` | 语义一致但字段名称 / 角色入口不同（例：antd `primaryColor` → `Button.primary_solid_text_color`） |
| `derived` | 无独立覆盖字段，由几何 / 另一个 token 派生 |
| `partial` | 仅覆盖 antd token 的范围 / 子项 / 部分路径，不能完全等价替代 |
| `missing` | 本仓没有对应 token |
| `n/a` | 该 antd token 在本仓模型下不适用（CSS / DOM / 无对应能力） |

语义校正：

- **Button 实底文字色按角色拆分**：六个角色分别为 `solid_text_color`、`primary_solid_text_color`、
  `danger_solid_text_color`、`success_solid_text_color`、`warning_solid_text_color`、`info_solid_text_color`。
  默认取 `Theme.text_light_solid`（不是白色硬编码）；可独立覆盖，`None` 恢复该角色默认。
  antd `primaryColor` / `dangerColor` 是实底文字色，映射到对应角色字段。
  `success/warning/info` 在原 antd 声明中无独立角色键，本仓新增完整角色字段，不将它们算作原样覆盖。
- **Input 的悬停与激活底色分开**：`hover_bg → hoverBg`、`active_bg → activeBg`（默认均为
  `bg_container`）；绘制期按 normal → hover → focus 的优先级组合。`Input` 两项可独立覆盖；
  `InputNumber` / `DatePicker` 也拥有独立的宿主状态底色字段（`hover_bg`/`active_bg`），
  通过 Input 协作入口渲染但不被 `components["Input"]` 污染。其余继承的边框、字号、padding 等
  仍保持 partial/missing，不借默认值宣称完整覆盖。Calendar 本身在 antd 6.6.8 有独立 `ComponentToken`，映射中的日期单元格字段通过 `Calendar.*` 进入对应日期的
  日历/日期选择器绘制；状态记为 `renamed`（窗口键名不同），未把 Calendar 整个组件计作已覆盖。
- **Tag 实底文字色独立**：`Tag.solid_text_color` 默认取 `Theme.text_light_solid`，独立于 `text`；solid 与选中态实底文字由角色 token 控制，`None` 恢复 light-solid，非 solid 不受影响。
- **Image 预览底栏和操作件**：`PreviewGroup.preview_operation_color` 现在同时驱动计数、上一张/下一张和关闭件常态颜色（映射标 `renamed`，不冒充同名 `Image.*` 覆盖入口）；`preview_text` 仍保留为内部兼容字段，不纳入 antd 的公开 token 名。
- **Switch 的 `handleShadow` 是部分覆盖**：本仓 `handle_shadow` 只控制 `handleShadow` 的投影颜色，
  模糊 / 纵向偏移仍取主题 `shadow_light_*` 阴影令牌，不能替代完整 CSS `box-shadow` 字符串，标为 `partial`。
- **可选颜色覆盖**：`None` 表示恢复对应字段的派生默认；对所有颜色组件覆盖 key 契约一致，校验器允许 `None`、
  运行期跳过它而不是写入 `None`。静态颜色的 `None` 必须由实际值→绘制变化回归验证，不能只验证校验器。
- **未完成的语义映射继续降级**：DatePicker 的 `paddingBlock` 实际无触发器效果，InputNumber 的 `addonBg` 无 addon 路径、`paddingInline`/边框/字号通过内部 Input 间接生效，`handleActiveBg` 目前驱动悬停而非 active；
  Input 单行不消费纵向 padding；Table 的 `rowExpandedBg`、`fixedHeaderSortActiveBg`、`headerSplitColor`、`cellPaddingBlock`、Tabs 的 `cardHeight`/padding/margin、Timeline 的 `dotBg`/`itemPaddingBottom`/`dotSize`、
  Tree/TreeSelect 的 `switcherSize` 等保守标 `partial`。TreeSelect 指向 `Tree.*` 是真实共享路径，但不能独立于独立 Tree 配置。

**代表样本映射进度（不是完整覆盖率，也不衡量语义正确性）**：

| 组件 | covered | renamed | derived | partial | missing | n/a |
|:---|---:|---:|---:|---:|---:|---:|
| Alert | 2 | 0 | 0 | 2 | 0 | 0 |
| Avatar | 2 | 1 | 0 | 6 | 0 | 3 |
| Badge | 4 | 2 | 0 | 2 | 0 | 1 |
| Breadcrumb | 5 | 0 | 0 | 1 | 1 | 0 |
| Button | 18 | 0 | 0 | 12 | 3 | 3 |
| Card | 4 | 1 | 0 | 0 | 8 | 0 |
| Cascader | 2 | 4 | 1 | 1 | 0 | 0 |
| Checkbox | 0 | 0 | 0 | 0 | 0 | 0 |
| Collapse | 3 | 0 | 0 | 3 | 2 | 2 |
| DatePicker | 4 | 12 | 2 | 10 | 2 | 9 |
| Descriptions | 6 | 1 | 1 | 0 | 2 | 0 |
| Divider | 0 | 2 | 0 | 0 | 1 | 0 |
| Drawer | 2 | 0 | 0 | 0 | 0 | 2 |
| Dropdown | 0 | 1 | 0 | 0 | 0 | 1 |
| Form | 4 | 1 | 0 | 0 | 2 | 3 |
| Image | 2 | 2 | 0 | 0 | 0 | 2 |
| Input | 7 | 2 | 1 | 7 | 0 | 0 |
| InputNumber | 7 | 3 | 0 | 13 | 2 | 1 |
| Menu | 28 | 3 | 2 | 2 | 4 | 16 |
| Message | 1 | 0 | 0 | 1 | 0 | 1 |
| Modal | 6 | 0 | 0 | 0 | 0 | 0 |
| Notification | 1 | 0 | 0 | 0 | 5 | 1 |
| Pagination | 8 | 1 | 0 | 2 | 0 | 1 |
| Popover | 1 | 0 | 0 | 0 | 0 | 1 |
| Progress | 3 | 1 | 2 | 0 | 0 | 0 |
| Radio | 2 | 9 | 1 | 2 | 0 | 0 |
| Rate | 2 | 2 | 0 | 2 | 0 | 0 |
| Segmented | 7 | 0 | 0 | 0 | 1 | 0 |
| Select | 14 | 1 | 0 | 4 | 4 | 1 |
| Skeleton | 2 | 4 | 0 | 0 | 0 | 0 |
| Slider | 14 | 4 | 0 | 0 | 0 | 0 |
| Spin | 2 | 0 | 0 | 2 | 0 | 0 |
| Splitter | 1 | 1 | 1 | 0 | 0 | 0 |
| Statistic | 1 | 1 | 0 | 0 | 0 | 0 |
| Steps | 0 | 0 | 1 | 1 | 5 | 4 |
| Switch | 5 | 0 | 4 | 4 | 0 | 0 |
| Table | 13 | 3 | 0 | 10 | 0 | 5 |
| Tabs | 10 | 0 | 1 | 13 | 0 | 2 |
| Tag | 3 | 0 | 0 | 0 | 0 | 0 |
| Timeline | 3 | 0 | 0 | 3 | 0 | 0 |
| Tooltip | 1 | 0 | 0 | 0 | 0 | 1 |
| Transfer | 5 | 0 | 0 | 0 | 0 | 1 |
| Tree | 4 | 2 | 0 | 1 | 0 | 2 |
| TreeSelect | 0 | 0 | 0 | 7 | 0 | 0 |
| **合计** | **209** | **64** | **17** | **111** | **42** | **63** |

- `covered + renamed + derived + partial = 401 / 506 ≈ 79%` 只描述**所选代表样本**中已登记了某种映射路径的比例；
  它不表示其余官方活跃 token 已覆盖，也不表示全部 `covered` 都经过完整语义审计。测试锁定样本数 506、
  可覆盖映射 401 及稳定性计数，防止把映射退化成 `missing`；同时单独校验 69 / 585 的未标 deprecated 声明基线。
  完整基线与代表样本的未评估字段差分属于未纳入评估，而不是 covered。降级不改变可覆盖映射总数，不能借降级表示完成率提升。
- 已知缺口举例：Button/Card 阴影、多值 DatePicker、Menu 分组标题与 dark 模式、Table 筛选下拉与吸附滚动条、
  多档变体仅在代表样本里选主档统计（`*SM / *LG` 多标 `partial`）。
- `tests/theme/test_component_override_behavior.py` 的 `COVERED_REGRESSION_INDEX` 显式绑定当前 209 个 `covered` 到具体行为用例；
  `test_every_covered_mapping_has_a_registered_behavior_regression` 校验无遗漏、无过期绑定、测试函数存在且包含绘制 / 布局 / 边界调用。
  这只是“有行为回归登记”的门槛，不代替逐项语义审计，也不代表其余 partial/missing 已实现。
  注意：部分登记的行为测试是针对性绘制/测量探针，不保证覆盖 antd token 的全部子项（例如多层状态、全路径、跨主题边界）；partial/missing 仍保持保守分类。
- 已确认并修正的过宽声明：Input 的 `activeBg` 独立入口、Button 的 solid 颜色角色、Switch 的阴影仅颜色子项。
  新增或更正映射须同时补行为回归（验证实际布局 / 绘制 / 边界或主题切换），不能仅以“目标 key 存在”认定 covered。

### 6.5 语义色使用纪律

语义色**只表达状态与意图**，不做装饰性着色：

| 规则 | ✅ 正确 | ❌ 错误 |
|:---|:---|:---|
| 主操作唯一：一屏主操作至多一个 `primary`，其余 `default`（或 `plain`） | 快速导航卡第一项 `primary` + 其余 `default` | 五个导航按钮用满五种类型色 |
| 红色（error）仅表达危险/破坏性操作 | "删除最后一个" 用 `type="error"` | "表单组件"（普通导航）用 `type="error"` |
| 同级指标统一字号与颜色，用尺寸/字重拉层级 | 三张统计卡指标值同为 24px bold `primary` | 三张卡分别 28/20/20px 蓝/绿/橙 |
| 多色仅用于「类型展示」场景（Tags/状态示例），或由数据状态决定 | 标签展示卡遍历全部类型色 | 进度条三条分别绿/蓝/橙装饰 |
| 中性文本用默认 `Text`（`text`），`type="info"` 留给「信息提示」语义 | 页面副标题用默认色 | 所有灰色小字都写 `type="info"` |

### 6.6 排版令牌

> 视觉规则（何时用哪一档 / 字重 / 行高 / 代码终端语义）以 [GUIDE_design.md §2.2](GUIDE_design.md#22-排版) 为准；
> 本节只列实现细节与派生值。

- 字号家族：`font_size_xs/sm/base/lg/xl/xxl`（10/12/14/16/18/24，由 `font_size_base` 派生）。
  界面只用 5-6 档，**不要为单个页面发明一次性字号**（如 11px 低于最小档，禁止使用）；
  `xxl` 用于 Statistic 值、Result 标题等大数字 / 大标题。
- 行高家族：`line_height_sm/base/lg/xl/xxl`（20/22/24/26/32，与字号配对，比例对齐 antd）。
  多行文本用 `Text(line_height=...)` 显式控制节奏；未指定时使用渲染器实测行高。
- 代码/终端表面：`bg_code`（两个主题下均为深色表面，供代码块等显式使用）；
  **Console 默认不再用它**，而是跟随 `bg_container`（与浏览器控制台一致：亮色主题白底、
  暗色主题深底），使日志与页面底色统一。
- Console（终端）配色统一走 `console_colors(theme, dark_surface=...)` resolver：
  亮色底 → `text` / `fill_secondary` / `fill`（AntD `colorText` / `colorFillSecondary` /
  `colorFill`）；深色底（暗色主题或实例把 `bg_color` 覆盖成深色）→
  `text_light_solid`（`colorTextLightSolid`）+ darkAlgorithm 的
  `colorFillSecondary`(12%) / `colorFill`(18%)。组件内禁止再硬编码 `#ebebeb` 之类的颜色。
- Console 边框 / 圆角：`border_color` 默认 `theme.border`、`border_width` 默认 1px
  （传 0 关闭）、`border_radius` 默认 `theme.border_radius`（显式值优先，0 = 直角）；
  边框在内容 / 滚动条之后绘制，背景与边框共用同一圆角。使用方不要再套
  `Container` 单独描边或设置圆角。

### 6.7 compact 紧凑主题（AntD compactAlgorithm 等价）

> 视觉/换档规则（哪些尺寸必须缩、如何验收）以 [GUIDE_design.md §2.7](GUIDE_design.md#27-暗色与紧凑) 为准；
> 本节列派生值与实现细节。

```python
theme_manager.register(Theme(SeedTokens(name="light-compact", compact=True)))
# 暗色中性基色（#000000 / #FFFFFF）随 is_dark 自动派生
theme_manager.register(Theme(SeedTokens(name="dark-compact", is_dark=True, compact=True)))
theme_manager.set_theme("light-compact")
```

派生规则（`Theme._derive()`）：

| Token | 默认 | compact | 说明 |
|:---|:---|:---|:---|
| `font_size_base` | 14 | 12 | 以默认 `font_size_sm` 作为新基准 |
| `font_size_xs` | 10 | 10 | 原生扩展档，钳到 10 避免 8px |
| `font_size_sm` / `lg` / `xl` / `xxl` | 12 / 16 / 18 / 24 | 10 / 14 / 16 / 22 | 按基准 ±2 / ±4 派生 |
| `line_height_*` | 20/22/24/26/32 | 18/20/22/24/30 | 字号 + 8 |
| `height_small/default/large` | 24/32/40 | 21/28/35 | `controlHeight - 4`，小/大档 0.75x/1.25x |
| `control_padding_*` | 12/8/16/4 | 不变 | 对齐 AntD alias |
| `spacing_*` / `border_radius_*` | 4 基数 / 6 | 不变 | 页面布局 token 与圆角不缩 |

- `compact` 与 `is_dark` 正交；`overrides` 仍为最终覆盖，但 `compact` 本身不允许被 overrides 修改。
- 组件尺寸只走 `ui/_metrics.py`：`_build(theme)` 在 `theme.compact` 时应用紧凑 schema 表
  （control / tag / select / picker / tabs / menu / context_menu / tree / transfer / tooltip /
  popover / alert，以及 T1–T10 新增组件的 skeleton / descriptions / statistic / result /
  segmented / popconfirm / cascader / tree_select）。`table tree_indent` 属于固定尺寸，保持 15。
- **组件零改动原则**：组件只读 `theme.height_*` / `font_size_*` / metrics；严禁硬编码尺寸，
  否则 compact 切主题不会生效。

### 6.8 实例颜色与子树主题（P0 / P1）

**颜色输入（P0）**：所有颜色参数统一经 `ui/_color.py`：

| 输入 | 入口 | 规则 |
|:---|:---|:---|
| `reactive_attr` 声明 | `color_attr(default=None)` | 赋值 / Signal 解析后统一 `coerce_color` → `Color` |
| 手写 property | setter 内 `coerce_color(value)` | 先归一化，再走相等守卫 / 失效通知 |
| 颜色列表 | `Chart.colors` 用 `coerce_color_list` | 逐项归一化 |

- 接受 `Color` / `"#RGB"` / `"#RRGGBB"` / `"#RRGGBBAA"` / `"rgb(...)"` / `"rgba(...)"` / RGB(A) 元组/列表；
- 非法输入在**赋值时**抛 `ValueError`（消息带 `_ERROR_HINT`），禁止把字符串留到绘制期；
- `effective_xxx` 必须声明并返回 `Color`；
- 同时接受语义色名（`"primary"` / `"success"`）的仅 Button / Tag / Text / TimelineItem，
  用 `is_color_literal()` 区分字面量与语义名；
- 新增颜色参数时**不得**再写 `reactive_attr(default=None)` + 裸 `Color` 注解，使用 `color_attr`。

**子树主题（P1）**：`ThemeScope`（`ui/control_flow/theme_scope.py`）对标 antd
`ConfigProvider` / Flutter `Theme`：

```python
brand = Theme(SeedTokens(name="brand", color_primary="rgb(114, 46, 209)"))
ThemeScope(theme=brand, child=lambda: Page())
```

实现契约：

- `theme/manager.py` 维护 `_scoped_themes` 栈；`theme_scope(theme)` 空操作或压栈，
  `current_theme` 返回栈顶；`ThemeScope` 在挂载 / 布局 / 绘制 / 事件分发边界压栈；
- 组件**不感知**作用域：仍读 `theme_manager.current_theme`；`Component.mount` 沿
  `logical_parent` 解析 `_resolved_theme`（浮层子树继承声明处主题），
  `Component.paint` / `handle_event` / EventDispatcher 按 `_resolved_theme` 恢复；
- `ThemeManager._notify` 按监听器 owner 的 `_resolved_theme` 包一层作用域，
  全局 `set_theme` 不会让作用域内组件用全局主题重建；
- `ui/_metrics.py` 度量缓存按主题 identity 分槽（`id(theme)` + 值内强引用），
  避免全局 / 作用域主题同帧交替时反复重建；
- 已知限制：`font_family` 是进程级默认族；作用域主题不改变字体族。

---

## 7. 平台后端现状

生产后端当前仅 Windows 平台可用，含两个渲染器实现：

| 渲染器 | 合成方式 | 最低系统 | `supports_layers` | 重绘策略 |
|:---|:---|:---|:---:|:---|
| `DCompRenderer` | DirectComposition 分层合成 | Win8.1+ | True | 按脏层局部重绘 |
| `D2DRenderer` | DC Render Target 单层 | Win7 | False | 整窗重绘 |

- 两者由 `windows/renderer_factory.py` 按 `TINY_GUI_RENDERER`（auto/dcomp/d2d，
  默认 auto 探测 + 失败回退）选择，共享同一套文本测量/图像解码基础设施与
  进程级 DComp 设备链。
- 分层协议默认单层回退（`mark_layer_dirty` / `begin_layered_frame` /
  `should_paint_layer` / `begin_paint_layer` / `end_paint_layer` /
  `end_layered_frame`），headless/D2D 零感知。
- **分层机制与脏区处理由平台层（渲染器）统一管理**：层的表面生命周期、脏状态、
  脏区并集合并、部分更新、重绘调度、尺寸重建均在渲染器内部；UI 层只做
  组件→视觉组归因与保守脏区提示（`Window._layer_dirty_reports`）。
- 后端选择为**惰性解析**（PEP 562 模块级 `__getattr__` + 注册表 `_BACKEND_SPECS`）：
  `import tiny_gui` 不触发解析；首次平台使用（别名访问 / `get_platform_backend()` /
  `get_system()` / `get_message_loop()` / 创建 Window）才按候选链解析。
- `TINY_GUI_BACKEND` 支持逗号分隔候选链（如 `windows,headless`，从左到右尝试；
  `auto`/未设置为平台默认候选，非 Windows 无默认候选则 `NotImplementedError` 并提示
  headless），未知名字立即 `ValueError`；`list_platform_backends()` 枚举可用后端。
- 配置读取统一走 `platform/hints.py`（程序化覆盖 > 环境变量，`set_hint` 可在首次
  使用前程序化设置）。
- 新增后端需实现 `ISystem`/`IWindow`/`IMessageLoop`/`IRenderer`、提供
  `get_backend_capabilities()` 能力声明（`platform/capabilities.py`：显式声明全部字段；
  能力为 False 的 API 遵循降级契约——查询返回安全默认值、操作返回 False/no-op + 日志；
  `tray` 需与 `ISystemTray.is_available()` 一致，`taskbar_*` 需与 IWindow 查询一致），
  并在注册表中登记、接入 `tests/platform/conformance/` 一致性矩阵（已覆盖
  `IGraphicsContext`/`IRenderer`/`ISystem`/`IWindow`/`IMessageLoop`/能力声明契约）。

渲染目标句柄是**不透明 token**（Windows 为 `HWND`、headless 为合成整数），
渲染器之外不得解释其类型；完整 `RenderTargetHandle` 抽象的触发条件与迁移路径见
[docs/adr/0003-renderer-interface.md](adr/0003-renderer-interface.md)。

---

## 8. 帧调度与动画实现

> 完整教程（代码示例、Flutter 对照、隐式动画内部原理）见
> [GUIDE_animation.md](GUIDE_animation.md)。

### 8.1 整体架构

```
┌──────────────────────────────────────────────────────────────────┐
│                 WindowsMessageLoop.pump()                        │
│                                                                  │
│  WM_MOUSEMOVE / WM_KEYDOWN / ...   ← 高优先级：用户输入先处理     │
│       ↓                                                          │
│  WM_TIMER (0x0113)                 ← 最低优先级：动画帧后处理     │
│       ↓                                                          │
│  WM_PAINT (0x000F)                 ← 渲染                       │
│                                                                  │
└──────────────────────────────────────────────────────────────────┘
```

### 8.2 帧调度流程（模拟 Flutter scheduleFrame）

```
AnimationController.forward()
       ↓
AnimationManager.register(animatable)
       ↓
AnimationManager 帧循环请求失效 → Window.request_repaint()
       ↓
┌─────────────────────────────────────────────────────┐
│ Window._on_paint()                                  │
│                                                     │
│  1. scheduler.handle_begin_frame(delta)             │
│     → AnimationManager._process_frame(delta)        │
│     → 遍历活跃 Animatable.on_animation_frame()      │
│                                                     │
│  2. Layout → Paint (组件渲染)                        │
│                                                     │
│  3. if has_active_animations:                       │
│       if not _frame_scheduled:                      │
│         _frame_scheduled = True                     │
│         IWindow.schedule_repaint()  ← 请求下一帧    │
│     else:                                           │
│       _frame_scheduled = False                      │
│       IWindow.stop_animation_timer() ← 停止定时器   │
└─────────────────────────────────────────────────────┘
       ↓
┌─────────────────────────────────────────────────────┐
│ WindowsWindow.schedule_repaint()                    │
│                                                     │
│  refresh_rate = GetDeviceCaps(VREFRESH)  ← 显示器   │
│  frame_interval = 1000 / refresh_rate    ← 动态帧率 │
│  SetTimer(hwnd, TIMER_ID, frame_interval) ← 模拟VSync│
│                                                     │
│  60Hz → 16ms | 120Hz → 8ms | 144Hz → 7ms           │
└─────────────────────────────────────────────────────┘
       ↓
┌─────────────────────────────────────────────────────┐
│ WM_TIMER 到达（模拟 VSync 信号）                     │
│                                                     │
│  KillTimer(hwnd, TIMER_ID)  ← One-shot：立即停止    │
│  Window.on_animation_timer()                        │
│    → _frame_scheduled = False                       │
│    → invalidate_rect()       ← 触发 WM_PAINT        │
└─────────────────────────────────────────────────────┘
```

### 8.3 关键设计原则

- **VSync 驱动**：不立即重绘，而是等待下一个"VSync"（`WM_TIMER`），帧率由显示器刷新率决定。
- **先处理输入，再渲染**：`WM_TIMER` 是 Windows 最低优先级消息，用户输入总是先于动画帧处理。
- **One-shot 定时器**：`WM_TIMER` 触发后立即 `KillTimer`，在 `_on_paint` 中按需重新 `SetTimer`。
- **`_frame_scheduled` 防重复**：当前帧未完成时不会重复调度，类似 Flutter `_hasScheduledFrame`。
- **最小化挂起帧循环**：窗口最小化时 `_suspend_frame_loop()` 停止动画帧定时器，
  恢复/最大化时若有活跃动画则 `_resume_frame_loop()` 重新调度。
- **动态帧间隔**：`GetDeviceCaps(VREFRESH)` 查询显示器实际刷新率。
- **Delta 钳制**：`AnimationManager._MAX_DELTA = 1/15`（~67ms），防止拖拽/挂起恢复后大跳跃。

### 8.4 动画系统类图

```
Animatable (接口)
  ├── on_animation_frame(frame: AnimationFrame)
  └── is_animation_active() -> bool

AnimationController (Animatable)
  ├── forward() / reverse() / stop() / reset()
  ├── repeat(times, auto_reverse)
  ├── value -> float  (缓动后进度 0~1)
  ├── raw_value -> float  (线性进度 0~1)
  └── on_start / on_end / on_repeat 回调

AnimationGroup (Animatable)
  ├── ParallelAnimationGroup  — 并行播放
  └── SequentialAnimationGroup — 顺序播放

AnimationManager (窗口级)
  ├── register(animatable) / unregister(animatable)
  ├── _process_frame(delta) -> bool
  ├── has_active_animations() -> bool
  └── cleanup()  — 窗口关闭时调用

Curve (缓动曲线)
  ├── LinearCurve / EaseInCurve / EaseOutCurve / EaseInOutCurve
  └── CubicBezierCurve(x1, y1, x2, y2)

Tween (补间)
  ├── Tween(begin, end) — 数值插值
  └── ColorTween(begin, end) — 颜色插值
```

### 8.5 一次性/重复定时器

- **一次性定时器**：`timer_manager.set_timer(callback, interval_ms)`
- **重复定时器**：`timer_manager.set_interval(callback, interval_ms)`
- **主线程调度**：通过 `set_scheduler()` 将回调调度到主线程执行，避免 UI 更新线程安全问题。

**按变化性质选择机制（严禁"定时任务借用动画帧循环"）：**

| 变化性质 | 机制 | 空闲开销 |
|:---|:---|:---|
| 每帧值连续变化（透明度/位移/旋转等） | 动画系统帧循环（AnimationManager/Scheduler） | 动画期间 60fps（合理） |
| 定时点触发（N 秒后隐藏/切换/闪烁） | `timer_manager`（set_timer / set_interval） | **零渲染** |
| 事件驱动瞬时变化（hover/拖拽/滚动） | `request_repaint()` 单次 | 零渲染 |

> 时间单位：UI 组件 / 服务公开参数用**秒**（如 `Carousel(interval=3.0)`），
> `timer_manager` 收**毫秒**（`interval_ms`）。调度时在边界显式
> `int(seconds * 1000)`，约定见 [agents.md §8.6](../agents.md#86-时间单位约定)。

```python
# ✅ 正确：定时任务用 timer_manager（空闲零渲染）；秒 → 毫秒只在边界转换
window.timer_manager.set_interval(self._on_autoplay_tick, int(self._interval * 1000))

# ❌ 错误：用动画帧循环实现定时任务
# is_animation_active() 恒 True + on_animation_frame 里检查时间
# → 帧循环持续 60fps 渲染，只为定时点变化，空闲也烧 CPU
```

> 已统一改造的先例：Carousel 自动轮播、Input 光标闪烁、Notification 自动关闭
> （原借用帧循环 → timer_manager）；Scrollbar 自动隐藏（50ms 轮询 → 延迟 timer +
> 淡出动画）。

### 8.6 隐式动画：AnimatedProps

`AnimatedProps` 是唯一的属性驱动隐式动画组件（`ui/display/animated_props.py`）。
它包裹任意组件，把目标属性 kwargs 逐帧写入子组件，子组件对动画零感知。

```python
from tiny_gui.ui.display.animated_props import AnimatedProps

# 初始目标 kwargs 为快照（直接赋值，不触发动画）
anim = AnimatedProps(
    opacity=0.2, rotation=360,              # 数值 / Color / 颜色字符串 / 数值元组 / Alignment
    duration=1.2, curve=Curves.ease_in_out,
    child=Opacity(opacity=1.0, child=box),
)

# 目标变化 → 从当前插值自动 tween 到新目标
anim.update(opacity=0.8, rotation=0)
```

**支持的目标值类型与 Tween 对应：**

| 目标值类型 | Tween | 典型属性 |
|:---|:---|:---|
| 数值（int/float） | `Tween` | `opacity`, `rotation`, `scale_x/y`, `dx/dy`, `reveal`, `preferred_width/height` |
| `Color` / 十六进制字符串 / rgb 元组 | `ColorTween` | `bg_color`, `border_color`, `shadow_color` |
| 数值元组 | 逐分量插值 | `padding`, `margin` |
| `Alignment(x, y)` | 逐分量插值 | `Align.alignment` |

**关键规则：**

1. **子组件零感知**：子组件不需要实现动画接口、持有 `AnimationController` 或知道
   自己在被动画化；动画完全由父级 `AnimatedProps` 负责。
2. **失效职责在子组件**：`AnimatedProps` 逐帧 `setattr` 子组件属性，不调用
   `request_repaint`/`request_layout`——由子组件 property setter 自行失效
   （效果组件 `request_repaint`、布局组件 `request_layout`）。动画期间的持续重绘由
   AnimationManager 帧循环驱动。
3. **属性校验**：目标属性必须存在于子组件（`hasattr`），目标值类型必须可插值，
   否则构造或 `update()` 时抛 `ValueError`（防拼写错误静默失败）。
4. **默认快照不触发动画**：构造时 kwargs 直接赋给子组件；只有 `update()` 才启动动画。
5. **触发时机参数**：`animate_on_mount` 挂载播放一次；`repeat`/`auto_reverse`
   循环或往返；`keep_repeat_on_update` 控制 update 是否保留循环；`stop()` 停止推进。
6. **响应式组合**：`AnimatedProps` 不处理响应式绑定；用户可在自己的
   `create_effect` 中调用 `update()` 响应信号变化。
7. **命中测试零改动**：子组件属性就是当前动画值（单状态语义），
   `find_component_at` 无需读取插值。

```python
# ✅ 正确：子组件是普通组件，对动画一无所知
AnimatedProps(opacity=0.5, child=Opacity(child=Text("Hello")))

# ❌ 错误：不要在子组件中写动画逻辑
class MyAnimatedText(Text, Animatable):  # 不需要这样
    ...
```

**与效果组件配合（合成层动画）：**

```python
# 透明度：0.2 → 1.0（update 驱动）
fade = AnimatedProps(opacity=0.2, duration=1.2, child=Opacity(opacity=0.2, child=box))
fade.update(opacity=1.0)

# 透明度呼吸：1.0 ↔ 0.2 无限往返（挂载即自动播放）
breath = AnimatedProps(
    opacity=0.2, duration=1.2, repeat=0, auto_reverse=True,
    child=Opacity(opacity=1.0, child=box),
)
breath.stop()  # 停止呼吸，保留当前值

# 旋转：0° → 360°（Transform 旋转枢轴为局部中心）
spin = AnimatedProps(rotation=360, duration=2.0, child=Transform(rotation=0, child=box))

# ClipRect 水平揭示：reveal 属性（0.0~1.0，默认 1.0 完全显示）
reveal = AnimatedProps(reveal=0.0, duration=1.0, child=ClipRect(reveal=1.0, child=content))
reveal.update(reveal=1.0)
```

> `ClipRect.reveal` 是唯一为此新增的可动画属性：`render` 的裁剪宽度与
> `find_component_at` 的命中范围均按揭示比例收窄，动画期间天然一致。

**布局动画：**

```python
# 尺寸/背景色动画：Container 用基类 preferred_width/height 与 bg_color
box = AnimatedProps(
    preferred_width=200, preferred_height=60, bg_color=Color(230, 162, 60),
    duration=0.5,
    child=Container(width=100, height=40, bg_color=Color(64, 158, 255), child=Text("Box")),
)

# 对齐动画：Align 的 alignment 属性
align = AnimatedProps(
    alignment=Alignment(1.0, 1.0), duration=0.5,
    child=Align(alignment=Alignment(-1.0, -1.0), child=box),
)

# 内边距动画：Padding 的 padding 属性
pad = AnimatedProps(
    padding=(30, 20, 30, 20), duration=0.5,
    child=Padding(padding=(5, 5, 5, 5), child=content),
)
```

**注意**：动画应作用于"配置型"属性（`preferred_width`/`preferred_height` 等），
而非布局引擎写入的 `width`/`height`。配置属性变化触发 `request_layout()`，
布局引擎下一帧按新配置重新布局——不需要 `_layout_flag` 之类的保护机制。

**内部原理：**

```
AnimatedProps.update(opacity=0.8)
       ↓
  属性变化？ target == 当前目标 → no-op
       ↓
  每属性：Tween(当前插值, 新目标).animate(curved)   ← 从当前值续接
       ↓
  controller.reset() + forward() + AnimationManager.register
       ↓
┌──────────────────────────────────────────────────────────┐
│ Window._on_paint()                                       │
│   1. AnimationManager._process_frame(delta)              │
│      → controller.on_animation_frame()                   │
│      → controller 通知 AnimatedProps._on_animation_changed│
│        → 逐属性 setattr(child, name, anim.value)         │
│          → 子组件 setter 自行 request_repaint/layout      │
│   2. Layout → Paint                                     │
└──────────────────────────────────────────────────────────┘
```

- listener 挂在 **controller** 上（每帧无条件通知），而非各 Animation
  （Animation 仅值变化时通知，完成帧可能因缓存值相同而静默）。
- 多属性共享单个 controller：任一属性 `update()` 会重启所有进行中的属性动画。
- 帧循环驱动重绘，`_on_animation_changed` 无需调用 `request_repaint`。

**触发时机：**

| 参数 | 默认 | 说明 |
|:---|:---|:---|
| `animate_on_mount` | `False` | 挂载时从子组件初值动画到目标值（播放一次）。`False` 时构造 kwargs 直接快照 |
| `repeat` | `None` | 到达目标后的循环次数：`None` 不循环 / `0` 无限循环 / `N` 重复 N 次。非 `None` 时**隐含挂载启动** |
| `auto_reverse` | `False` | 循环时是否往返（`True` 呼吸 / `False` 从头重播）。仅配合 `repeat` |
| `keep_repeat_on_update` | `True` | `update()` 重启时是否保留循环配置（`False` 则本次更新后不再循环） |

```python
# 挂载播放一次（fade-in）：构造时不快照，mount 时 0.0 → 1.0
fade_in = AnimatedProps(opacity=0.0, duration=0.5, animate_on_mount=True, child=box)

# 无限呼吸：挂载即播放，1.0 ↔ 0.2 往返
breath = AnimatedProps(
    opacity=0.2, duration=1.2, repeat=0, auto_reverse=True,
    child=Opacity(opacity=1.0, child=box),
)
breath.stop()                # 停止推进，保留当前值
breath.update(opacity=0.5)   # 默认保留循环配置
```

- **mount 播放语义**：构造时记录子组件初值（`begin`），`mount()` 时创建
  `Tween(begin→target)` 并启动；`begin == target` 的属性跳过。
- **循环机制**：透传 `AnimationController.repeat(times, auto_reverse)`；
  `reset()`/`forward()` 不清循环标志，`update()` 重启后循环配置天然持久。
- **`keep_repeat_on_update=False`**：`update()` 时清除循环标志。
- **循环停止**：`stop()` → `controller.stop()` → `is_animation_active()=False` →
  AnimationManager 自动清理帧循环。

### 8.7 核心能力优先（禁止自造轮子）

| 能力 | 核心模块 | 组件标准接入方式 |
|:---|:---|:---|
| 逐帧连续变化（透明度/位移/旋转/尺寸等） | `core/animation.py` | `AnimationController` + `Tween`/`CurvedAnimation` 自驱动（参考 `Collapse`/`overlay/component`），或 `AnimatedProps` 包裹子组件隐式动画 |
| 定时点触发（N 秒后隐藏/切换/闪烁） | `core/timer_manager.py`（经 `window.timer_manager`） | `set_timer` / `set_interval`，用毕 `kill_timer` 清理，组件 `on_unmount` 兜底；全部定时器共享 **1** 个调度线程（§30） |
| 焦点与鼠标捕获 | `core/focus_manager.py` | `window.focus_manager.request_focus` / `request_mouse_capture` / `release_mouse_capture` |
| 浮层展示 | `ui/overlay/host.py` + `ui/overlay/overlay.py` | `layer=` / `OverlayComponent` / `Overlay` / `Window.show_overlay()` / `window.message` 等服务；层只提供预设，z 序 = 条目插入序，每条目一个视觉组 |
| 主线程调度 / 后台任务 | `core/event_loop.py`、`core/scheduler.py`、`core/background.py` | `event_loop.post_event` / `run_in_background`（I/O 用线程、CPU 密集用 `executor="process"`，见 §29）回主线程写值 |
| 属性响应式绑定 | `core/reactive.py` + `core/binding.py` | 直接赋值，由 `_wrap_property_setter` 自动处理（见 §4） |

**禁止清单：**

| 禁止行为 | 说明 |
|:---|:---|
| `time.time()` / `time.monotonic()` 手工计算进度并线性插值 | 连续值变化一律 `AnimationController` + `Tween`；手工计时无帧同步、无 delta 钳制 |
| 用 `set_interval(cb, 16)` 充当帧循环驱动连续变化 | 定时器只用于定时点触发；连续变化由 AnimationManager 帧循环驱动 |
| `threading.Timer` / 自建线程做 UI 定时 | UI 更新必须回主线程；统一走 `timer_manager`（已接 scheduler） |
| 后台任务自建线程 | 用 `run_in_background`（结果自动回主线程）；纯 Python 计算线程会争抢 GIL 拖垮 UI，改用 `executor="process"`（§29） |
| 自建 easing/lerp 函数 | 使用 `Curves` / `Tween` / `ColorTween`（`core/animation.py`） |

```python
# ✅ 正确：定时点用 timer_manager，连续淡出用动画系统
def notify_scroll_active(self):
    self._auto_visible = True
    self._auto_hide_timer_id = window.timer_manager.set_timer(self._on_hold_end, 900)

def _on_hold_end(self):
    window = self.get_root_window()
    am = getattr(window, "animation_manager", None)
    self._fade_ctrl.reset()
    self._fade_ctrl.forward()          # 连续值变化由动画系统推进
    am.register(self._fade_ctrl)

# ❌ 错误：16ms interval 手工计时 + 手工插值（绕开动画系统自造帧循环）
self._fade_timer_id = timer_manager.set_interval(self._on_fade_tick, 16)

def _on_fade_tick(self):
    elapsed = time.time() - self._last_scroll_time
    self._opacity = max(0.0, 1.0 - (elapsed - 0.9) / 0.6)
```

> 判定标准：**"值随时间连续变化"用动画系统；"某个时间点发生一次"用 timer_manager**。
> `time.*` 仅允许用于性能统计（`perf_stats`）和平台输入时序守卫（如 IME），
> 不得用于动画进度计算。

> **"能力未用 ≠ 违规"**：组件缺失过渡动画（如 Carousel 切换、Tabs 指示条当前为硬切）
> 属于功能缺口而非违规；补齐时必须按本原则用核心能力实现，不得手写插值。

### 8.8 直接 Animatable 的逐帧失效义务

**核心原则：直接实现 `Animatable` 接口（注册到 `AnimationManager`）的组件，必须在
`on_animation_frame`（或 controller listener）中对本帧变化的可视区域调用
`request_repaint()`。**

帧循环（`schedule_repaint` → WM_TIMER → `invalidate_rect`）只驱动 WM_PAINT；
**分层渲染（DComp）下绘制完全由脏标记驱动**：`paint_layers` 经 `should_paint_layer`
跳过干净视觉组，脏标记只能由组件主动调用 `request_repaint()` / `request_layout()`
上报（`mark_layer_dirty`）。若动画组件只改内部状态而不逐帧失效，则帧循环空转、
所在层永不重绘，视觉冻结——只有其他操作恰好弄脏该层时才跳变
（历史症状：`demo_loading` 的指示器仅在滚动 ListView 时转动）。

```python
# ✅ 正确：动画推进后逐帧声明失效
def on_animation_frame(self, frame: AnimationFrame):
    self._angle = (self._angle + frame.delta_time * 360) % 360
    self.request_repaint()

# ❌ 错误：只改内部状态，依赖"帧循环会重绘"的假设
def on_animation_frame(self, frame: AnimationFrame):
    self._angle = (self._angle + frame.delta_time * 360) % 360
    # 分层渲染下所在层永远干净 → 视觉冻结
```

- 单层渲染（D2D）/headless 后端不受影响：整窗重绘语义下该调用被 `_painting` 守卫
  吞掉（只挂起补帧标记），零额外开销。
- 属性 setter 驱动的动画（`AnimatedProps` / `Collapse` 等经 `setattr` 逐帧写子组件属性）
  不受此约束：子组件 setter 已自动 `request_repaint()` / `request_layout()`。
- 时序保证（无自激循环）：TRANSIENT 阶段 `_painting=True` → `request_repaint_from`
  只 `mark_layer_dirty` + `_pending_repaint=True`，不立即 invalidate；同帧
  `begin_layered_frame` 快照脏状态后按脏区重绘，下一帧仍由 WM_TIMER 单通道驱动。
- 淡出收尾清屏：动画最后一帧 `visible` 已转为 False，但其脏标记驱动的那次绘制
  **不能跳过**（`paint_layers` 对「隐藏但 `should_paint_layer` 为真」的浮层组仍绘制
  一次）——这正是清空表面、避免残影的收尾帧。
- 已按本规范接入：`Spin` / `SimpleLoading` / `DotLoading`（`_LoadingBase` 子类）、
  `Progress`（indeterminate）、`Message` 入场动画（controller listener）、
  `_AnimatedOverlayBase`（ModalMask/Modal/Drawer 淡入淡出 listener）、
  `Scrollbar` 自动隐藏淡出（listener）。

---

## 9. 事件处理实现

### 9.1 Windows 消息到事件的转换

```
┌──────────────────────────────────────────────────────────────┐
│ WindowsMessageLoop.pump()                                    │
│ (GetMessage → TranslateMessage → Dispatch)                   │
│                                                              │
│  window_proc(hwnd, msg, wparam, lparam)                      │
│       ↓                                                      │
│  _handle_special_message()  ← WM_PAINT / WM_TIMER / WM_DESTROY│
│       ↓                                                      │
│  _convert_message_to_event() ← 将消息转换为 Event 对象        │
│       ↓                                                      │
│  IRootHost.dispatch_event(event) ← 投递到 UI 事件队列        │
│       ↓                                                      │
│  Window.handle_event() → 捕获(Window→目标) → 目标 → 冒泡     │
└──────────────────────────────────────────────────────────────┘
```

### 9.2 消息处理优先级

| 优先级 | 消息类型 | 说明 |
|--------|---------|------|
| 最高 | `WM_KEYDOWN`, `WM_CHAR`, `WM_MOUSEMOVE` 等 | 用户输入，始终先于其他消息处理 |
| 中 | `WM_PAINT` | 渲染，在用户输入处理完后处理 |
| 最低 | `WM_TIMER` | 动画帧，只有在所有用户事件处理完后才触发 |

这确保了 **"先处理输入，再渲染"** 的 Flutter 风格行为。

### 9.3 特殊消息处理

| 消息 | 处理方式 | 原因 |
|------|---------|------|
| `WM_PAINT` (0x000F) | 直接调用 `Window._on_paint()` | 必须立即处理并调用 `EndPaint`，否则 Windows 会不断生成新的 `WM_PAINT` |
| `WM_TIMER` (0x0113) | `KillTimer` + `on_animation_timer` → `InvalidateRect` | One-shot 设计，触发后立即停止定时器 |
| `WM_DESTROY` (0x0002) | 清理资源、发送 `WindowEvent.CLOSED` | 窗口销毁时必须释放所有资源 |

### 9.4 事件类型

| 事件类型 | 触发时机 | 典型用途 |
|---------|---------|---------|
| `MouseEvent` | 鼠标移动、点击、滚轮 | 按钮点击、拖拽、悬停效果 |
| `KeyEvent` | 键盘按下、释放 | 文本输入、快捷键 |
| `WindowEvent` | 窗口大小变化、关闭 | 响应式布局、资源清理 |
| `PaintEvent` | 需要重绘时 | 触发渲染 |

### 9.5 三阶段事件流

```
用户点击 Button
       ↓
① 捕获阶段：Window → Container → Spin → Button
       ↓ (每层执行 capture=True 注册的回调，可 stop_propagation 拦截)
② 目标阶段：Button → 执行 on() 注册的回调
       ↓ (如果未 stop_propagation)
③ 冒泡阶段：Button → Spin → Container → Window
       (每层执行 on() 注册的回调，与 Web addEventListener 一致)
```

**语义化 API：**

| API | 阶段 | 传播方向 | 典型用途 |
|-----|------|---------|---------|
| `on(event_type, cb)` | 目标+冒泡 | 组件自身+从内到外 | 组件事件处理、事件委托 |
| `on(event_type, cb, capture=True)` | 捕获 | 从外到内 | 拦截事件、阻止到达子组件 |
| `off(event_type, capture=False)` | — | — | 移除对应阶段监听 |

> `event_type` 支持单个 `EventType` 或 `Sequence[EventType]`，批量注册同一回调到多个事件类型。

**事件拦截的两个层面：**

| 拦截层面 | 机制 | 适用场景 | 对应框架 |
|---------|------|---------|---------|
| **hit-testing** | 重写 `find_component_at` 返回自身 | Loading 遮罩、Modal 蒙层、禁用区域 | CSS `pointer-events`、Flutter `AbsorbPointer` |
| **事件传播** | `on(capture=True)` + `stop_propagation()` | 全局快捷键、事件委托、条件性拦截 | DOM `addEventListener(capture:true)` |

```python
# ✅ 正确：hit-testing 层面拦截（与 Flutter AbsorbPointer / CSS pointer-events 一致）
def find_component_at(self, x, y):
    if not self.visible or not self.contains_point(x, y):
        return None
    if self._loading and self._child:
        return self
    if self._child:
        child_x = x - self._child.x
        child_y = y - self._child.y
        result = self._child.find_component_at(child_x, child_y)
        if result:
            return result
    return self

# ❌ 不推荐：用 on(capture=True) 拦截 Loading 交互
self.on([EventType.MOUSE_DOWN, ...], lambda e: e.stop_propagation(), capture=True)
```

**关键规则：**

- 任何阶段调用 `event.stop_propagation()` 都会停止后续所有传播。
- **MOUSE_ENTER / MOUSE_LEAVE 沿公共祖先链分发，且不冒泡**（对齐 DOM
  `mouseenter`/`mouseleave`）：从 A 移到 B 时，对旧路径公共祖先之外的组件
  （叶子优先）派发 LEAVE，对新路径公共祖先之外的组件（根优先）派发 ENTER；
  父容器在子组件间移动不会收到 LEAVE/ENTER 回声，悬停状态不抖动；鼠标移出窗口
  （WM_MOUSELEAVE）时沿悬停路径逐层派发 LEAVE。
- **CLICK 仅在按下/释放命中同一目标时合成**（在 A 上按下拖到 B 上释放、空白按下后
  按钮上释放均不产生 CLICK）；双击计数按目标隔离。
- **逻辑鼠标捕获与平台层联动**：`request_mouse_capture()` 自动同步平台 SetCapture
  （拖拽出窗口仍能收到事件），WM_CAPTURECHANGED（如 Alt+Tab）自动清理逻辑捕获。
- **同一组件同一事件类型可注册多个监听器**：`on()` 追加不覆盖（与 Web
  `addEventListener` 一致），`off(type, callback)` 移除单个。
- **拦截子组件交互应使用 `find_component_at`（hit-testing 层面）**，而非
  `on(capture=True)`。
- `on()` 注册的回调在目标阶段和冒泡阶段都会触发。

### 9.6 坐标系与事件对象

**统一坐标系：**

- 所有鼠标事件的坐标（`event.mouse.x/y`）都是**相对于窗口客户区的逻辑像素**。
- 组件使用 `get_absolute_position()` 获取绝对位置，然后计算相对坐标。

```python
# ✅ 正确
abs_x, abs_y = self.get_absolute_position()
local_x = event.mouse.x - abs_x

# ❌ 错误：self.offset_x/offset_y 是相对父组件的坐标，与 event.mouse 坐标系不匹配
rel_x = event.mouse.x - self.offset_x
```

- **禁止修改 `event.mouse` 或 `mouse_data`**，应自行计算本地坐标。

**事件对象属性：**

- `event.target`：最初触发事件的组件（固定不变）
- `event.current_target`：当前正在处理事件的组件（随传播变化）
- `event.stop_propagation()`：停止事件传播（不可逆）
- `event.prevent_default()`：阻止默认行为（不影响传播）
- `event.is_stopped`：事件是否已被停止传播

### 9.7 相关文件

- `src/tiny_gui/ui/core.py` — Component 基类，`on()` API 定义
- `src/tiny_gui/ui/window/event_dispatcher.py` — 三阶段事件流与悬停追踪（`EventDispatcher`）
- `src/tiny_gui/ui/window/click_synthesizer.py` — CLICK / DOUBLE_CLICK / TRIPLE_CLICK 合成
- `src/tiny_gui/ui/window/window.py` — Window 持有分发器/合成器并提供兼容委托入口
- `src/tiny_gui/core/events.py` — Event 基类，`stop_propagation` / `prevent_default`
- [GUIDE_event.md](GUIDE_event.md) — 事件处理完整教程

---

## 10. 参数三层定义示例

判断标准：**框架代码是否需要读取该属性？**
"框架读 → 基类管；框架不读但多组件共享 → 通用规范；框架不读且组件独有 → 私有参数"。

### Layer 1：框架基础设施（基类管理）

| 参数 | 类型 | 说明 |
| :--- | :--- | :--- |
| `key` | `str/Key` | 框架 diff 用 |
| `id` | `str` | 框架查找用 |
| `renderer` | `PlatformRenderer` | 框架渲染用 |
| `offset_x, offset_y` | `float` | 相对父组件的坐标，布局引擎写入 |
| `x, y` | `float` | 窗口绝对坐标，`update_absolute_position()` 计算 |
| `width, height` | `float` | 布局引擎写入，渲染管线读取 |
| `visible` | `bool` | 渲染管线跳过不可见组件 |
| `disabled` | `bool` | 事件分发器跳过禁用组件（`enabled` 为只读取反） |
| `parent, _children` | — | 树遍历用 |
| `_position_dirty` | `bool` | 绝对坐标缓存脏标记 |
| `on_click` | `Callable` | on() 注册的回调 |
| `on_hover_enter / on_hover_leave` | `Callable` | on() 注册的回调 |
| `on_focus / on_blur` | `Callable` | on() 注册的回调 |
| `on_key_down / on_key_up` | `Callable` | on() 注册的回调 |

- **`padding`、`spacing` 不属于基类** — 框架代码从不读取这两个属性。
- 子类通过 `super().__init__(**kwargs)` 调用基类，**禁止将业务参数传给基类**。

### Layer 2：组件通用参数（子类管理，统一规范）

**2A. 样式覆盖参数**（`None` = 使用主题 token 默认值）：

| 参数 | 适用组件 | 统一规范 |
| :--- | :--- | :--- |
| `type` | Button, Text, Tag | 领域枚举（`ButtonType` / `TextType` / `TagVariant`），`Union[枚举, str]`，`self._type = self.convert_enum(type, 对应枚举)` |
| `size` | Button, Text, Tag, Avatar, Checkbox, Radio, Switch, Select, Slider, Rate, Progress, Tabs, Input, Pagination, DatePicker/TimePicker | `Union[ComponentSize, str]`，`self._size = self.convert_enum(size, ComponentSize)` |
| `color` | Badge, Avatar, Button, Checkbox, Radio, Select, Slider, Progress, Tag, Text, Alert, Tabs | 主色，`None` 时从 `type` 或主题 token 推导（统一走 `ui/_semantic_colors.resolve_color`） |
| `font_size` | Button, Text, Input, Tag, Avatar, Checkbox, Radio | `None` 时从共享 metrics（`ui/_metrics.py`）取 |
| `border_radius` | Button, Input, Card, Tag | `None` 时从主题 token 取 |
| `height` | Button, Input, Select | `None` 时从共享 metrics（`ui/_metrics.py`）取 |

**2B. 行为参数**（有明确的默认值）：

| 参数 | 适用组件 | 统一规范 |
| :--- | :--- | :--- |
| `on_change` | Input, Checkbox, Radio, Switch, Select, Slider, Rate | 值变化回调，`None` |
| `on_close` | Tag, Alert, Drawer | 关闭/取消请求回调（接收 Event），`None`；Modal 用 `on_cancel`，开合完成用 `after_open_change` |
| `child` | Badge, Card, CollapseItem, Spin, Modal, ModalMask, Drawer, Container | 单子组件 |
| `children` | Row, Column, Wrap, Stack | 多子组件 |
| `items` | Collapse, Timeline, Menu, Tabs, Steps, Breadcrumb | 数据列表；Carousel 用 `children`、Table 用 `columns` / `data_source`、Tree 用 `tree_data` |

### Layer 3：组件私有参数（子类独有）

| 类别 | 示例参数 | 适用组件 |
| :--- | :--- | :--- |
| 布局私有 | `padding`, `spacing`, `margin`, `main_axis_align`, `cross_axis_align`, `alignment` | Row, Column, Container, Stack |
| 内容私有 | `text`, `placeholder`, `checked`, `value`, `max_length`, `type` | Button, Text, Input, Checkbox, Radio, Switch |
| 外观私有 | `variant`, `shape`, `strong`, `wrap`, `closable`, `dot`, `size` | Button, Text, Tag, Badge, Avatar |

### 参数定义示例

```python
class Button(Component):
    def __init__(
        self,
        # Layer 2: 通用参数
        text: str = "Button",
        type: Union[ButtonType, str] = ButtonType.DEFAULT,
        size: Union[ComponentSize, str] = ComponentSize.MEDIUM,
        # Layer 2A: 样式覆盖参数（None = 使用默认值）
        color: str = None,
        font_size: int = None,
        border_radius: int = None,
        height: int = None,
        # Layer 3: 私有参数
        variant: Optional[Union[ButtonVariant, str]] = None,
        shape: Union[ButtonShape, str] = ButtonShape.DEFAULT,
        disabled: bool = False,
        # Layer 2B: 行为参数
        on_click: Optional[Callable] = None,
        **kwargs,
    ):
        # ✅ 只传基类参数，不传业务参数
        super().__init__(**kwargs)

        self._text = text
        self._type = self.convert_enum(type, ButtonType)
        self._size = self.convert_enum(size, ComponentSize)
        self._color = color
        self._font_size = font_size
        self._border_radius = border_radius
        self._height = height
        self._variant = variant
        self._shape = shape
        self.disabled = disabled
        self._on_click = on_click
```

### 构造器参数顺序约定

1. **基类参数**：`key`, `id`（通过 `**kwargs` 传递）
2. **通用参数**：`text`, `type`, `size`
3. **样式覆盖参数**：`color`, `font_size`, `border_radius`, `height`
4. **私有参数**：组件独有参数
5. **行为参数**：`on_click`, `on_change`, `on_close`
6. **子组件参数**：`child`, `children`, `items`（在最后）

### 样式参数默认值策略

**`None` 表示"使用主题 token / 共享 metrics 默认值"**，禁止硬编码默认值：

```python
from .._metrics import control_metrics

# ✅ 正确：None 时从共享三档映射取默认值
@property
def font_size(self):
    if self._font_size is not None:
        return self._font_size
    return control_metrics(self._size)['font_size']

# ❌ 错误：硬编码默认值
def __init__(self, font_size: int = 14):
```

### `super().__init__()` 与 `disabled`

```python
# ✅ 正确：只传基类参数
super().__init__(**kwargs)

# ❌ 错误：把业务参数传给基类
super().__init__(text=text, type=type, size=size, disabled=disabled, height=height)

# ✅ 正确：使用基类属性（disabled 由基类持有，enabled 是只读取反）
self.disabled = disabled

# ❌ 错误：子类重复定义禁用字段
self._enabled = disabled
```

---

## 11. 属性赋值模式

组件属性分两类：**声明式属性**（`reactive_attr`，首选）与**手写 property**
（含额外逻辑时保留）。两类都由框架统一处理响应式绑定，构造器中直接赋值即可。

### 声明式属性（首选）

```python
from ..attributes import reactive_attr

class Tag(Component):
    text = reactive_attr(default="", invalidates="layout")
    type = reactive_attr(default=None, invalidates="repaint", enum=TextType)
    color: Optional[Color] = reactive_attr(default=None, invalidates="repaint")

    def __init__(self, text="", type=None, color=None, **kwargs):
        super().__init__(**kwargs)
        self.text = text
        self.type = type
        self.color = color
```

- **惰性存储**：未赋值时读取返回 `default`，不存在"setter 依赖字段未初始化"问题。
- **响应式绑定**：赋响应式 getter（Signal/Memo）时自动建立订阅（unmount 清理、
  mount 重建、运行时切换静态值自动解绑）。
- **运行时切换**：静态值 ⇄ 响应式 getter 可自由切换。

### 手写 property（保留场景）

| 场景 | 示例 |
|:---|:---|
| setter 含缓存清理 | `Text.text`（清分行/测量缓存） |
| setter 含子组件重建 / 条件构造 | `Tag.closable`、`Select.value`（`_rebuild_trigger`） |
| setter 含钳制 / 校验 | `Progress.percent`（0~100 钳制） |
| setter 含回调 / 多字段联动 | `Carousel.interval`（重启定时器） |
| getter 为计算默认值（`effective_xxx` 层） | `Button.effective_font_size`、`Divider.line_width` |
| 只读派生 / 代理属性 | `Text.is_truncated`、`Modal.visible` |

### 手写 property 的依赖字段初始化位置

手写 property 的 setter 若在相等守卫中读取私有字段（`if self._x == value`），
该字段必须在**第一次 setter 调用之前**初始化：

- **禁止 `super().__init__()` 之前初始化**；统一放在 `super().__init__()` 之后、
  相关 setter 调用之前，并注释说明哪个 setter 依赖它。
- **唯一例外**：基类 `Component.__init__` 的 kwargs 循环会在 `super().__init__()`
  期间调用同名 property setter（如 `Window` 的 `title/width/height`、`Modal` 的
  `visible`，以及 picker 的虚拟钩子读取字段），此时必须前置初始化并注释原因。

```python
def __init__(self, bar="", **kwargs):
    super().__init__(**kwargs)

    # bar setter 有相等性守卫（守卫会先读字段），super 后、setter 前初始化
    self._bar = ""
    self.bar = bar
```

### 赋值顺序与合法例外

**1. 有依赖关系的属性按依赖顺序赋值：**

```python
import builtins
self._max = builtins.max(1, max_count)
self._value = builtins.max(0, min(value, self._max))
self.size = size
```

**2. setter 有条件判断且 init 阶段条件不满足时，直接赋值私有字段：**

```python
# ✅ items 为空时 active_key setter 会拒绝，直接写私有字段
self._active_key = active_key
self.size = size
```

**3. 与 Python 内建同名的参数**（`max`/`min` 等）不作为 property 名：

```python
import builtins
self._max = builtins.max(1, max_count)   # ✅
# self.max = max(1, max_count)           # ❌ property 名遮蔽内建函数
```

**4. 与基类实例属性冲突**：`width`/`height` 是基类布局结果实例属性；用户可配置
尺寸走 `preferred_width`/`preferred_height` 或 `effective_xxx` 出口，
不定义同名 property。

**5. 非 property 内部状态直接赋私有字段**：如 `self._pressed = False`、
`self._hovered = False`、`self._drag_start_pos = 0`。

**6. 控制流组件例外**：`Switch` / `Match` / `Show` / `For` / `Index` /
`ErrorBoundary` 的直接子组件列表随响应式条件增删重建，属于框架级行为；
其 `create_effect` / `_is_reactive` 用法不受本规范约束。

---

## 12. Property 定义模式

组件必须为所有 `__init__` 参数提供对应的**声明式属性**或**手写 property**。

### reactive_attr

```python
from ..attributes import reactive_attr

class Button(Component):
    type = reactive_attr(default=ButtonType.DEFAULT, invalidates="repaint", enum=ButtonType)
    padding_x: Optional[int] = reactive_attr(default=None, invalidates="layout")
    variant: Optional[ButtonVariant] = reactive_attr(default=None, invalidates="repaint", enum=ButtonVariant)
```

| 参数 | 说明 |
|:---|:---|
| `default` | 未赋值时的默认值（惰性存储，读取时返回） |
| `invalidates` | `"layout"` / `"repaint"` / `None` |
| `enum` | 可选枚举类型；赋值时经 `instance.convert_enum(value, enum)` 转换 |

**invalidates 判定：**

| 属性影响 | invalidates |
|:---|:---|
| 尺寸 / 文本 / 内边距 / 换行 / 行列数 / 对齐 / 布局参与项 | `"layout"` |
| 颜色 / 边框 / 透明度 / 纯视觉状态 | `"repaint"` |
| 与渲染无关的纯状态（行为开关） | `None` |

**类型注解**（mypy 0 错误基线所需）：

```python
color: Optional[Color] = reactive_attr(default=None, invalidates="repaint")  # Optional 具体值必须注解
radius: float = reactive_attr(default=0, invalidates="repaint")             # int 默认值赋 float 需注解
```

**枚举参数**：构造器赋值保留 `self.convert_enum(value, XxxEnum)`（静态值转枚举、
mypy 友好；响应式 getter 由 `convert_enum` 原样透传，descriptor 完成绑定后以
解析值再转换）。

### 手写 property 规范

1. **setter 做相等守卫**（避免不必要的失效 / 重建）
2. **setter 调用 `request_repaint()` 或 `request_layout()`** 触发更新
3. **枚举类型使用 `convert_enum` 统一转换**
4. **缓存清理在 setter 中完成**，而非单独的钩子方法

```python
@text.setter
def text(self, value: str):
    if self._text == value:
        return
    self._text = value
    self._measured_size = None      # 缓存清理
    self.request_layout()
```

### 计算默认值：effective_xxx 出口

```python
from .._metrics import control_metrics

@property
def effective_font_size(self) -> int:
    if self._font_size is not None:
        return int(self._font_size)
    return control_metrics(self._size)["font_size"]
```

> 尺寸映射由 `ui/_metrics.py` 按当前 `Theme` 实例缓存；组件不再维护私有映射表。

### 新增属性决策树

```
setter 需要做什么？
├─ 只有「相等守卫 + 存储 + request_layout/request_repaint」
│    → reactive_attr（枚举带 enum=；Optional/float 显式注解）
└─ 含额外逻辑（缓存清理 / 子组件重建 / 钳制 / 回调 / 计算默认值 / 代理）
     → 手写 property（守卫 + 存储 + 失效；依赖字段 super 后初始化并注释）
```

> 存量 widget 已按本规范全量迁移（M5-2 结束态：无**违规**的「super 前置字段初始化」
> ——仅存 §11 明确允许的例外（Window / Modal / Fullscreen / CheckboxGroup /
> RadioGroup / picker 等，因基类初始化期触发同名 setter 或虚拟钩子所需，代码均带注释
> 说明）；`virtual_table` mixins 待专项重构）。

---

## 13. 浮层宿主模型与生命周期

**目标模型（0.8 / ADR 0004 + 0005）**：一棵声明树 + `OverlayHost` 组件 + 命名语义层。
浮层是组件树中的真实节点，宿主只负责放置 / z 序 / 生命周期；z 序 = 条目插入序
（ADR 0005），层只提供预设。详见 [GUIDE_overlay.md](GUIDE_overlay.md)。

### 基类与放置声明

`OverlayComponent`（`ui/overlay/component.py`，公共面 `from tiny_gui.ui import OverlayComponent`）是浮层组件的公开基类：

- 只提供显隐语义（`show` / `hide` + 声明式 `open`）与
  `default_layer` / `layer=` 放置声明；出层用 `OverlayHandle.close()`（release），
  组件层不提供 `close` / `toggle` / `is_open`；
- **不负责排序 / 布局 / 命中**（由宿主与命名层负责）；
- 惰性 adopt：挂载不建层，首次 `show()`（或显式 `adopt`）才采用；
- 子类可重写 `visible`、`show()`/`hide()`（需自行保证与宿主语义一致）；
  `Message` 视图不重写 `show`，条目增删由 `window.message` 服务驱动。

```python
from tiny_gui.ui import OverlayComponent, Text

class MyPanel(OverlayComponent):
    default_layer = "modal"        # 或构造参数 layer="modal"；None = 内联

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.add_child(Text("内容"))

panel = MyPanel()
page.add_child(panel)              # 声明在页面里（logical_parent=page）
panel.show()                       # 首次 show() 惰性 adopt
```

### 宿主与命名层

```
Window（平台根：平台窗口 / 事件 / 焦点 / 渲染器 / 定时器 / 动画）
└── OverlayHost（唯一直接子组件，tight = 窗口；公开、可配置、可嵌套）
    ├── BaseLayer（内容区，tight = 窗口，多 child）
    ├── OverlayLayer "loading"（tight = 窗口，多 child）
    ├── OverlayLayer "modal"
    ├── OverlayLayer "message"
    ├── OverlayLayer "notification"
    ├── OverlayLayer "popover"（含 dropdown/fixed/sticky 别名）
    ├── OverlayLayer "tooltip"
    └── OverlayLayer "fullscreen"
```

| 组件 | 职责 |
|:---|:---|
| `Window` | 平台窗口、事件循环、`FocusManager`、`TimerManager`、`AnimationManager`、renderer、主题监听、帧调度 |
| `OverlayHost` | 唯一内容根；维护 `BaseLayer` + 命名语义层 + 条目插入序；统一 layout / paint / hit-test / 焦点遮挡；`adopt / release / dispose`；`_visual_layers()`（内部）声明视觉组 |
| `BaseLayer` | 内容区视觉层：多子组件按树序布局/绘制；对命中透明 |
| `OverlayLayer` | 一个**命名语义层**（布局容器，非 z 序 band）：多 child；未锚定 child 用 loose 窗口约束 + `(0,0)`；锚定 child 按 `OverlayPlacement`；不负责绘制/命中/视觉组；对命中透明 |
| `OverlayHandle` | `show_overlay` 返回的句柄：`component / is_open（可见）/ is_adopted（在层内）/ close（release）/ dispose / to_front / to_back` |
| `Overlay` | 声明式包装器：child adopt/release、context 作用域、child/layer 变化重入 |
| 条目记录 | 宿主私有元数据（barrier / owner / placement / dismiss / activity），不公开 |

关键不变量：

- **单根**：`Window._children == [host]`；内容与浮层都在 host 子树内。
- **z 序唯一来源**：条目插入序（`_records._entries`，底 → 顶）；新 adopt / `show()` /
  服务新增条目追加到栈顶（显示即置顶）；层名与层顺序不参与 z 序。
- **层名别名**：`LAYER_ALIASES`（`dropdown` / `fixed` / `sticky` → `popover`）在宿主入口
  解析为规范层，不产生独立层。
- **约束**：host / layer 自身 tight 窗口尺寸；层内未锚定 child 收到 **loose** 窗口约束并
  定位 `(0, 0)`（仍按窗口坐标绘制）。
- **命中三态**：命中浮层组件 → 返回该组件；barrier 条目未命中 → `None`（不穿透）；
  其余未命中 → `BaseLayer`，再到 fallback（通常为 Window）。
- **焦点遮挡**：内容组件看所有可见 barrier 条目；条目内组件只看其上方条目的 barrier；
  `focus_trap` 条目（默认 modal / loading / fullscreen）把 Tab 限制在该条目及其上方条目内。
- **视觉组**：内容区 → `BASE_LAYER`；每个可见条目 → 条目根组件自身（token 顺序 =
  插入序）；隐藏 / release 条目不声明 token；嵌套宿主条目归 `BASE_LAYER`
  （`Window._layer_dirty_reports` 沿父链归因）。
- **公开 API**：`Window.add_child` / `children`（仅内容区）/ `insert_child` /
  `remove_child` / `replace_child` / `show_overlay` / `overlays` / `window.overlay_host`；
  `Modal` / `ModalMask` 是**单组件**（自身 modal 层条目，遮罩自绘），不是控制器。

### 浮层生命周期契约

所有浮层（含不继承 `OverlayComponent` 的普通组件）遵循统一契约：

- **惰性采用**：`OverlayComponent` 挂载不建层；首次 `show()` / `open=True` / 显式
  `adopt()` 才采用；默认可见的容器型浮层（服务视图）挂载时采用。
- **采用即挂载**：adopt 经宿主在**调用方 context 作用域**内 `mount()`；已属于内容区/
  旧父组件的组件会被摘下改由层持有（不卸载）。
- **release ≠ 销毁**：release 只隐藏（`visible=False`）并出层，**layer 保留**
  （实例与层表面可复用）；不调用 `unmount()`。
- **销毁走 `dispose`**：出层并卸载层子树、从宿主移除；`dispose` 是**终态**
  （再次 adopt 抛 `RuntimeError`）。组件所有者在 `on_unmount` 中调用 dispose，
  避免隐藏层残留；命令式浮层由延迟销毁兜底退出动画。
- **生命周期所有权（owner）**：每个条目记录声明者（已有声明 > 采用前父组件 >
  显式 owner > Window）；`Component.unmount()` 调用
  `host.dispose_owned_by(self)` 级联销毁 owner 名下全部浮层（含 release 后的隐藏条目）。
  `owner=None` 不参与级联，只能显式 dispose。
- **`dispose_owned_by` 与重入**：owner 销毁浮层会摘层，`Component.unmount()` 递归子组件
  必须遍历 `list(self.all_children)` 快照（原地迭代会跳过/遗漏节点）。
- **动态子组件自动挂载**：`add_child()` / `insert_child()` / `replace_child()` 在父组件
  已挂载时自动挂载新子组件（与 `remove_child` 对称），浮层内重建子树无需手动 `mount()`。
- **窗口销毁统一卸载**：浮层是树子组件，`Window.unmount()` 通过组件树统一卸载
  （含隐藏层）；`Window.close()` 清理宿主条目。不存在"扫描栈外组件"的兜底路径。

### 多窗口与组件归属（0.10+）

`App` 持有唯一 `EventLoop` 与线程级 `IMessageLoop`；窗口只是注册项（ADR 0007）。
组件归属由树解析：

```text
Component.get_root_window()
  → mount 时缓存的 _owner_window
  → parent 链
  → logical_parent 链
  → None（未挂载）
```

- `Window.__init__` 不再注册进程级 current window；`get_current_window()` /
  `set_current_window()` 在 0.10 删除。
- 未挂载组件返回 `None`；测量/渲染在挂载后执行。
- `active_window` / `get_active_window()` 只用于应用级命令（托盘恢复、未声明归属的
  命令式浮层），不参与组件归属。
- 已挂载组件跨窗口 reparent 抛 `ValueError`，需卸载后重建。
- 单窗口兼容：`Window.run()` 内部创建隐式 `App`，行为与 0.9 一致。

```python
from tiny_gui import App

app = App()
a = app.create_window(title="A", child=page_a)
b = app.create_window(title="B", child=page_b)
app.run()  # 关闭任一窗口不影响其他窗口；最后窗口关闭退出
```

测试通过 `conftest.py` 的 autouse fixture 清理 active window / current app；
headless 多窗口用 `App.attach_window()` + `HeadlessRunner`，不要对 headless 调 `App.run()`。

### 响应式状态统一管理

组件的响应式属性绑定统一存储在 `_reactive_bindings: Dict[str, ReactiveBinding]` 中
（取代原先的多个数据结构）。`ReactiveBinding` 是 dataclass，包含 `cleanup` 和 `getter`
两个字段。`create_effect` 创建的副作用清理函数存储在 `_effect_cleanups` 列表中。

`unmount()` 时属性绑定的订阅被清理，getter 保留到 `_detached_bindings:
Dict[str, Callable]`；再次 `mount()` 时按保留的 getter 逐个重建订阅。
运行时将属性切换为静态值时，对应 `_detached_bindings` 条目同步移除。

### 组件首选尺寸

基类 `Component` 预留 `preferred_width`/`preferred_height` property（默认 `None`
表示自适应）。所有需要指定固定宽高的组件（SizedBox、Container、Positioned 等）
统一使用此属性，不再各自定义 `fixed_width`/`fixed_height`。

---

## 14–16. children / convert_enum / 颜色

### children 默认值

MenuItem、TreeNode 等数据节点类的 `children` 参数默认值应为 `None` 而非 `[]`：

```python
# ✅ 正确：默认 None，显式传入时才创建列表
class MenuItem:
    def __init__(self, key: str, label: str, children: List['MenuItem'] = None):
        self.children = children  # None 或传入的列表

# ❌ 错误：默认 [] 会导致所有实例共享同一个列表
# 且测试通常期望未传入时为 None
self.children = children or []
```

原因：`None` 明确表示"未传入"，与"传入了空列表"语义不同；避免可变默认参数陷阱；
`if item.children:` 对 `None` 和 `[]` 都是 falsy，行为一致。

### convert_enum 字符串格式

| 格式 | 示例 | 说明 |
|:---|:---|:---|
| 枚举值原样 | `"primary"` | 直接匹配枚举的 value |
| kebab-case | `"top-right"` | 自动转换为 `top_right` 再匹配 |
| 大写 | `"PRIMARY"` | 转换为小写后匹配 |

```python
# 以下写法等价
Notification(placement="top-right")   # kebab-case
Notification(placement="top_right")   # snake_case
Notification(placement=NotificationPosition.TOP_RIGHT)  # 枚举
Notification(placement="top")         # 中位（仅水平居中，top/bottom 支持）
```

### 颜色转换

颜色转换统一使用 `Color.from_hex()` / `Color.to_rgb()`，禁止在组件中重复定义
`_hex_to_rgb`。主题 token（`theme_manager.current_theme.X`）**已是 `Color` 实例**，
可直接使用，无需任何转换：

```python
# ✅ 正确：使用 Color 工具方法解析用户传入的颜色字符串
rgb = Color.from_hex('#1677FF').to_rgb()

# ✅ 正确：主题 token 直接就是 Color 实例
color = theme_manager.current_theme.primary  # 直接传给渲染层 / Color.mix / with_alpha

# ❌ 错误：对主题 token 做 from_hex/to_rgb 往返
hex_str = f"#{theme_manager.current_theme.primary.r:02x}..."

# ❌ 错误：在组件中重复定义 _hex_to_rgb
@staticmethod
def _hex_to_rgb(hex_color: str) -> tuple:
    hex_color = hex_color.lstrip('#')
    return (int(hex_color[0:2], 16), int(hex_color[2:4], 16), int(hex_color[4:6], 16))
```

---

## 17. effective_xxx 完整示例

### 核心原则

| 原则 | 说明 |
|:-----|:-----|
| **具体值优先** | 用户显式传入的具体值（`_xxx is not None`）优先于从 `type`/`size` 枚举派生的值 |
| **effective_xxx 统一出口** | 布局和渲染代码只读取 `effective_xxx`，不直接访问 `_xxx` 或枚举映射表 |
| **语义分离** | `type`/`size` 是「意图」，具体值是「精确覆盖」，`effective_xxx` 是「最终结果」 |
| **命名避免冲突** | `effective_xxx` 避免与基类属性（`width`/`height`）冲突 |

### 优先级链

```
用户显式传入的具体值（_xxx is not None）
        ↓ 有则使用
从 type/size 枚举派生的值（共享 metrics / 语义色 helper）
        ↓ 有则使用
主题 token 默认值
```

### 规范定义

**1. 构造器参数：具体值默认为 `None`**

```python
def __init__(
    self,
    type: Union[ButtonType, str] = ButtonType.DEFAULT,
    size: Union[ComponentSize, str] = ComponentSize.MEDIUM,
    color: str = None,
    height: int = None,
    font_size: int = None,
    **kwargs
):
```

**2. 私有存储：枚举值和具体值分开存储**

```python
self._type = ...
self._size = ...
self._color = color          # None 表示"未指定，使用枚举派生"
self._height = height        # None 表示"未指定，使用枚举派生"
self._font_size = font_size  # None 表示"未指定，使用枚举派生"
```

**3. effective_xxx 只读 property**

```python
from .._metrics import control_metrics
from .._semantic_colors import resolve_color

@property
def effective_height(self) -> int:
    if self._height is not None:
        return self._height
    return control_metrics(self._size)['height']

@property
def effective_font_size(self) -> int:
    if self._font_size is not None:
        return self._font_size
    return control_metrics(self._size)['font_size']

@property
def effective_color(self) -> Color:
    return resolve_color(self._color, self._type, default_token="text_secondary")
```

**4. 渲染和布局代码只使用 effective_xxx**

```python
# ✅ 正确
def render(self, context):
    color_hex = self.effective_color
    h = self.effective_height
    fs = self.effective_font_size
    ...

# ❌ 错误：render/layout 中直接访问枚举映射或私有字段
def render(self, context):
    color_map = {ButtonType.PRIMARY: theme_manager.current_theme.primary, ...}
    color_hex = color_map.get(self.type, ...)  # 忽略了 self._color
    h = control_metrics(self.size)['height']  # 忽略了 self._height
```

### 具体值 setter 规范

具体值的 setter 应在值变化时触发 `request_repaint()` 或 `request_layout()`：

```python
@property
def color(self) -> Optional[str]:
    return self._color

@color.setter
def color(self, value: Optional[str]):
    if self._color != value:
        self._color = value
        self.request_repaint()

@property
def height(self) -> Optional[int]:
    return self._height

@height.setter
def height(self, value: Optional[int]):
    if self._height != value:
        self._height = value
        self.request_layout()
```

> 具体值 getter 返回 `Optional`（可能为 `None`），`effective_xxx` 返回确定类型
> （`int`/`str`），两者职责不同。

### 与基类属性冲突

```python
# ✅ 正确：使用 effective_height 避免与基类 self.height 冲突
@property
def effective_height(self) -> int:
    if self._height is not None:
        return self._height
    return control_metrics(self._size)['height']

# ❌ 错误：与基类 Component.height 冲突，setter 会覆盖布局后的实际高度
@property
def height(self) -> int:
    if self._height is not None:
        return self._height
    return control_metrics(self._size)['height']
```

### 完整示例：Tag

**改造前**（只读 property 直接返回枚举派生值，无法覆盖）：

```python
@property
def tag_height(self) -> int:
    return tag_metrics(self._size)['height']

@property
def font_size(self) -> int:
    return tag_metrics(self._size)['font_size']
```

**改造后**（具体值优先 + effective_xxx）：

```python
def __init__(self, text="", type=ButtonType.DEFAULT, size=ComponentSize.MEDIUM,
             color: str = None, height: int = None, font_size: int = None, ...):
    self._color = color
    self._height = height
    self._font_size = font_size
    ...
    self.text = text
    self.type = type
    self.size = size

@property
def effective_height(self) -> int:
    if self._height is not None:
        return self._height
    return tag_metrics(self._size)['height']

@property
def effective_font_size(self) -> int:
    if self._font_size is not None:
        return self._font_size
    return tag_metrics(self._size)['font_size']

@property
def effective_color(self) -> str:
    if self._color is not None:
        return self._color
    colors = self._get_colors()
    return colors['text']

def render(self, context):
    h = self.effective_height
    fs = self.effective_font_size
    color_hex = self.effective_color
    ...
```

### 适用范围

| 属性类别 | 枚举参数 | 具体值参数 | effective_xxx | 适用组件 |
|:---------|:---------|:-----------|:--------------|:---------|
| 颜色 | `type` | `color` | `effective_color` | Tag, Badge, Progress, Alert, Button |
| 高度 | `size` | `height` | `effective_height` | Button, Tag, Input, Avatar |
| 字体大小 | `size` | `font_size` | `effective_font_size` | Button, Tag, Input, Avatar, Badge |
| 内边距 | `size` | `padding_x` | `effective_padding_x` | Button, Tag, Input |
| 头像尺寸 | `size` | `avatar_size` | `effective_avatar_size` | Avatar |
| 进度条高度 | `size` | `bar_height` | `effective_bar_height` | Progress |

---

## 18. 坐标、绘制与命中测试

**核心原则：坐标计算在 layout 阶段完成；组件在局部 (0,0) 坐标系渲染，
定位平移由框架 `paint()` 统一处理。**

### 坐标命名

| 属性 | 含义 | 设置时机 |
|------|------|----------|
| `offset_x, offset_y` | 相对父组件的偏移量 | `set_bounds_internal()` 在 layout 中设置 |
| `x, y` | 窗口绝对坐标（惰性缓存） | `update_absolute_position()` 按需递归计算 |
| `_position_dirty` | 绝对坐标缓存脏标记 | 父组件位置变化时置 True |

### 渲染生命周期

```
layout(constraints)                        ← 计算尺寸和局部坐标
  → child.set_bounds_internal(offset_x, offset_y, w, h)  ← 设置子组件相对位置
paint(context)                             ← 框架级绘制入口（由 Window / 父组件调用）
  → save → translate(offset_x, offset_y) → render → restore
  → 递归调用 child.paint()
update_absolute_position()                 ← 按需递归计算绝对坐标（hit-test / 弹层 / 事件消费）
```

### paint() 框架入口

基类 `Component.paint()` 是框架统一的绘制入口：负责可见性检查、视口剔除、定位平移
与状态保存。组件**不覆写 paint()**，而是覆写 `render()` 实现局部坐标下的绘制内容：

```python
def paint(self, context: IGraphicsContext):
    """框架级绘制入口：负责组件定位，render 只绘制局部坐标。"""
    if not self.visible:
        return
    if self._is_outside_viewport():   # 视口剔除
        return
    context.save()
    context.translate(self.offset_x, self.offset_y)
    self.render(context)
    context.restore()
```

### 视口剔除与 paint_bounds 契约

Window 每帧绘制前把可见区（逻辑像素）写入 `_paint_clip_size`，`paint()` 据此跳过
**完全在窗口外**的**叶子组件**（渲染目标本就裁剪不可见内容，跳过的是纯开销；
64px 保守余量兼容小幅溢出）。规则：

| 规则 | 说明 |
|:---|:---|
| **只有叶子被剔除** | 容器始终递归（`_children` / `virtual_children` 非空不剔除），子组件可能在父容器边界之外绘制（Badge 角标、Stack 定位等），由子节点各自判断 |
| **`paint_bounds()` 声明溢出** | 默认返回布局矩形 `(0, 0, width, height)`；在布局矩形外绘制的组件必须重写并返回保守边界（`Shadow` = 布局矩形 ∪ 阴影矩形；`Transform` = 平移精确 / 旋转缩放取外接圆；`Badge` = 布局矩形 ∪ 角标矩形） |
| **绘制期变换禁用子树剔除** | 对子树施加绘制期变换的组件（`Transform`）置 `_allows_subtree_culling = False` |
| **不影响命中测试** | 剔除只跳过绘制；`find_component_at` / `contains_point` 语义不变 |

```python
# ✅ 正确：组件在布局矩形外绘制（如角标、阴影、光晕）时重写 paint_bounds
def paint_bounds(self) -> Tuple[float, float, float, float]:
    """布局矩形 ∪ 溢出区域（局部坐标 x, y, w, h）。"""
    return (0.0, -4.0, self.width + 8.0, self.height + 4.0)

# ❌ 错误：在布局矩形外绘制但不重写 paint_bounds → 贴近窗口边缘时被误剔除
def render(self, context):
    context.draw_ellipse(Rect(self.width, -6, 12, 12), fill_color=red)
```

### 叶子组件 render 规范

叶子组件（无子组件）在 `render()` 中**全部以局部坐标 (0,0) 为原点**绘制，
不得使用 x/y 或自行 translate：

```python
def render(self, context: IGraphicsContext):
    rect = Rect(0, 0, self.width, self.height)
    context.draw_rectangle(rect, fill_color=bg_color)
    text_x = (self.width - text_width) // 2
    text_y = (self.height - text_height) // 2
    context.draw_text(self.label, Rect(text_x, text_y, ...), font, color)
```

### 容器组件 render 规范

容器组件在 `render()` 中**直接调用 `child.paint(context)`**，不做任何坐标操作：

```python
def render(self, context: IGraphicsContext):
    # 渲染自身装饰（背景、边框等）使用局部坐标
    bg_rect = Rect(0, 0, self.width, self.height)
    context.draw_rectangle(bg_rect, fill_color=bg_color)

    # 子组件定位由各层 paint() 的 translate(offset) 完成
    for child in self._children:
        if child.visible:
            child.paint(context)
```

### 效果组件 render 规范

Opacity / Transform / ClipRect 等包装器覆写 render() 叠加效果，再调用 `child.paint()`：

- 自身**不再** save/translate(offset)/restore（外层 paint() 的 restore 会兜底清除
  opacity/transform 状态）。
- ClipRect 仍使用 `save_clip() / clip_rect(0, 0, w, h) / restore_clip()`。

```python
class Opacity(Component):
    def render(self, ctx: IGraphicsContext):
        if not self._child or self.opacity <= 0:
            return
        if self.opacity < 1.0:
            ctx.set_opacity(self.opacity)
        self._child.paint(ctx)

class Transform(Component):
    def render(self, ctx: IGraphicsContext):
        if not self._child:
            return
        w, h = self.width, self.height  # 变换枢轴为局部中心
        if self.dx or self.dy:
            ctx.translate(self.dx, self.dy)
        if self.rotation:
            ctx.rotate(self.rotation, w / 2, h / 2)
        self._child.paint(ctx)
```

### 效果组件命中测试规范

效果组件覆写 render() 叠加渲染变换，**必须同步覆写 find_component_at()**，
保证视觉位置与可点击区域一致（渲染变换与命中测试同源）：

```python
class Transform(Component):
    def find_component_at(self, x, y):
        # 命中点逆变换到子组件局部坐标再递归（render 变换序列 p' = S(R(T(p))) 的镜像）
        # 1. 逆缩放（围绕局部中心缩放 1/sx, 1/sy；sx/sy 为 0 时仅命中自身）
        # 2. 逆旋转（围绕局部中心取反角度，y 向下顺时针约定与渲染层一致）
        # 3. 逆平移（减去 dx/dy）
        # 命中边界 = Transform 自身尺寸（contains_point），子组件溢出部分不可命中
        if not self.visible or not self.contains_point(x, y):
            return None
        ...
        return child.find_component_at(px - child.offset_x, py - child.offset_y) or self

class Opacity(Component):
    def find_component_at(self, x, y):
        if not self.visible or self.opacity <= 0:
            return None  # 透明不可见也不可命中（与 render 跳过子树一致）
        return super().find_component_at(x, y)

class ClipRect(Component):
    def find_component_at(self, x, y):
        if not self.visible or not self.contains_point(x, y):
            return None  # 命中限制在裁剪矩形内，裁剪区外不可命中
        ...
```

要点：

- 只覆写 `find_component_at`（局部坐标接口）；`hit_test`（窗口坐标矩形判定）保持基类。
- 命中边界 = 效果组件自身尺寸（与 Flutter 的 Transform 一致），不做子组件溢出扩展。
- 旋转/缩放约定与渲染层一致：正角为 y 向下顺时针、围绕局部中心。

### 滚动容器的偏移处理

可滚动容器（如 ListView）在 layout 时把滚动偏移**直接烤进子组件的 offset**
（`set_bounds_internal(current_y - self.scroll_offset, ...)`），渲染（paint 的
translate(offset)）与命中测试（find_component_at 的 `x - child.offset_x`）天然一致。
**不要**新增独立的 `get_child_offset()` 钩子，也**不要**在 find_component_at 中重复
减去滚动偏移。

### 事件坐标与命中测试契约

- `MouseEvent.x / y`：**窗口客户区坐标**。仅用于 window 的 find_component_at 首调
  与弹层绝对定位（如 tooltip.show(abs_x, abs_y)）。
- `event.local_x / event.local_y`：**相对 current_target 的局部坐标**，handler 内直接
  使用。底层经 `current_target.get_absolute_position()` 按需刷新绝对坐标，不依赖
  惰性缓存 x/y。三阶段分发（capture / target / bubble）都会设置 current_target，
  因此 handler 中 `event.local_x` 恒等于相对当前处理组件的坐标。
- 组件内**禁止**手写 `event.mouse.x - self.x`（会读到惰性缓存脏值），也**禁止**在
  handler 中调用 `get_absolute_position()` 换算局部坐标（`Component.to_local_position()`
  已废弃删除）；一律读 `event.local_x / event.local_y`。
- 测试直接调用 handler 时必须手动设置 `evt.current_target = comp`，模拟分发系统行为。

| 接口 | 参数坐标系 | 说明 |
|------|-----------|------|
| `find_component_at(x, y)` | 相对当前组件的局部坐标 | 命中的主干；递归时 `child_x = x - child.offset_x` |
| `contains_point(x, y)` | 相对当前组件的局部坐标 | 矩形区域判定 |
| `hit_test(wx, wy)` | 窗口坐标 | 自身窗口矩形判定（opaque 拦截、光标重置等） |

### 错误模式

```python
# ❌ 错误1：在 render 中自行 save/translate(offset)/restore —— paint() 已处理定位，会造成双重平移
def render(self, context):
    context.save()
    context.translate(self.offset_x, self.offset_y)
    # ... 绘制
    context.restore()

# ❌ 错误2：用 x/y（绝对坐标）渲染 —— render 只接受局部坐标
def render(self, context):
    rect = Rect(self.x, self.y, self.width, self.height)
    context.draw_rectangle(rect, fill_color=bg_color)

# ❌ 错误3：在 render 中直接调用 child.render(context) —— 会跳过子组件的 paint() 定位平移
def render(self, context):
    for child in self._children:
        if child.visible:
            child.render(context)
```

### 关键要点

1. **render 不计算坐标、不平移**：定位统一由 `paint()` 的 translate(offset_x, offset_y) 完成。
2. **叶子组件用局部坐标 (0,0)**：所有绘制操作以 (0,0) 为原点。
3. **容器组件调 `child.paint()`**：不要直接调 `child.render()`。
4. **滚动偏移烤进 offset**：可滚动容器在 `set_bounds_internal` 中直接减 `scroll_offset`。
5. **clip_rect 用局部坐标**：如 `context.clip_rect(0, 0, self.width, self.height)`。
6. **`offset_x/offset_y` 只在 layout 中设置**：render 中不应修改。
7. **x/y 是惰性绝对坐标缓存**：仅在 hit-test、弹层定位时经 `get_absolute_position()` /
   `update_absolute_position()` 消费。
8. **事件坐标统一走 `event.local_x/local_y`**。
9. **效果组件命中与渲染同步**：Transform 逆变换递归、Opacity(opacity<=0) 不命中、
   ClipRect 限裁剪区。

### 适用范围

叶子组件（Button / Text / Icon / Image / Avatar / Tag / Progress / Divider / Switch /
Slider / Rate / Radio / Checkbox / Select / Transfer / Input）、布局组件（Column / Row /
ListView / Wrap / Stack / GridView / Align / Padding / Center / SizedBox / Flexible /
Scrollbar / Splitter）、显示组件（Card / Badge / Collapse / Carousel / Tree / Table / Timeline）、
反馈组件（Tooltip / Popover / Alert / Loading / Notification / Drawer / Console）、
控制流组件（Switch / Match / Show / For）、导航组件（Tabs / Menu / Breadcrumb /
Pagination / Steps）、动画组件（AnimatedProps）、效果组件（Opacity / Transform /
ClipRect / ClipPath / Shadow / Border / Background / Visible / Disabled）、
其他（Shortcuts / Actions / MediaQuery / RouterView）。

---

## 19. 子组件布局完整性

**核心原则：在 `layout()` 中布局子组件时，必须使用
`child.set_bounds_internal(x, y, w, h)` 设置子组件的完整位置和尺寸，
严禁只设置 `child.offset_x` / `child.offset_y`。**

`set_bounds_internal()` 会同时设置 `offset_x`、`offset_y`、`width`、`height`
四个属性，并递归更新子组件的绝对坐标。如果只手动设置 offset 而不设 width/height，
依赖父组件指定尺寸的组件（如 `Container`）将以 0×0 渲染，导致内容不可见。

### 标准布局流程

```
父组件 layout(constraints):
  1. 为子组件创建子约束 child_constraints
  2. child_w, child_h = child.layout(child_constraints)    ← 子组件计算尺寸
  3. child.set_bounds_internal(x, y, child_w, child_h)    ← 设置位置 + 尺寸 + 绝对坐标
  4. 更新自身 width / height
  5. return (width, height)
```

```python
# ✅ 正确
def layout(self, constraints: BoxConstraints):
    if self._child:
        size = self._child.layout(constraints)
        self._child.set_bounds_internal(0, 0, size[0], size[1])
        self.width = size[0]
        self.height = size[1]
        return size
    ...

# ✅ 正确：带偏移的定位
def layout(self, constraints: BoxConstraints):
    if self._child:
        child_w, child_h = self._child.layout(constraints)
        child_x = (self.width - child_w) // 2      # 居中对齐
        child_y = (self.height - child_h) // 2
        self._child.set_bounds_internal(child_x, child_y, child_w, child_h)
        return (self.width, self.height)
```

```python
# ❌ 错误：只设 offset，不设 width/height
# Container 等组件的 width/height 为 0，导致渲染不可见
def layout(self, constraints: BoxConstraints):
    if self._child:
        size = self._child.layout(constraints)
        self._child.offset_x = 0      # ❌ 子组件 width 仍为 0
        self._child.offset_y = 0      # ❌ 子组件 height 仍为 0
        self.width = size[0]
        self.height = size[1]
        return size
```

### Padding 与 Container 语义差异

`Padding` 与 `Container` **共享 insets 计算**（`ui/layouts/_insets.py` 的
`normalize_insets` / `deflate_constraints` / `inflate_size`），但**不合并类**：

- `Padding` 是 shrink-wrap：自身尺寸 = 子组件尺寸 + padding；
- `Container` 在无 `preferred_width` 且父约束有限时填充可用宽度（高度仍由内容决定），
  并支持 margin / alignment / 额外 constraints；
- 强行让 `Padding` 继承 `Container` 会改变填充语义，属于禁止操作。

```python
from tiny_gui.ui.layouts._insets import deflate_constraints, inflate_size, normalize_insets

padding = normalize_insets((8, 12, 8, 12))       # (l, t, r, b)
child_constraints = deflate_constraints(parent, padding)
width, height = inflate_size(child_w, child_h, padding)
```

**为什么只设 offset 不够？**

- `layout()` 返回的只是尺寸元组，不会自动赋值给子组件的 `width`/`height`。
- 有些组件的 `layout()` 不设置 `self.width`/`self.height`（如 `Container`），
  依赖父组件通过 `set_bounds_internal()` 指定最终尺寸。
- `Button` 等能"正常显示"是因为它们自己设了尺寸，不意味着所有组件都如此。

### 已修复的违规组件（参考范例）

| 文件 | 组件 |
|:---|:---|
| `ui/feedback/loading.py` | `Spin` |
| `ui/feedback/simple_loading.py` | `SimpleLoading`, `DotLoading` |
| `ui/effects/opacity.py`, `ui/effects/transform.py`, `ui/effects/clip_rect.py` | `Opacity`, `Transform`, `ClipRect` |
| `ui/display/animated_props.py` | `AnimatedProps` |

### 检查方法

```bash
# 搜索只设 offset 不设 bounds 的模式
rg "_child\.offset_x = 0" --glob "*.py"
rg "_child\.offset_y = 0" --glob "*.py"
```

**新增组件时必须遵守：布局子组件 → `set_bounds_internal()`。**

---

## 20. 模块依赖与导入源

框架按"核心层 < 主题层 < 平台层 < UI 层"的依赖方向组织代码。**严禁反向依赖**，
且**统一资源必须从核心层导入**。

```
core/graphics.py (Rect, Color, Font, DEFAULT_FALLBACK_FAMILIES)  ← 最底层，无依赖
    ↑
core/animation.py, core/reactive.py, ...                         ← 核心层其他模块
    ↑
theme/ (theme.py, palette.py, manager.py)                         ← 主题层，从 core 导入值类型
    ↑
platform/rendering.py (IGraphicsContext, IRenderer, Path)         ← 平台抽象层
    ↑
platform/windows/ (d2d_renderer.py, system.py, window.py, ...)    ← 平台实现层
    ↑
ui/ (所有组件)                                                    ← UI 层，从 core 导入值类型，从 platform 导入接口
```

> `libs/` 为独立基础工具层（如 `lru_cache.py`），仅依赖 `core`（`core.logger`），
> 供 `platform` / `ui` 使用，不参与上述主题/平台依赖链。

### 纯值类型 vs 平台抽象

| 类型分类 | 定义位置 | 导入源 | 说明 |
|:---|:---|:---|:---|
| **纯值类型**（`Rect`、`Color`、`Font`、`DEFAULT_FALLBACK_FAMILIES`） | `core/graphics.py` | `from ..core import Rect, Color, Font` | 只描述"是什么"，不涉及"怎么画"，平台无关 |
| **平台抽象接口**（`IGraphicsContext`、`IRenderer`、`Path`） | `platform/rendering.py` | `from ..platform.rendering import IGraphicsContext` | 定义"怎么画"，依赖具体后端实现 |

### 导入源规范

```python
# ✅ 正确：值类型从 core 导入，平台接口从 platform.rendering 导入
from ..core import Rect, Color, Font
from ..platform.rendering import IGraphicsContext

# ❌ 错误：值类型从 platform.rendering 导入（运行时会失败）
from ..platform.rendering import IGraphicsContext, Rect, Color, Font
```

**为什么值类型必须从 `core` 导入？**

1. **依赖方向正确**：`core` 是最底层，不应反向依赖 `platform`。
2. **可测试性**：`Color`、`Font` 的解析逻辑可脱离任何渲染后端独立测试。
3. **主题层解耦**：`theme/` 可直接使用 `Color` 类型，无需绕道 `platform`。
4. **框架惯例**：符合 Flutter（`painting/`）、Element 等框架的做法。

**强制机制**：`platform/rendering.py` 通过 `TYPE_CHECKING` 守卫引用值类型
（仅用于类型注解），运行时该模块**不持有** `Rect`/`Color`/`Font`/
`DEFAULT_FALLBACK_FAMILIES` 这些名字。因此 `from ..platform.rendering import Rect`
在运行时会抛 `ImportError`，从机制上杜绝错误导入源。

**图标统一从 `display.icons` 导入**（A9）：`display` 包不再星导出图标工厂，
避免数百个图标名污染公共命名空间与组件名冲突。

> 品牌图标（社交平台 / 云厂商 / 操作系统 / 编程语言 / 商业产品 logo）**不随框架分发**：
> 第三方商标涉及许可与背书风险，`icons` 只保留通用语义图标。应用需要品牌标识时
> 自备素材，用 `Icon(svg=...)` 内联。

```python
from tiny_gui.ui.display.icons import Home, Close
# 或
from tiny_gui.ui.display import icons
icons.Home
```

### 各层导入规范速查

| 所在层 | 导入值类型 | 导入平台接口 | 示例 |
|:---|:---|:---|:---|
| `core/` 内部 | `from .graphics import Rect, Color, Font` | 不允许导入 platform | `core/animation.py` 的 `ColorTween` |
| `theme/` | `from ..core import Color` | 不允许导入 platform | `theme/tokens.py` 的 `get_lighter_color` |
| `platform/` 内部 | `from ..core import Rect, Color, Font` | `from .rendering import IGraphicsContext` | `platform/windows/d2d_renderer.py` |
| `ui/` 二级目录（`ui/core.py`） | `from ..core import Rect, Color, Font` | `from ..platform.rendering import IGraphicsContext` | `ui/core.py` |
| `ui/` 三级目录（`ui/display/button.py`） | `from ...core import Rect, Color, Font` | `from ...platform.rendering import IGraphicsContext` | `ui/display/button.py`, `ui/window/window.py` |
| `ui/` 四级目录（`ui/display/virtual_table/`） | `from ....core import ...` | `from ....platform.rendering import ...` | `ui/display/virtual_table/table.py` |
| `tests/` | `from tiny_gui.core import ...` | `from tiny_gui.platform.rendering import ...` | `tests/platform/test_rendering.py` |
| `examples/` | `from tiny_gui.core import ...` | `from tiny_gui.platform.rendering import ...` | `examples/core/demo_animation_explicit.py` |

### 禁止清单

| 禁止行为 | 说明 |
|:---|:---|
| `core/` 模块 `from ..platform.rendering import ...` | 核心层禁止反向依赖平台层 |
| `theme/` 模块 `from ..platform.rendering import Color/Font/Rect` | 主题层应从 `core` 导入值类型 |
| 新代码 `from ..platform.rendering import Rect, Color, Font` | 值类型应从 `core` 导入 |
| 在 `core/graphics.py` 中 `from ..platform import ...` | 会形成循环导入 |

### 新增图形值类型时的流程

1. **定义在 `core/graphics.py`**，保持纯值类型语义。
2. **在 `core/__init__.py` 的 `__all__` 中导出**。
3. **在 `platform/rendering.py` 的 `TYPE_CHECKING` 块中添加导入**（仅供类型注解）。
4. **更新本章节的导入规范速查表**。

---

## 21. store 使用规范

### createStore（`core/store.py`）

```python
todos, set_todos = create_store([{"id": 1, "text": "学习", "done": False}])

todos[0]["done"] = True                     # ✅ 就地更新（路径级通知）
set_todos(0, "done", False)                 # ✅ 路径 setter
set_todos(produce(lambda d: d.append(item)))  # ✅ draft 批量突变
set_todos(reconcile(new_list))              # ✅ 引用保留式整体替换
raw = unwrap(todos)                         # ⚠️ 仅序列化/调试（写它不通知）
```

规则：

1. **store 不是 getter**（`is_reactive(store)` 为 False）。`Text(text=store.x)` 是构造时
   快照；响应式展示一律用 memo 绑定模式（D5）：
   `Text(text=create_memo(lambda: store.x.y))`。
2. **禁止用不可变更新 + `set_store` 混写**同一份数据；store 的错误用法是"替换整表"
   而丢失细粒度（除 reconcile 场景外优先就地更新）。
3. **`For` 集成**：`For(each=store_list, key=..., builder=...)` 直接支持 store 列表；
   行内字段突变不重建行，细粒度更新由 builder 内 memo 承担：
   `builder=lambda item: Text(text=create_memo(lambda: item["text"]))`。
4. **整体替换产生新代理身份**：`todos[0] = {...}` 会重建该行；字段突变保持身份。
5. **`unwrap` 不产生订阅/通知**，禁止把 `unwrap` 结果传回组件属性充当响应式数据。
6. **主线程独占**：store 读写含主线程断言；后台线程写值须经 `run_in_background` 回主线程。

### ErrorBoundary 错误边界

- 捕获子树 effect 异常（owner 链 error_handler）与 builder 构造异常；
  `reset()` 恢复；**不捕获用户事件回调异常**。

---

## 22. on 双语义

框架存在两个同名 `on`，用途完全不同（D3）：

| 名称 | 位置 | 签名 | 用途 |
|:---|:---|:---|:---|
| 模块函数 `on` | `core/reactive.py` | `on(deps, fn, *, defer=False)` | 响应式依赖包装：收窄 effect 依赖 + 新旧值回调（配合 `create_effect`/`create_memo`） |
| 组件方法 `Component.on` | `ui/core.py` | `on(event_type, callback, *, capture=False)` | DOM 事件注册（三阶段事件流，与 `addEventListener` 一致） |

规则：

1. **事件注册**优先使用构造参数（`on_click=`、`on_change=` 等）或
   `component.on(EventType.X, cb)`；捕获阶段拦截用 `capture=True`。
2. **响应式监听**使用模块函数 `on()`：
   `self.create_effect(on(count, self._on_count_changed, defer=True))`。
3. 两者互不影响，文档/注释中必须写清指代哪一个。
4. 事件回调中的异常**不**被 `ErrorBoundary` 捕获（与 Solid 一致），需业务自行处理。

---

## 23. Context 与 create_selector

### Context（`core/context.py` + `ui/control_flow/provider.py`）

```python
ThemeContext = create_context("light", name="Theme")

Provider(context=ThemeContext, value=theme_store, child=lambda: Page())  # 提供
theme = use_context(ThemeContext)                                       # 读取（setup 阶段）
```

规则：

1. **调用契约**：`use_context` 只在 setup 阶段调用——类组件 `on_mount` 内 /
   控制流 builder 内。返回值一次性捕获；render / 事件回调等作用域外调用返回
   `default`（显式契约，不做 owner 链回退猜测）。
2. **响应式 value**：`value` 传 Signal getter 会被属性绑定解析为当时纯值，
   已捕获的消费方不自动更新；需要细粒度响应时把 store 代理 / 含 getter 的容器放进值里
   （`value=store` / `value={"sig": getter}`），消费侧在 memo 中读取。
3. **作用域机制**：基于「挂载遍历 + builder 执行期的作用域链」
   （`Component._context_node` / `_run_builder` / `_mount_child`），不依赖 owner 链。
   新增控制流 / 动态挂载组件时，builder 调用与子组件挂载必须走
   `_run_builder` / `_mount_child`，保证晚到重建仍读到正确 context。
4. **嵌套**：沿链查找最近 Provider，内层覆盖外层；`Provider` 是控制流组件
   （单 child builder、布局透传）。

### create_selector（`core/selector.py`）

```python
is_selected = create_selector(selected_id, key_of=lambda item: item["id"])
Text(text=create_memo(lambda: "✓" if is_selected(item) else ""))
```

规则：

1. 列表选中态（Menu 高亮、Tabs 激活、表格行选中）优先用 `create_selector`，
   禁止把选中项做成「全表 memo / 全表重跑」。
2. `source` 直接产出 key；`key_of(item)` 是 **key 提取器**（返回可哈希 key，
   对齐 dict 语义），不是比较器。key 不可哈希抛 `TypeError`。
3. `None` = 未选中任何 key。返回的谓词在 tracking scope 内只订阅该 key 的布尔节点
   （O(1) 更新）；无 owner 场景用 `selector.dispose()` 清理。

---

## 0.13 公共 API 收口（AntD 6）

0.13 只改公共词汇与常用能力，引擎/浮层/主题模型不变。完整旧 → 新映射与搜索替换命令见
[MIGRATION_0.13.md](MIGRATION_0.13.md)。

### 结构/命名对齐

| 组件 | 0.13 公共面 |
|:---|:---|
| Dropdown | `child`（触发器）+ `menu`（列表或 `{"items": [...]}`）+ `trigger`（单值或序列） |
| Form / FormItem | `Form(form=)`；`label_width`（固定标签宽度 / `"auto"` 自动取最宽标签；None = label 在控件上方） |
| Table | `bordered=False` 默认；`row_selection`（dict / `TableRowSelection`，受控 `selected_row_keys`） |
| Tabs | `type`（line / card / editable-card）、`tab_bar_extra_content`、`TabItem.children`、`on_edit(key, action)` |
| Modal | `window.modal.confirm({...})` 配置对象 + 关键字调用；`ok_type` / `ok_button_props` / `cancel_button_props` / `confirm_loading` / `footer` |
| Select | 嵌套分组 `{"label": "组名", "options": [...]}` / `SelectOptionGroup`；`option_render` |
| Radio | `option_type`（default / button）+ `button_style`（outline / solid）；`RadioButton` |
| Card | `variant`（outlined 默认 / borderless）；`hoverable` 悬停阴影走主题 token |
| Collapse | `CollapseItem.children` / `extra` / `show_arrow` |
| Button | `ButtonType.DASHED/LINK`、`ButtonVariant.DASHED/LINK`、`danger`、`ButtonShape.CIRCLE` |

### 能力补齐

| 组件 | 0.13 新增 |
|:---|:---|
| DatePicker / TimePicker | `allow_clear=True`（有值 hover / 展开显示清空；清空写回 `""`） |
| Tooltip / Popover | `trigger` 支持单值或序列（hover / click / focus 任意组合） |
| Notification 服务 | `success` / `info` / `warning` / `error` severity 方法（与 `open` 共用策略） |
| Upload | `file_list` / `accept` / `before_upload` / `max_count` / `show_upload_list` |
| Progress | `type="dashboard"`、`format`（`fn(percent) -> str`） |
| Drawer | `size`（default / large / 数值）、`closable` / `extra` / `footer` |

### 扩展项与 AntD 6 差异

- **保留扩展**：Table `stripe`（AntD 无）、`row_selection.column_title`；Modal `panel_width`
  （AntD `width`，本框架 `width` 是布局结果）；Upload `max_size` / `on_reject`；
  Progress `indeterminate`（仅线性）。
- **替代关系**：Modal / Drawer 的 `getContainer` / `zIndex` 由 OverlayHost 命名层与条目插入序
  替代。
- **原生差异**：Carousel 时间参数用秒（AntD 毫秒）；Picker `value` 为字符串（AntD dayjs）。
- **布局词汇**：0.14 起 AntD 栅格 / 布局（`Col` / `Flex` / `Space` / `Layout` 族）已删除，
  布局统一使用 Flutter 语义（`Row` / `Column` / `Wrap` / `Stack` 等）。
- **未支持**：Drawer `resizable` 拖拽边缘未实现；Tabs / Select / Table 的其余 AntD 高级项
  （如虚拟列表外的树形行）不在 0.13 范围。

---

## Enum 全量与尺寸/语义色解析

### 统一导入路径

```python
from tiny_gui.ui.enums import ButtonType, ComponentSize, DividerOrientation
from tiny_gui.ui.enums import MainAxisAlignment, CrossAxisAlignment, ScrollDirection
from tiny_gui.ui.enums import MessageType, NotificationType, NotificationPosition, InputType

# 或者通过 tiny_gui.ui 导入（已 re-export）
from tiny_gui.ui import ButtonType, ComponentSize

# ❌ 错误路径（已移除）
# from tiny_gui.theme import ComponentType
# from tiny_gui.theme.tokens import ComponentSize
```

### 全部可用枚举（以 `src/tiny_gui/ui/enums.py` 为准）

| 类别 | 枚举 | 取值 | 适用组件 |
|:---|:---|:---|:---|
| Button 语义 / 外观 / 颜色 / 形状 | `ButtonType` / `ButtonVariant` / `ButtonColor` / `ButtonShape` | `default/primary/text`、`outlined/solid/filled/text`、`default/primary/danger`(+success/warning/info)、`default/round` | Button |
| Tag 外观 | `TagVariant` | `FILLED`, `OUTLINED`, `SOLID` | Tag |
| Text 语义 | `TextType` | `SECONDARY`, `TERTIARY`, `DISABLED`, `SUCCESS`, `WARNING`, `DANGER` | Text |
| 反馈类型 | `AlertType` / `MessageType` / `NotificationType` / `ModalType` | `success/info/warning/error`；Message 另有 `loading`；Modal 另有 `confirm` | Alert / Message / Notification / Modal |
| 组件尺寸 | `ComponentSize` | `SMALL`, `MEDIUM`, `LARGE` | Button, Input, Text 等 |
| 分割线 | `DividerOrientation` / `DividerVariant` / `DividerTitlePlacement` | `HORIZONTAL/VERTICAL`、`SOLID/DASHED/DOTTED`、`START/CENTER/END` | Divider |
| 分割面板方向 | `SplitterOrientation` | `HORIZONTAL`, `VERTICAL` | Splitter |
| 通知位置 | `NotificationPosition` | `top` / `topLeft` / `topRight` / `bottom` / `bottomLeft` / `bottomRight` | Notification |
| 消息位置 | `MessagePosition` | `TOP`, `BOTTOM` | Message |
| 输入类型 | `InputType` | `TEXT`, `PASSWORD`, `TEXTAREA` | Input |
| 主轴对齐 | `MainAxisAlignment` | `START`, `CENTER`, `END`, `SPACE_BETWEEN`, `SPACE_AROUND`, `SPACE_EVENLY` | Row, Column |
| 交叉轴对齐 | `CrossAxisAlignment` | `START`, `CENTER`, `END`, `STRETCH` | Row, Column, Wrap |
| 主轴尺寸 | `MainAxisSize` | `MIN`, `MAX` | Row, Column |
| Stack 适配 | `StackFit` | `LOOSE`, `EXPAND` | Stack |
| Stack 对齐 | `StackAlignment` | 九宫格方向 | Stack |
| Wrap 对齐 | `WrapAlignment` | `START`, `CENTER`, `END`, `SPACE_BETWEEN`, `SPACE_AROUND`, `SPACE_EVENLY` | Wrap |
| Flexible 适配 | `FlexFit` | `LOOSE`, `TIGHT` | Flexible, Expanded |
| Container 对齐 | `ContainerAlignment` | 九宫格方向 | Container |
| 滚动方向 | `ScrollDirection` | `VERTICAL`, `HORIZONTAL` | ListView, Scrollbar |
| 滚动效果 | `ScrollPhysics` | `CLAMPING` | ListView |

### 使用方式

```python
from tiny_gui.ui.enums import ButtonType, ComponentSize, DividerOrientation, InputType

# ✅ 推荐：直接传 Enum（类型安全，IDE 自动补全）
Button(text="确认", type=ButtonType.PRIMARY)
Button(text="小按钮", size=ComponentSize.SMALL)
Divider(orientation=DividerOrientation.VERTICAL)
Input(type=InputType.PASSWORD)

# ✅ 兼容：传字符串（自动转换；大小写/分隔符容错）
Button(text="确认", type="primary")
Divider(orientation="vertical")
Input(type="password")
Divider(variant="dashed")

# ❌ 避免：传拼写错误的字符串
Button(text="确认", type="primay")  # 拼写错误！
```

### 内部存储与扩展

```python
# ✅ 正确：组件内部用枚举比较
self._type = self.convert_enum(type, ButtonType)
if self._type == ButtonType.PRIMARY:
    ...

# ❌ 错误：组件内部用字符串比较
if type == 'primary':
    ...
```

**领域枚举约束（0.11）：** 组件公开参数使用各自领域枚举，不再共用 `ComponentType`；
枚举成员必须对应已实现能力（不预留占位值）。`Console` 使用 `ConsoleType`
（`default/primary/success/warning/danger/info`，`danger` 解析为主题 `error` 语义色）；
`ComponentType` 已无组件使用。旧别名 `DividerDirection` / `DialogType` / `DrawerDirection` /
`StepsDirection` 已删除。

**新增枚举的规则：**

1. **定义位置**：在 `src/tiny_gui/ui/enums.py` 中添加新的 `Enum` 类。
2. **导入方式**：组件通过 `from ..enums import 新枚举` 引用。
3. **参数签名**：类型标注为 `Union[新枚举, str]`，默认值为枚举常量。
4. **内部转换**：在构造器和 setter 中使用 `self.convert_enum()` 统一转换。
5. **导出**：在 `src/tiny_gui/ui/__init__.py` 的 imports 和 `__all__` 中添加新枚举。

### 尺寸解析（`ui/_metrics.py`）

按当前 `Theme` 实例 identity 缓存，切主题自动重建：

```python
from .._metrics import control_metrics

@property
def effective_height(self) -> int:
    if self.preferred_height is not None:
        return int(self.preferred_height)
    return control_metrics(self.size)["height"]
```

可用入口（每个返回 `Dict[str, int]`）：

| 函数 | 适用组件 | 键 |
|:---|:---|:---|
| `control_metrics` | Button / Input | `height` / `font_size` / `padding_x` / `padding_y` |
| `text_metrics` | Text | `font_size` |
| `tag_metrics` | Tag | `height` / `font_size` / `padding_x` / `padding_y` / `close_size` |
| `select_metrics` | Select | `height` / `font_size` / `padding_x` / `padding_y` / `item_height` |
| `picker_metrics` | DatePicker / TimePicker（触发器） | `height` / `font_size` / `padding_x` / `padding_y` |
| `date_panel_metrics` / `time_panel_metrics` | Calendar / TimePanel | `width` / `cell_*` / `item_height` / `column_*`（antd 固定值） |
| `checkbox_metrics` / `radio_metrics` | Checkbox / Radio（含 Group 继承） | `box_size` 或 `dot_size` + `font_size` |
| `switch_metrics` | Switch | `width` / `height` / `thumb_size` / `font_size` |
| `slider_metrics` | Slider | `thumb_size` / `track_height` |
| `rate_metrics` | Rate | `star_size` / `gap` |
| `chart_metrics` | Chart | `title_height` / `subtitle_height` / `legend_height` / `x_axis_height` / `y_label_gap` / `axis_top_margin` / `char_width` / `paint_margin` |
| `card_metrics` / `timeline_metrics` / `steps_metrics` | Card / Timeline / Steps | `padding`、`header_padding` / `dot_radius` 等 / `step_height` 等 |
| `badge_metrics` | Badge | `dot_size` |
| `progress_metrics` | Progress | `bar_height` / `circle_size` |
| `avatar_metrics` | Avatar | `size` |
| `pagination_metrics` / `tabs_metrics` | Pagination / Tabs | 按钮/字号 或 选项卡高度/字号/间距（`gap` / `card_gap` / `card_padding_x`） |

### 语义色解析（`ui/_semantic_colors.py`）

```python
from .._semantic_colors import make_variants, resolve_color

@property
def effective_color(self) -> Color:
    # 实例具体值 > type 语义色 > default_token（DEFAULT 的组件语义）
    return resolve_color(self.color, self.type, default_token="bg_container")
```

- `type_token(type, default_token=...)`：类型 → 主题 token 前缀；`DEFAULT` 的语义由
  组件声明（Button → `bg_container`、Tag → `primary`、Alert → `info`、
  Text → `text`）。
- `resolve_type_color`：类型 → 当前主题基色。
- `resolve_color`：实例 `color` 优先，其次类型语义色，最后默认 token。
- `make_variants(base, theme=...)`：按 AntD 色板派生
  `bg/bg_hover/border/border_hover/hover/active/text_hover/text/text_active`；
  自定义 `color` 也走同一算法。组件应优先使用 `_component_tokens.py` 的 resolver，
  仅在自定义色路径或组件专有语义色时直接调用。
- 组件专有语义色（Switch 的 on/off、Rate 的空星、Progress 的轨道）保留为明确的语义
  角色，但仍通过 `resolve_color` / `make_variants` 解析，不新开任意色板参数。

**控件三档映射值（height / font_size / padding_x，以 theme.py 源码为准）：**

| ComponentSize | height | font_size | padding_x |
|:---|:---|:---|:---|
| `SMALL` | 24px | 12px | 8px |
| `DEFAULT` | 32px | 14px | 12px |
| `LARGE` | 40px | 16px | 16px |

### size 三档组件 schema 默认值

Theme 只保留跨组件 Alias（`height_*` / `font_size_*` / `control_padding_*` /
`spacing_*`）；组件专属尺寸在 `ui/_metrics.py` 的 schema 中：

| 组件 | _small / DEFAULT / _large | 覆盖 key |
|:---|:---|:---|
| Tag | height 20/22/28，close_size 10 | `components={"Tag": {"height"/"close_size": ...}}` |
| Checkbox / CheckboxGroup | box_size 14/16/20 | `{"Checkbox": {"box_size": ...}}` |
| Radio（支持 Group 继承） | dot_size 14/16/20 | `{"Radio": {"dot_size": ...}}` |
| Switch | width 32/44/56，height 16/22/28，thumb 12/18/24 | `{"Switch": {"width"/"height"/"thumb_size": ...}}` |
| Avatar（`size: int` 为具体值） | 24/32/40 | `{"Avatar": {"size": ...}}` |
| Pagination | btn_size 24/32/40 | `{"Pagination": {"btn_size": ...}}` |
| Select / Picker | item_height 24/32/40（Picker 触发器无面板档位） | `{"Select"/"DatePicker": {...}}` |
| Calendar / TimePanel | 面板尺寸固定对齐 antd（276 宽 / 24×24 格子 / 56×28 时间列） | `{"Calendar"/"TimePanel": {...}}` |
| Rate | star 16/20/24，gap 4/8/12 | `{"Rate": {"star_size"/"gap": ...}}` |
| Slider | rail 3/4/6，handle 12/14/16 | `{"Slider": {"track_height"/"thumb_size": ...}}` |
| Progress | bar 6/8/12，circle 80/120/160 | `{"Progress": {"bar_height"/"circle_size": ...}}` |
| Tabs | tab_height 32/40/48，indicator 2，gap 32，card_gap 2，card_padding_x 16 | `{"Tabs": {"tab_height"/"indicator_height"/"gap"/"card_gap"/"card_padding_x": ...}}` |

**标量 schema（无 size 档位）：**

| 组件 | 默认值 | 覆盖 key |
|:---|:---|:---|
| Alert | padding_v 8 / padding_h 12 | `{"Alert": {"padding_v"/"padding_h": ...}}` |
| Menu | item_height 40（item_margin_y 4） | `{"Menu": {"item_height": ...}}` |
| Dropdown | item_height 32 / panel_pad_y 4 / item_margin_y 0（antd Dropdown 紧凑菜单） | `{"Dropdown": {"item_height"/"panel_pad_y": ...}}` |
| Tree | indent 24 | `{"Tree": {"indent": ...}}` |
| Badge | dot_size 6 | `{"Badge": {"dot_size": ...}}` |
| Transfer | header_height 36 / item_height 28 | `{"Transfer": {...}}` |
| Modal | width 520 | `{"Modal": {"width": ...}}` |
| Drawer | width 378，large_width 736 | `{"Drawer": {"width": ..., "large_width": ...}}` |
| Notification | width 384 | `{"Notification": {"width": ...}}` |
| Message | top 8 | `{"Message": {"top": ...}}` |
| Tooltip | padding_v 6 / padding_h 8 | `{"Tooltip": {...}}` |
| Popover | padding_v 12 / padding_h 16 | `{"Popover": {...}}` |

**size 生效优先级：**

```
具体值参数（默认 None，如 Button.height / Checkbox.box_size / Avatar.size=int）
        ↓ 为 None 时
组件覆盖（SeedTokens(components={"<组件>": {...}})）
        ↓ 未覆盖时
size 档位默认值（ui/_metrics.py 的 schema 常量）
        ↓ 共享档位
主题 Alias（height_* / font_size_* / control_padding_* / spacing_*）
```

- **构造器**：`self.size = self.convert_enum(size, ComponentSize)`（mypy 按属性 getter
  类型检查赋值；setter 内部同样走 `convert_enum`，运行时传字符串依然有效）。
- **setter**：变化时 `request_layout()`（首选尺寸随档位变化）；若子组件快照了字号/尺寸
  （如 Select `_rebuild_trigger`、Tabs `_rebuild_tab_titles`），setter 需重建。
- **具体值参数与基类冲突时**用 `preferred_height` 通道（如 Select 的 `height` 构造参数
  → `self.preferred_height`），**禁止**定义 `height` property。
- **Radio 继承链**：自身 size > RadioGroup 组级 size > DEFAULT 档；具体值仍优先于档位。
- **Checkbox 继承链**：自身 size > CheckboxGroup 组级 size > DEFAULT 档；具体值仍优先。
- 已接入 `size` 的组件：Button、Input、Select、Tag、Text、Checkbox/CheckboxGroup、
  Radio/RadioGroup、Switch、Slider、Rate、Progress、Avatar、Tabs、Pagination、
  DatePicker/TimePicker。

---

## 日志使用示例

### 导入路径

| 模块位置 | 导入语句 |
|:---|:---|
| `core/*.py` | `from .logger import logger` |
| `platform/*.py` | `from ..core.logger import logger` |
| `theme/*.py` | `from ..core.logger import logger` |
| `libs/*.py` | `from ..core.logger import logger` |
| `ui/*.py` | `from ..core.logger import logger` |
| `ui/display/*.py` | `from ...core.logger import logger` |
| `ui/layouts/*.py` | `from ...core.logger import logger` |
| `ui/feedback/*.py` | `from ...core.logger import logger` |
| `ui/form/*.py` | `from ...core.logger import logger` |
| `ui/control_flow/*.py` | `from ...core.logger import logger` |
| `ui/navigation/*.py` | `from ...core.logger import logger` |
| `ui/display/virtual_table/*.py` | `from ....core.logger import logger` |

### 使用示例

```python
# ✅ 正确：导入统一 logger
from ..core.logger import logger

class Button(Component):
    def on_click(self):
        logger.info("Button clicked")
        try:
            self._do_something()
        except ValueError as e:
            logger.warning("Invalid value: %s", e)
        except Exception:
            logger.exception("Unexpected error in Button")  # 自动带堆栈

# ❌ 错误：使用 print
def on_click(self):
    print("Button clicked")

# ❌ 错误：自建 logger
import logging
logger = logging.getLogger(__name__)

# ❌ 错误：使用模块级 logging 函数
import logging
logging.warning("something happened")
```

### 日志级别

| 级别 | 适用场景 |
|:---|:---|
| `logger.debug` | 详细调试信息，仅开发时关心 |
| `logger.info` | 关键流程节点，正常运行时可选关注 |
| `logger.warning` | 可恢复的异常情况、降级行为、不推荐用法 |
| `logger.error` | 影响功能的错误，但程序继续运行 |
| `logger.exception` | 捕获异常时记录（自动附带堆栈），在 `except` 块中使用 |

---

## 25. FormList 与 NamePath

- **NamePath**：`FormItem(name=("users", 0, "name"))`；`FormInstance.get_field_value / set_field_value /
  reset_fields / validate_fields` 全部接受 str 或序列路径，错误 key 统一格式化为 `users[0].name`。
- **装配**：`Form.values` 按「Form.List 占位 → 注册字段 → 未注册路径写入（`_extra_values`）」三层
  `set_in` 组装；列表占位保证空列表 / 无字段行也出现在 values 中。
- **冲突检测**：字段路径不得互为前缀；字段路径不得等于 / 吞并 Form.List 路径（列表祖先 → 行字段合法）。
- **FormList**：`builder(fields, operations)` 在 `_run_builder` 的作用域内执行（builder 内 `use_context` 可用）；
  行 key 为稳定 int，增删 / 移动后按 key 快照恢复未删除行的控件值，避免按索引错位串值。
  行字段命名为 `field.name_path + ("field",)`，挂载时注册、卸载时注销，不产生重复字段。
- **列表级规则**：`rules=[{"required": True}, {"min": 1}, {"max": 10}, validator]` 由
  `Form.validate_fields()` 汇总；空列表也参与 min/max/len 比较（独立于字段规则的空值跳过语义）。

### Form / FormItem 的 `label_width`

| 取值 | 布局 |
|:---|:---|
| `None`（默认，或主题 token `Form.label_width=0`） | label 在控件上方（`Column`），控件占满整行 |
| 非负数值（如 `96`） | label 固定宽度在左侧、右对齐；控件用 `Expanded` 占满剩余宽度 |
| `"auto"`（表单级） | 左侧标签；列宽 = 表单内所有未固定数值宽度的表单项中，最宽标签所需宽度（含可见必填星号、星号间距、冒号与 1px 取整余量），逐帧保持同宽，各控件左缘对齐 |
| `"auto"`（单项） | 在普通表单中取本项标签宽度；在 `Form(label_width="auto")` 中与该表单其它自动项共享最宽宽度 |

- `FormItem(label_width=数值)` 始终优先：固定为该数值，不参与共享列宽计算；`label_width=None` 继承表单设置。
- 标签宽度按渲染器 `measure_text` 实测（无渲染器 / headless 用确定性测量；度量失败回退 `estimate_text_width` 估算），随标签文本（含响应式绑定）、`required` / `Form.required_mark`、主题与表单默认值即时重算；增删成员后自动收缩 / 扩展。
- 无标签项不占标签列（控件仍占满整行，不对齐到有标签项的控件列）；表单级 `label_width` 可在 `"auto"` / 数值 / `None` 间运行期切换，也支持响应式绑定。
- `label_width="auto"` 的自动列宽没有内置上限：父约束过窄时由 `Row` / `Expanded` 的约束取交集裁切（必要时给内容加 `ListView` / 设置合理的 `max_width`）。
- 演示见 `examples/form/demo_form.py`（自动宽度 + 全量输入组件）。

## 26. Table 树形行模型

- 识别：任一记录在 `children_column_name`（默认 `"children"`）下存在非空 list → 树形模式；
  `row_builder` 与树形数据互斥（同时出现抛 `ValueError`）。
- 视图构建（`data/tree_mixin.py`）：逐兄弟层递归排序 / 筛选 → 深度优先展开
  （仅展开节点）得到可见扁平行；`_tree_depth` / `_tree_has_children` 供渲染缩进与箭头使用。
- 筛选：父行必须自身命中才保留子树；子行独立筛选，筛选后的空 children 视为叶子。
- 选择：默认 `check_strictly=True` 父子独立；`False` 时 conduct-check 级联 + 半选；
  表头全选作用于全部层级（含折叠子行）。
- 命名：明细行展开沿用 `expanded_row_keys` / `on_expand`；树形展开使用
  `tree_expanded_row_keys` / `on_tree_expand`，两者互不影响。

## 27. 0.15 新增组件要点

- 新组件一律通过 `ui/_component_tokens.py` / `ui/_metrics.py` 取色与尺寸，并在 `SeedTokens(components=...)`
  的 schema 中登记（未知 key 抛 `ValueError`）。
- 异步确认 / 加载（Popconfirm `on_confirm`、Cascader `load_data`）复用 `run_in_background`；
  卸载时重置 generation / 定时器，迟到的完成结果直接丢弃。
- 动画（Skeleton `active`、Segmented 滑块）用 `AnimationController` 并在动画 listener 中
  `request_repaint()`；倒计时（StatisticCountdown）走 `timer_manager`，不占用动画帧循环。

## 28. 0.16 选择器 antd 对齐要点

- **DateTimePicker 已并入 `DatePicker(show_time=True)`**：面板 = Calendar + TimePanel + Footer；
  `need_confirm` 默认跟随 `show_time`（True = 点“确定”提交），`need_confirm=False` 时点选即时提交。
- **面板视觉**：`Calendar` 276 宽（7×36 内容 + 左右 12 内边距）、24×24 / 4px 圆角格子、
  周一起始、相邻月日期可见；`TimePanel` 56×28 时间列 / 224 高（8px 滚动条、列间 1px
  分隔线、选中项顶端对齐 + 末尾补白、点选后平滑滚动到列顶、40×28 圆角高亮）；面板 8px 圆角 +
  `shadow_secondary_*` 浮层阴影；`_PickerOverlay` 用 0.2s 透明度动画淡入 / 淡出，
  淡出结束后才从宿主 release；header 年/月按钮切换 date / month / year 视图。
- **触发器**：圆角 `theme.border_radius`（6）、水平内边距 11、聚焦 2px 半透明光晕
  （`primary/error/warning.with_alpha(...)`），后缀图标 hover 变三级文字色。
- **尺寸来源**：触发器走 `picker_metrics`；面板走 `date_panel_metrics()` /
  `time_panel_metrics()`（antd 固定值，不随输入框 size 变化）。旧的
  `Picker.option_height` / `column_width` 覆盖 key 已删除，改用 `TimePanel.item_height` /
  `column_width` 等面板 schema。
- **Footer**：`PickerFooter` 统一绘制顶部 1px 分隔线 + “今天/此刻”链接 + “确定”小按钮；
  无内容时不创建（`show_today=False` 或 `show_now=False` 且无需确认时面板无 footer）。

---

## 29. 后台任务：线程与进程两套执行载体

`run_in_background` 的对外 API 只有**一个入口**，执行载体由 `executor` 选择；
句柄、状态机、回调时序、返回值语义两种载体完全一致。

```python
run_in_background(
    fn, on_complete=None, on_error=None, event_loop=None,
    priority=TaskPriority.NORMAL, pass_task=False, daemon=True,
    executor="thread",           # "thread"（默认）| "process"
    timeout=None,                # 仅 process：秒，超时强杀并走 on_error
) -> BackgroundTask
```

### 29.1 为什么需要进程载体

CPython 的 GIL 决定了**纯 Python 计算线程之间无法并行**，而且会拖慢 UI 线程。
实测（UI 线程 16.6ms 节拍 + 每个 worker 满负荷纯 Python 循环）：

| 后台纯计算 worker | 线程载体 p95 帧延迟 | 进程载体 p95 帧延迟 |
|:---|--:|--:|
| 0（基线） | 1.7ms | — |
| 2 | 45.6ms | 1.9ms |
| 4 | 84.3ms | **1.8ms** |

结论：**CPU 密集型任务一律 `executor="process"`**。线程载体只适合等待型任务。

### 29.2 选型表

| 任务特征 | 选哪种 |
|:---|:---|
| `time.sleep` / 网络 / 磁盘等 I/O 等待 | `thread` |
| 已释放 GIL 的 C 调用（numpy 大运算、压缩） | `thread` |
| 纯 Python 循环、大量对象创建、CPU 密集 | `process` |
| 单次长时间持有 GIL 的 C 调用（`re.findall` 扫数十 MB、`json.dumps` 巨型结构） | `process` |

> 最后两类是**必须**走进程的：CPython 只在字节码边界响应切换请求，一个不释放
> GIL 的 C 函数执行多久，整个解释器就冻结多久（实测 `re.findall` 扫 40MB 文本 =
> UI 硬停 514.9ms）。调 `sys.setswitchinterval` 对此无效。

### 29.3 process 载体的硬约束

Windows 的 `spawn` 语义决定，以下三条无法绕过：

1. **`fn` 必须可 pickle** —— 模块级函数、`functools.partial`、可 pickle 的实例方法。
   **lambda / 闭包 / 局部函数不可用**，提交时即抛 `TypeError`（附可操作提示）。
2. **子进程会重新导入 `__main__`** —— 会被执行的顶层代码必须放在
   `if __name__ == "__main__":` 之内，否则子进程会重复建窗口 / 起事件循环。
3. **`pass_task=True` 时 fn 收到 `ProcessTaskHandle`**，只有 `is_cancelled()`
   （父进程的 `BackgroundTask` 持有 threading 原语，无法序列化）。

```python
# ✅ 模块级函数（可 pickle）
def compute_primes(limit=500000):
    ...

# ✅ 传参用 partial
run_in_background(fn=functools.partial(compute_primes, 200000), executor="process")

# ❌ lambda / 闭包无法跨进程（提交时报 TypeError）
run_in_background(fn=lambda: compute_primes(200000), executor="process")
```

冻结应用（PyInstaller 等）需在入口调用 `multiprocessing.freeze_support()`。

### 29.4 取消、终止与超时的分工

| 手段 | thread | process | 语义 |
|:---|:---|:---|:---|
| `task.cancel()` | ✅ | ✅ | 协作式：置取消标志，fn 自查 `is_cancelled()` 退出 |
| `task.terminate()` | 退化为 `cancel()` | ✅ 真正强杀子进程 | 终止后状态 `CANCELLED`，不再触发任何回调 |
| `timeout=` | ❌ 提交时抛 `ValueError` | ✅ | 超时强杀 → `FAILED` + `on_error(TimeoutError)` |

设计原则：**线程无法被安全中断，因此不提供伪强杀**；`timeout` 与线程组合直接
报错，而不是静默忽略（否则用户会以为超时生效）。

### 29.5 状态机与回调契约（两种载体一致）

```
PENDING → RUNNING → COMPLETED
         └──→ CANCELLED
         └──→ FAILED
```

- **取消优先**：用户已 `cancel()` 时，即使结果已到达也落 `CANCELLED`，且**不**触发 `on_complete`。
- **回调在主线程**：`on_complete` / `on_error` 经 `event_loop.post_event` 投递，接收**值**。
- **无 `on_error`**：异常记日志，不崩溃、不传播到 UI 线程。

### 29.6 实现要点（维护者）

- **父进程必须关闭管道写端**：否则子进程崩溃时父进程永远等不到 EOF。
- **结果回传失败也要回传**：结果对象不可 pickle 时，子进程降级发送
  `RuntimeError("... is not picklable: ...")`，避免父进程只能看到"无结果退出"。
- **监控线程只做阻塞等待**：`conn.poll(0.02)` 不消耗 CPU（实测父进程空闲占用 0%），
  状态写入由它完成，回调投递回主线程。
- **`daemon` 同时作用于子进程与监控线程**：父进程退出时子进程随之结束。

### 29.7 线程载体：共享有界线程池

`daemon=True`（默认）的任务跑在**进程内共享线程池**上，线程数由池容量决定，
与任务数解耦：

```python
# 200 个并发任务 → 线程数 +6（池容量 min(8, max(4, cpu_count))），不是 +200
tasks = [run_in_background(fn=fetch, event_loop=loop) for _ in range(200)]
```

| 项 | 规则 |
|:---|:---|
| 容量 | `min(8, max(4, cpu_count))`；`TINY_GUI_BACKGROUND_THREADS` 环境变量覆盖 |
| 排队 | 池满时任务排队、状态保持 `PENDING`，不丢任务、不额外起线程 |
| `daemon=False` | 例外：池 worker 全是守护线程，无法满足"不阻塞退出"，改用专属线程 |
| 等待 | 用 `task.wait(timeout)`；池任务没有专属 `_thread`，不要 join 内部字段 |
| 回调时序 | 先 `post_event` 再进终态：`wait()` 返回时回调必已入队 |

> 线程池 worker 是守护线程，进程退出时**不等待**在跑的任务——需要保证完成的
> 工作应显式 `wait()` 或改用 `daemon=False`。

---

## 30. 调度公平性：三个"界面停止"类缺陷的修复

这三条都与 GIL 无关，纯调度逻辑；共同症状是"界面卡住不动"，且都能在积压
场景下退化到秒级。回归用例分别在 `tests/core/test_event_loop_fairness.py`、
`tests/core/test_background_pool.py` 与 `tests/core/test_timer_manager.py`。

### 30.1 EventLoop 排空必须有时间预算

**缺陷**：`run()` 的内层循环是 `while True: process_events(); if not queue: break`。
生产者（后台高频 `post_event`）比消费（每批 64 个）快时，内层循环永不返回
——`pump()` 再也拿不到控制权，`WM_PAINT` 不被处理、输入不再读取。

实测（持续投递，`pump` 每次 0.5ms）：

| 实现 | 3 秒内 `pump()` 次数 |
|:---|--:|
| 修复前 | **1 次**（进去就再没出来） |
| 修复后（8ms 预算） | 50 次 |

**修复**：`_drain_ui_queue()` 以 `_DRAIN_BUDGET_S = 0.008`（60Hz 半帧）+
`_MAX_DRAIN_ROUNDS = 32` 双上限排空，每轮结束都回到 `pump()`。

### 30.2 排空必须重查 `_running`

**缺陷**：内层循环不检查 `_running`。`App.quit()` 只是 `stop()` 置标志，
在积压状态下退不出去（只改标志，循环还在排 100 万条队列）。

**修复**：`_drain_ui_queue()` 每轮检查 `_running`，`stop()` 最多延迟一个预算
（实测 < 2s 退出，且是单帧级延迟）。

### 30.3 帧交付不能被普通回调挤压

**缺陷**：`Window.post_frame_callback` 用默认 `NORMAL` 优先级投递。队列里积压
成千上万条普通回调时，本帧排在它们之后——表现为"界面卡住"而非掉帧。

**修复**：改用 `TaskPriority.HIGH`（与用户输入同级）。同优先级内仍是 FIFO，
输入与帧的相对顺序不变，只是不再被普通回调压在后面。

**验收**：60Hz 帧投递 + 后台投递 5k / 50k / 200k 事件每秒，三档都是
**60/60 帧送达**，积压不再无限增长。

### 30.4 TimerManager：单调度线程 + 最小堆

**缺陷**：每个定时器一个 `threading.Timer` 线程，且 `set_interval` **每次触发都
新起一个线程**。实测 100 个 100ms 间隔定时器 → 100 个常驻线程 + **804 个新线程/秒**。

**修复**：全部定时器共用一个调度线程（`tiny-gui-timer`），按最早到期
`Condition.wait(timeout)` 阻塞；取消用惰性剔除（`kill_timer` O(1)）。

| 场景 | 修复前 | 修复后 |
|:---|--:|--:|
| 100 个 100ms 间隔定时器 | +100 线程，804 新线程/秒 | **+1 线程，0 新线程** |
| 200 个并发后台任务 | +200 线程 | **+6 线程（池容量）** |

要点：

- **空闲退出**：无定时器时调度线程自行退出，再次 `set_timer` 按需重建（零常驻）。
- **周期重排用 `now + interval`**，不是 `deadline + interval`：调度线程被长回调
  拖慢时后者会连续补发，对 UI 定时器（轮播 / 自动隐藏）是错误语义。
- **`set_interval(..., 0)` 钳制到 1ms** 并记一次告警：周期 0 会让调度线程空转占满一核。
- 未 `set_scheduler()` 时回调在调度线程直接执行；长耗时回调会推迟同线程内其他
  定时器（`Window` 默认已接 `event_loop.post_event`，只入队并立即返回）。

---

**最后校验：** 2026-12-17（Form / FormItem `label_width="auto"` 自动最宽标签；§29 后台任务线程/进程载体；§30 调度公平性）

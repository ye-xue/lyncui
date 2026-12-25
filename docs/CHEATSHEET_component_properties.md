# 组件属性速查表（reactive_attr 声明式属性）

> 配套规范：`AGENTS.md` §11「属性赋值规范」/ §12「Property 定义规范」/ §17「effective_xxx」。
> 实现源码：`src/lyncui/ui/attributes.py`。
> 组件公共参数（Form `label_width`、Table `row_selection`、Tabs `type`、Drawer `size` 等）
> 见 [MIGRATION_0.13.md](MIGRATION_0.13.md)。

---

## 🎯 两种属性形态（决策树）

```
setter 需要做什么？
├─ 只有「相等守卫 + 存储 + request_layout/request_repaint」
│    → reactive_attr（声明式，首选）
└─ 含额外逻辑（缓存清理 / 子组件重建 / 钳制 / 回调 / 计算默认值 / 代理）
     → 手写 property
```

| 形态 | 相等守卫 | 枚举转换 | 失效通知 | 响应式绑定 | 存储 |
|:---|:---|:---|:---|:---|:---|
| `reactive_attr` | descriptor 内置 | `enum=` 参数 | `invalidates=` 参数 | descriptor 内置（`bind` 管道） | `instance.__dict__`（惰性） |
| 手写 property | setter 自己写 | `convert_enum` | setter 自己调 | `_wrap_property_setter` 自动包装 | 私有字段 `self._x` |

---

## 📦 reactive_attr 速查

### 声明与赋值

```python
from ..attributes import reactive_attr

class Button(Component):
    # 布尔 / 字符串 / 数值
    text = reactive_attr(default="Button", invalidates="layout")
    only_text = reactive_attr(default=False, invalidates="repaint")

    # 枚举：enum= 参数（赋值时自动 convert_enum）
    type = reactive_attr(default=ButtonType.DEFAULT, invalidates="repaint", enum=ButtonType)
    size = reactive_attr(default=ComponentSize.MEDIUM, invalidates="layout", enum=ComponentSize)

    # Optional 具体值 / int 默认值赋 float：必须显式注解
    color: Optional[Color] = reactive_attr(default=None, invalidates="repaint")
    radius: float = reactive_attr(default=0, invalidates="repaint")

    def __init__(self, text="Button", type=ButtonType.DEFAULT, color=None, radius=0, **kwargs):
        super().__init__(**kwargs)          # 必须先 super
        self.text = text                    # 直接赋值；无需前置初始化
        self.type = self.convert_enum(type, ButtonType)  # 静态值转枚举；响应式 getter 原样透传（descriptor 绑定）
        self.color = color
        self.radius = radius
```

### 参数

| 参数 | 说明 |
|:---|:---|
| `default` | 未赋值时的默认值（惰性存储；读取未赋值属性返回它） |
| `invalidates` | `"layout"` / `"repaint"` / `None`（默认 `"repaint"`） |
| `enum` | 可选枚举类型；赋值经 `instance.convert_enum(value, enum)` |

### invalidates 判定

| 属性影响 | invalidates | 示例 |
|:---|:---|:---|
| 尺寸 / 文本 / 内边距 / 换行 / 行列数 / 对齐 / 布局参与项 | `"layout"` | `text`、`size`、`max_lines`、`padding_x` |
| 颜色 / 边框 / 透明度 / 纯视觉状态 | `"repaint"` | `color`、`border_color`、`opacity`、`show_text` |
| 与渲染无关的纯状态（行为开关） | `None` | `Collapse.accordion` |

### 响应式赋值（自动订阅）

```python
from lyncui.core import create_signal

text_sig = create_signal("Hello")
label = Text(text=text_sig)       # getter 直接赋给 descriptor → 自动订阅
label.text = "静态值"              # 运行时切回静态值 → 旧订阅自动解绑
label.text = other_sig            # 再切响应式 → 自动重建订阅
```

- 普通 `lambda` **不是**响应式值（`is_reactive` 为 False），会按静态值存储。
- 需要派生值用 `create_memo(...)` 的 getter。

### 内部行为

1. **相等守卫**：读 `instance.__dict__`，未设置时跳过（无前置初始化陷阱）
2. **enum 转换** → **响应式检测**（响应式走 `bind`，静态直存）→ **失效通知**
3. `unmount()` 清理订阅、保留 getter；重新 `mount()` 自动重建（与 property 包装 setter 同语义）

---

## ✍️ 手写 property 速查

### 保留场景

| 场景 | 示例 |
|:---|:---|
| setter 含缓存清理 | `Text.text`（清分行/测量缓存） |
| setter 含子组件重建 / 条件构造 | `Tag.closable`、`Select.value`（`_rebuild_trigger`） |
| setter 含钳制 / 校验 | `Progress.percent`（0~100 钳制） |
| setter 含回调 / 多字段联动 | `Carousel.interval`（重启定时器） |
| getter 为计算默认值（`effective_xxx` 层，见 §17） | `Button.effective_font_size`、`Divider.line_width` |
| 只读派生 / 代理属性 | `Text.is_truncated`、`Modal.visible` |

### setter 模板

```python
@text.setter
def text(self, value: str):
    if self._text == value:      # 1. 相等守卫
        return
    self._text = value           # 2. 存储
    self._measured_size = None   # 3. 缓存清理（如有）
    self.request_layout()        # 4. 失效（layout 或 repaint）
```

### 依赖字段初始化位置

```python
def __init__(self, bar="", **kwargs):
    super().__init__(**kwargs)

    # bar setter 有相等性守卫（守卫会先读字段），super 后、setter 前初始化
    self._bar = ""
    self.bar = bar
```

- **禁止 `super().__init__()` 之前初始化**（无合法理由时）。
- **唯一例外**：基类 kwargs 循环会在 `super().__init__()` 期间调用同名 property setter（如 `Window.title/width/height`、`Modal.visible`、picker 虚拟钩子），此时必须前置初始化并注释说明原因。

### 计算默认值（effective_xxx 出口）

```python
from .._metrics import control_metrics
from .._semantic_colors import resolve_color

@property
def effective_font_size(self) -> int:
    if self.font_size is not None:      # 具体值优先
        return int(self.font_size)
    return control_metrics(self.size)["font_size"]   # 共享三档映射（ui/_metrics.py）

@property
def effective_color(self) -> Color:
    return resolve_color(self.color, self.type, default_token="default_color")
```

render / layout 只读 `effective_xxx`，不直接访问私有字段或枚举映射表。尺寸映射统一走
`ui/_metrics.py`，语义色统一走 `ui/_semantic_colors.py`（组件不再维护 `_SIZE_CONFIG`）。

---

## 🧭 构造器赋值规范

1. **只传基类参数**：`super().__init__(**kwargs)`；业务参数子类自己管理。
2. **super 之后赋值**：property 参数走 setter / descriptor，非 property 内部状态直接赋 `self._x`。
3. **有依赖关系按依赖顺序赋值**：

```python
import builtins
self._max = builtins.max(1, max_count)                    # 先被依赖字段
self._value = builtins.max(0, min(value, self._max))      # 再依赖它的属性
self.size = size
```

4. **合法例外**（直接赋私有字段）：

| 例外 | 说明 |
|:---|:---|
| setter 有条件判断且 init 阶段条件不满足 | 如 `Tabs.active_key`（items 为空时拒绝） |
| 与 Python 内建同名 | `max`/`min`（用 `builtins.max`，property 名不取内建名） |
| 与基类实例属性冲突 | `width`/`height` 是布局结果；用户尺寸走 `preferred_width/height` 或 `effective_xxx` |
| 纯内部状态无 property | `_pressed` / `_hovered` / `_drag_start_pos` |

5. **控制流组件例外**：`Switch`/`Match`/`Show`/`For`/`Index`/`ErrorBoundary` 的子组件重建使用 `create_effect`，不受普通属性绑定规范约束。

---

## ⚠️ 常见陷阱

| 陷阱 | 症状 | 正确做法 |
|:---|:---|:---|
| super 前置字段初始化 | 与规范冲突，生命周期语义混乱 | 移到 super 之后、setter 之前（例外需注释） |
| 忘记失效调用 | 属性改了界面不更新 | setter 必须 `request_layout()` / `request_repaint()` |
| 直接赋私有字段绕过 descriptor | 相等守卫/订阅失效 | 迁移后的属性用 `self.xxx = ...` |
| Optional/float 未注解 | mypy 报 assignment 错误 | `color: Optional[Color] = reactive_attr(default=None, ...)`；`radius: float = reactive_attr(default=0, ...)` |
| 把普通 `lambda` 当响应式值 | 值不随信号更新（按静态值存储） | 用 `create_memo(lambda: ...)` 的 getter |
| 枚举属性手写 setter 未转换 | 内部字符串比较易错 | 用 `reactive_attr(enum=Xxx)` 或 `convert_enum` |
| `effective_xxx` 与具体值混用 | render 忽略用户覆盖值 | render/layout 只读 `effective_xxx`（§17） |

---

## 🔗 相关

- 规范：`AGENTS.md` §11 / §12 / §17
- 实现：`src/lyncui/ui/attributes.py`（`ReactiveAttr` / `reactive_attr`）
- 尺寸映射：`src/lyncui/ui/_metrics.py`（`control_metrics` / `tag_metrics` 等）
- 语义色：`src/lyncui/ui/_semantic_colors.py`（`resolve_color` / `make_variants`）
- 绑定管道：`src/lyncui/core/binding.py`、`ui/core.py` 的 `_wrap_property_setter`
- 测试：`tests/ui/test_attributes.py`（descriptor 行为基线）、`tests/ui/test_metrics.py`、`tests/ui/test_semantic_colors.py`
- 迁移参考样例：`ui/display/tag.py`、`ui/display/progress.py`、`ui/display/avatar.py`、`ui/display/divider.py`

---

## 🆕 0.15 新增组件 API 速查

> 完整规则见 `GUIDE_implementation_patterns.md §25–§27`；示例见 `examples/` 对应 `demo_*.py`。

### Skeleton（feedback/）

| 参数 | 说明 |
|:---|:---|
| `active` | 脉冲动画（透明度 1.0 ↔ 0.4，1.4s 往返） |
| `loading` / `child` | `False` 时渲染 child（无 child 不占位） |
| `avatar` / `title` / `paragraph` | bool / dict / `SkeletonAvatarConfig` / `SkeletonTitleConfig` / `SkeletonParagraphConfig` |
| `round` | 全圆角占位 |

子组件：`SkeletonButton(active, block, size, shape)` / `SkeletonAvatar(active, size, shape)` /
`SkeletonInput(active, size)` / `SkeletonImage(active)` / `SkeletonNode(child, active, width, height)`。

### Descriptions（display/）

`Descriptions(items, title, extra, bordered, column, size, layout, colon, label_style, content_style)`；
`DescriptionsItem(key, label, children, span, label_style, content_style)`；`column` 支持 dict 断点
（xs/sm/md/lg/xl）；属性名 `layout_mode`（构造参数 `layout`）。

### Statistic / StatisticCountdown（display/）

`Statistic(title, value, precision, prefix, suffix, formatter, group_separator, decimal_separator,
value_color, value_font_size, loading)`；
`StatisticCountdown(deadline, format, on_finish, title, prefix, suffix)`（deadline 为 Unix 秒或 datetime）。

### Result（feedback/）

`Result(status, title, sub_title, icon, extra, children)`；status：success / error / info / warning /
403 / 404 / 500；`extra` 支持单组件或序列；属性 `content_children`（构造参数 `children`）。

### Segmented（form/）

`Segmented(options, value, on_change, block, size, disabled)`；
`SegmentedOption(label, value, icon, disabled)`。

### Popconfirm（feedback/）

`Popconfirm(title, description, ok_text, cancel_text, ok_type, ok_button_props, cancel_button_props,
show_cancel, icon, placement, trigger, open, on_open_change, on_confirm, on_cancel, confirm_loading, child)`；
`on_confirm` 返回 awaitable 时自动 loading，成功后关闭。

### Cascader（form/）

`Cascader(options, value, on_change, change_on_select, display_render, allow_clear, show_search,
filter_option, load_data, multiple, max_tag_count, expand_trigger, separator, placement, open,
on_open_change, placeholder, size, status, field_names)`；`CascaderOption(value, label, children, disabled, is_leaf)`。

### TreeSelect（form/）

`TreeSelect(tree_data, value, on_change, multiple, checkable, default_expand_all, default_expanded_keys,
expanded_keys, on_expand, show_search, load_data, allow_clear, max_tag_count, placeholder, size, status,
disabled, open, on_open_change, placement)`。

### FormList（form/）

`FormList(name, builder, initial_value, rules, help, extra)`；`builder(fields, operations)`；
行字段 `FormItem(name=field.name_path + ("field",), ...)`；
operations：`add(initial_value, index)` / `remove(index)` / `move(from, to)` / `clear()`。

### Table 树形数据行（display/virtual_table/）

| 参数 | 说明 |
|:---|:---|
| `children_column_name` | 子节点字段（默认 `"children"`） |
| `default_expand_all_rows` / `default_expanded_row_keys` | 初始展开 |
| `tree_expanded_row_keys` | 受控展开 key（属性同名；避免与明细行 `expanded_row_keys` 冲突） |
| `on_tree_expand(keys, record, expanded)` | 树展开回调 |
| `indent_size` / `tree_expand_on_row_click` | 缩进（默认 metrics 15）/ 行点击展开 |
| `row_selection={"check_strictly": False}` | 父子级联 + 半选 |

### compact 主题

`SeedTokens(compact=True)` + `Theme.compact`；字号 10/12/14/16，三档高度 21/28/35；
`compact` 与 `is_dark` 正交；`overrides` 不允许修改 `compact`。

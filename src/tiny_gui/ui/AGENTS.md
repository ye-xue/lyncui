# 组件编写契约（src/tiny_gui/ui）

> 上级契约：[根 AGENTS.md](../../../AGENTS.md)（通用底线与路由）。本文承接**组件层**实现细则；本目录内以本文为准，与代码不一致时以代码为准并记录差异。
> 适用：`ui/` 下所有手写组件（`display` / `feedback` / `form` / `layouts` / `navigation` / `effects` / `chart` / `control_flow`）。

## 1. 布局（对应根 §5 §19）

**唯一入口**：`layout(constraints)`。约束向下、尺寸向上、父决定位置、每帧每子只算一次。

```python
def layout(self, constraints: Constraints) -> Size:
    child = self._label
    child_size = child.layout(constraints.loosen())        # 1. 约束下传
    child.set_bounds_internal(pad, pad, child_size.w, child_size.h)  # 2. 完整边界
    w, h = child_size.w + pad * 2, child_size.h + pad * 2
    return constraints.constrain(w, h)                      # 3. 约束闭合
```

- **必须** `set_bounds_internal(x, y, w, h)` 四参数齐全；只设 `offset_x/offset_y` 会让子组件按 0×0 渲染。
- **必须** 出口 `constraints.constrain(w, h)`；忽略父约束 = 布局越界。
- **尺寸先测内容**：内容驱动容器先 `get_preferred_size()` 量内容宽，**不得**用可用宽均分（两字标签会被拉到 250px）；放不下才退等分。
- **禁止**：`render()` 里算尺寸；`layout()` 里遍历父链；同一子组件每帧 `layout()` 两次；改写父已分配的尺寸。

## 2. 渲染与坐标（对应根 §18）

**布局阶段算坐标，渲染阶段只画局部 (0,0)。**

- `offset_x/offset_y` 由 `set_bounds_internal()` 在 layout 中设；`x/y` 是绝对坐标惰性缓存，仅 hit-test / 弹层定位 / 事件换算消费。
- 只覆写 `render()`，**不覆写 `paint()`**——框架的 `paint()` 负责可见性、视口剔除与 `save → translate(offset) → render → restore`。
- 容器里直接 `child.paint(context)`；**禁止** `child.render(context)`、**禁止**自己 `save/translate/restore`。
- **超出布局矩形绘制**（阴影 / 角标 / 光晕 / 值文本 / Transform）→ **必须**重写 `paint_bounds()` 返回保守边界；对子树施加绘制期变换的组件置 `_allows_subtree_culling = False`。`paint_bounds()` 只管剔除 / 脏区，不改裁剪；裁剪需显式开关（见 layouts §6.1）。
- **滚动偏移必须烤进子组件 offset**（layout 阶段），**禁止**新增绘制期平移或 `get_child_offset()`；效果组件同步覆写 `find_component_at()` 保证视觉与命中同源。
- **树外绘制对象**：绘制前调用 `update_absolute_position(force=True)`，否则滚动后会沿用旧绝对坐标被视口剔除。

## 3. 视觉矩形与命中矩形（历史事故高发区）

- 小热区（关闭图标、步进按钮、拖拽手柄）拆两个矩形：`_icon_rect()` 视觉、`_hit_rect()` 外扩命中。
- **命中矩形不得反向挤压布局**（曾经为放大热区而缩排文字，导致图标压字）。
- **命中前先做区域守卫**：先判局部坐标是否落在区域，再换算；**负坐标 / 输入区内坐标不得被 `int()` 向零取整**（会命中相邻元素）。

```python
def find_component_at(self, x: float, y: float):
    if not self._hit_rect().contains(x, y):   # 先守卫，再换算
        return None
    return super().find_component_at(x, y)
```

## 4. 参数与属性（对应根 §10 §11 §12 §17）

**三层分类**（判断标准：框架是否读取该属性）：框架读 → 基类；多组件共享 → 通用规范；只有本组件用 → 私有参数。

- **Layer 1 基类**：只放框架读取的机制属性，如 `key` / `id` / `renderer` / `offset_x, offset_y` / `x, y` / `width, height` / `visible` / `disabled` / `parent, _children` / `_position_dirty` / `on_click` 等，必须精简；`padding` / `spacing` 不属于基类。
- **Layer 2 通用**：共享样式覆盖（`type` / `size` / `color` / `font_size` / `border_radius` / `height`，默认 `None`）与行为参数（`on_change` / `on_close` / `child` / `children` / `items`，有默认值且运行期可替换 / 置 `None`）。
- **Layer 3 私有**：组件独有的布局（`padding` / `spacing` / `margin` / 对齐）、内容（`text` / `placeholder` / `checked` / `value`）、外观（`only_text` / `round` / `plain`）。
- **命名**：值绑定统一 `value`；布尔勾选 `checked`；展示文本 `text`；语义子集可自描述（`target_keys` / `percent` / `count`），不另造同义词。
- 构造器顺序固定：`基类 → 通用 → 样式覆盖 → 私有 → 行为 → 子组件`；`super().__init__(**kwargs)` **不得**传业务参数；`disabled` 用基类属性（`enabled` 只读反），不重复定义；样式 / 尺寸默认一律 `None`，经 `effective_xxx` 统一出口。
- **优先级链**：具体值 → 组件覆盖 → `type` / `size` 档位 / schema 默认 → 主题 Alias 默认；`render` / `layout` 只读 `effective_xxx`，不读 `_xxx` 或档位映射表。
- **所有 `__init__` 参数都要有 property**；机械样板用 `reactive_attr(default=..., invalidates=..., enum=...)`，它统一封装相等守卫、枚举转换、失效通知与响应式绑定，默认值惰性求值；声明式在 `super().__init__()` 后直接赋值。只有含缓存清理 / 子组件重建 / 钳制校验 / 多字段联动 / 派生默认值 / 只读派生（`effective_xxx`、`Modal.visible`）时才手写。`invalidates`：尺寸 / 文本 / 内边距 / 换行 / 行列数 / 对齐 / 布局参与项 → `"layout"`；颜色 / 边框 / 透明度等纯视觉状态 → `"repaint"`；无渲染影响 → `None`。
- **手写 property 必须**：相等守卫；`request_repaint()` / `request_layout()`；枚举走 `convert_enum`；缓存清理在 setter 内。类型注解保持 mypy 0：Optional 具体值与 int 默认值赋 float 必须显式注解；构造器保留 `convert_enum`。
- **`effective_xxx`**：构造器具体值默认 `None`，枚举值与具体值分开存；getter 返回 `Optional`，`effective_xxx` 返回确定类型。`size` 三档为 `ComponentSize.SMALL/MEDIUM/LARGE`，默认 `MEDIUM`；颜色经 `ColorLike` 归一并恒返回 `Color`（见 theme §6）。

**构造器陷阱（最常踩）**：

- setter 在相等守卫里读私有字段 → 该字段必须在**第一次 setter 调用之前**初始化，且**不得**放在 `super().__init__()` 之前（放 `super()` 之后并注释）。
- **唯一例外**：基类 kwargs 循环会在 `super()` 期间回调同名 setter（`Window.title/width/height`、`Modal.visible`、picker 虚拟钩子）→ 必须前置初始化并注释原因。
- **构造期依赖与赋值顺序**：① 按依赖顺序赋值，新增 property 前确认子组件是否在构造 / setter 中读它（如 `preferred_height` 必须先于 `options` / `value` 赋值）；② init 阶段 setter 条件不满足可直接赋私有字段；③ 内建同名参数（`max` / `min`）**不作 property 名**；④ `width` / `height` 是布局结果，用户尺寸走 `preferred_width` / `preferred_height` / `effective_xxx`，**禁止**定义与基类同名的 property；⑤ 非 property 状态直接赋私有字段；⑥ 控制流组件的 `create_effect` / `_is_reactive` 不受本规范约束。

## 5. 事件（对应根 §9.2 §22）

- 事件注册优先用构造参数（`on_click=` / `on_change=`）或 `Component.on(EventType.X, cb)`；捕获拦截才用 `capture=True`。
- 便捷回调（`on_click` / `on_change`）**统一接收原生 `Event`**；业务回调载荷是**值**。
- 回调**运行期可更新**：赋值 / 替换 / 置 `None` 都必须生效，内部读当前字段，**不得**在构造时捕获成局部变量；未识别的 `on_*` 构造参数**必须报错**，不得静默忽略。
- **容器悬停 / 移出必须 `on(..., capture=False)`**：`capture=True` 会收到子组件的 LEAVE，把"移进子组件"误判成整体移出；容器自行维护 `_hovered`。
- 拦截子组件交互用 **hit-testing**（重写 `find_component_at`），不是 `capture=True`。

## 6. 枚举与颜色（对应根 §15 §16）

- 枚举统一在 `tiny_gui.ui.enums`，经 `tiny_gui.ui` re-export；顶层 `tiny_gui.Switch` 是**表单开关**，控制流 `Switch` / `Match` 只从 `tiny_gui.ui.control_flow` 成对导入。
- 参数签名 `Union[SomeEnum, str]`，构造器 / setter 走 `self.convert_enum(...)`；匹配前统一规范化（小写、去 `_` / `-`），故 `"topRight"` / `"top_right"` / `"TOPRIGHT"` 等价，组件内不各写一套转换；枚举成员仍用 Python 大写命名，内部**只比枚举**，**不预留未实现成员**。
- 按领域拆分（`ButtonType` / `TagVariant` / `TextType` / `AlertType` 等）；`ComponentType` 已废弃。扩展流程：`ui/enums.py` 定义 → `from ..enums import` → 签名 `Union[新枚举, str]` → `convert_enum` → `ui/__init__.py` 导出。
- 颜色统一 `Color.from_hex()` / `Color.to_rgb()`；**禁止**自写 `_hex_to_rgb`；主题 token 已是 `Color`，**禁止** `from_hex → to_rgb` 往返。
- 尺寸走 `ui/_metrics.py`、颜色走 resolver；禁止 `_SIZE_CONFIG` / `_TYPE_PREFIX` 旁路映射。

## 7. 主题令牌（对应根 §6）

- 颜色走 resolver（`button_colors` / `tag_colors` / `alert_colors`），尺寸 / 间距走 `ui/_metrics.py`；**禁止**拼 Map token 名、**禁止**硬编码色值 / 字号 / 圆角 / 间距。
- **禁止在类属性、模块常量、`__init__` 默认参数里缓存主题值**——主题可运行时切换，必须 render / layout 时动态读；`effective_xxx` 默认参数一律 `Optional = None`。
- `disabled` **只禁交互，不覆盖语义色**（不得把主色灰化到不可辨）。

## 8. 动画与定时（对应根 §8）

- 逐帧连续变化 → `AnimationController` + `Tween` / `CurvedAnimation`，或包一层 `AnimatedProps`；**禁止** `time.time()` 手工插值、自建 easing。
- 定时点 → `window.timer_manager`；**禁止** `set_interval(cb, 16)` 当帧循环、**禁止** `threading.Timer` 做 UI 定时。
- **直接实现 `Animatable`** 的组件必须在 `on_animation_frame`（或 controller listener）里对本帧变化区域 `request_repaint()`，否则分层渲染下该层永不重绘；豁免与暂停白名单见 [core/AGENTS.md](../core/AGENTS.md) §4。
- **AnimatedProps**（`ui/display/animated_props.py`）是唯一属性驱动隐式动画组件：逐帧 `setattr`，子组件零感知、**失效职责在子组件**；**布局透明代理**，父约束原样下传，自身尺寸取子组件 `layout()` 返回值。目标属性必须存在且可插值，否则构造 / `update()` 抛 `ValueError`；构造 kwargs 只是默认快照，只有 `update()` 启动动画。动画目标是配置型属性（`preferred_width` / `preferred_height`），不是布局结果 `width` / `height`。
- **动效策略与令牌统一走 `ui/motion.py`**（`should_animate` / `should_animate_status` / `motion_duration` / `motion_curve` / `MotionValue`），浮层显隐用 `ui/overlay/_motion.py`；**禁止**自建动效开关或快照时长。装饰动效判 `should_animate()`（`reduced` 停），状态循环（loading / Progress / Skeleton）判 `should_animate_status()`（仅 `off` 停）；偏好须挂载前读取。`dispose()` / `revive()` 须成对。

## 9. 交付清单

- 测试放 `tests/ui/<domain>/test_<component>.py`，至少覆盖：默认值 / 枚举字符串 / 尺寸档位 / 布局约束 / 命中 / 事件 / 主题切换各 1 例。
- 演示放 `examples/<domain>/demo_<component>.py`，提供 `create_demo_window()`，并同步 `tests/example_smoke/demo_manifest.py`。
- docstring 写清参数语义、默认值与单位（时间参数用**秒**）。
- 提交前跑通根契约「三条门禁」三条命令。

> 逐项自检表见 [docs/CHECKLIST_component.md](../../../docs/CHECKLIST_component.md)。

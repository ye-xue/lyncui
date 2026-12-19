# 组件开发检查清单（AGENTS.md 配套）

> 本文件是根契约 [`AGENTS.md`](../AGENTS.md) 的配套速查：**完整 37 项检查清单 + 29 条常见陷阱 +
> 新建组件交付协议**。表中 § 是根契约的编号锚点，完整规则见编号节指向的目录契约；示例与 ✅/❌ 见
> [`GUIDE_implementation_patterns.md`](GUIDE_implementation_patterns.md)。
>
> 用法：写/改组件先过 §3 交付协议 → 提交前逐行过 §1 → 踩过的坑查 §2 / §4。

## 1. 开发规范检查清单

> 每项按根契约对应编号进入负责的目录契约；此处仅列关键词供快速核对，示例见实现模式指南。

| 类别 | 检查项 | 详见 |
|:-----|:-------|:-----|
| 平台无关性 | 无平台特定导入；通过抽象接口访问平台功能；用 `request_repaint()` | §7 |
| 职责分离 | 组件计算对齐和位置，渲染器只负责绘制 | §1 |
| 逻辑像素 | 所有坐标/尺寸使用浮点数，不在组件中做 DPI 转换 | §2 |
| 设计令牌 | 颜色/字体/间距通过 `theme_manager.current_theme` 获取，无硬编码值 | §6 |
| 组件自治 | 组件自管理定时器和事件，Window 不依赖组件具体实现 | §3 |
| 核心能力优先 | 动画用 AnimationController/AnimatedProps（连续值），定时用 timer_manager（定时点）；禁止 `time.time()` 手工插值 / 16ms interval 充当帧循环 / `threading.Timer` | §8.4 |
| 动画逐帧失效 | 直接 `Animatable` 的 `on_animation_frame`（或动画 listener）必须调用 `request_repaint()` 标脏所在视觉组 | §8.5 |
| 时间单位 | UI 公开参数用秒（无后缀、docstring 标注）；TimerManager/平台用毫秒（`_ms`）；调度边界显式 ×1000 | §8.6 |
| 浮层动画 | 显隐/堆叠让位/淡入淡出只用绘制期属性，动画帧禁 `request_layout()`；布局动画必须落在条目级布局根（ADR 0008） | §8.7 |
| 鼠标坐标 | handler 内用 `event.local_x` / `event.local_y`（框架按 `current_target` 换算）；**禁止**手写 `event.mouse.x - self.x`、**禁止**调 `get_absolute_position()` 换算；**禁止修改 `event.mouse`** | §9.3 |
| Enum 枚举 | 参数用 `Union[Enum, str]`，内部用 `convert_enum()` 转换，比较用枚举；`size` 三档为 `small`/`medium`/`large` | §15、§17 |
| 禁用状态 | 公开参数是 `disabled=False`（基类唯一状态源），`enabled` 只读取反；子类不另建禁用字段 | §10 |
| 事件回调 | 便捷事件回调统一接收原生 `Event`；业务 `on_change` 载荷是值；未识别 `on_*` 参数报错 | §22 |
| 回调可更新 | 回调可构造时为 None、运行期赋值/替换/置 None；内部读取当前值，不缓存旧函数 | §10、§22 |
| 参数三层分类 | `super().__init__(**kwargs)` 不传业务参数；`disabled` 用基类属性；样式默认 `None` | §10 |
| 表单绑定值命名 | 值绑定统一 `value`，布尔勾选态统一 `checked`，展示文本用 `text`；语义子集参数用自描述名（`target_keys`/`percent`/`count`/`data_source`） | §10 |
| 属性赋值 | 声明式属性直接赋值；手写 property 的依赖字段 super 后初始化（禁 super 前置）；有依赖/条件判断/内建同名的参数直接赋值私有字段 | §11 |
| Property 定义 | 机械样板属性用 `reactive_attr`（枚举带 `enum=`、Optional/float 显式注解）；含额外逻辑保留手写 property | §12 |
| 尺寸参数命名 | 用户可配置尺寸用 `preferred_width` / `preferred_height` 或专用名（如 `Modal(panel_width=...)`），禁止与基类 `width`/`height` 同名 | §11、§17 |
| 颜色转换 | 用 `Color.from_hex()` / `Color.to_rgb()`，禁止重复定义 `_hex_to_rgb` | §16 |
| 颜色参数 | 颜色参数经 `color_attr` / `coerce_color` 归一化为 `Color`（Color / hex / rgb / 元组）；非法值赋值即 `ValueError`；`effective_xxx` 恒返回 `Color` | §6 / GUIDE §6.8 |
| 子树主题 | `ThemeScope` 只影响子树；组件仍读 `theme_manager.current_theme`；禁止在组件内缓存 / 快照主题 | §6 / GUIDE §6.8 |
| 子组件布局 | `layout()` 中必须用 `child.set_bounds_internal(x, y, w, h)`，禁止只设 `offset_x`/`offset_y`（虚拟滚动视口外未布局条目例外，见 §19） | §19 |
| effective_xxx | 枚举+具体值双通道属性用 `effective_xxx` 统一出口；具体值优先；render/layout 只读 effective_xxx | §17 |
| 数据节点类 | `children` 默认 `None`，不是 `[]` | §14 |
| 反馈组件 visible | 重写 `visible` property 代理内部状态；`request_layout` 已有 `_is_mounted` 守卫，无需 `hasattr` 检查 | §13 |
| 窗口内容 | 基础内容走 `add_child`/`insert_child`/`replace_child`（落在 `BaseLayer`，无条目）；浮层用 `default_layer` / `layer=` / `Overlay` / `Window.show_overlay()`；z 序 = 条目插入序（后显示者在上），层只提供预设 | §13 |
| 浮层服务 | 全局反馈用 `window.message` / `notification` / `loading` / `modal` / `modal_mask` / `drawer`；页面级浮层传 `owner=page`；可复用组件内禁止取窗口级服务 | §13 |
| 多窗口归属 | 组件归属只走 mount 缓存 + 父链；禁止 active/current window 全局；跨窗口 reparent 报错 | §24 |
| 导入源 | 值类型（`Rect`/`Color`/`Font`）必须从 `core` 导入；平台接口（`IGraphicsContext`）从 `platform.rendering` 导入 | §20 |
| 视口剔除 | 布局矩形外绘制的组件（角标/阴影/光晕等）必须重写 `paint_bounds()` 声明溢出；对子树施加绘制期变换的组件置 `_allows_subtree_culling = False` | §18 |
| 裁剪 vs 剔除 | `paint_bounds()` 只影响剔除与脏区，不解除父容器裁剪；标准布局容器默认不裁剪（`clip_content=False`），需要裁剪时显式 `clip_content=True`，且只裁子组件绘制、不裁自身装饰 | §18 |
| 语义色纪律 | 语义色只表达状态与意图：主操作唯一（其余 default）、红色仅破坏性操作、同级指标统一字号颜色、禁止装饰性多色 | GUIDE_design §2.1 / AGENTS §6 禁则 |
| 排版令牌 | 字号只用 5-6 档（禁 11px 等一次性字号）；多行文本行高用 `Text(line_height=...)` / `line_height_*` 令牌；深色表面用 `bg_code`（Console 默认跟随 `bg_container`，边框取 `theme.border`） | GUIDE_design §2.2 / AGENTS §6 禁则 |
| 紧凑主题 | 尺寸/字号只走 `theme.height_*` / `font_size_*` / `_metrics.py`；`SeedTokens(compact=True)` 切换后组件自动收缩；禁硬编码尺寸 | GUIDE_design §2.7 / AGENTS §6 禁则 |
| Context 注入 | `use_context` 仅 setup 阶段调用；响应式值放 store/容器；builder 与子组件挂载走 `_run_builder`/`_mount_child` | §23 |
| 列表选中态 | 用 `create_selector`（key 提取器 + 可哈希），禁止全表 memo / 全表重跑 | §23 |
| 示例冒烟 | 新增/删除 `examples/**/demo_*.py` 必须同步 `tests/example_smoke/demo_manifest.py`；窗口型演示提供 `create_demo_window()` / `create_app()`；演示 `print` 字面量须 GBK 可编码 | [三条门禁](../AGENTS.md#三条门禁) |

## 2. 常见陷阱速查

> 详细规则见根契约对应编号指向的目录契约；✅/❌ 示例见 [GUIDE_implementation_patterns.md](GUIDE_implementation_patterns.md)。

| 陷阱 | 关键词 | 详见 |
|:-----|:-------|:-----|
| 坐标系不匹配 | `event.mouse.x/y` 是窗口客户区坐标，`event.local_x/local_y` 才是当前组件本地坐标；handler 一律用后者，禁止手写减法或 `get_absolute_position()` | §9.3 |
| 硬编码颜色 | 禁止 `Color.from_rgb(64, 158, 255)`，用 `theme_manager.current_theme` | §6、§16 |
| 平台相关代码 | 禁止 `import ctypes` 直接调用系统 API，用 `request_repaint()` | §7 |
| 手写动画/定时 | "连续值变化"用动画系统，"定时点"用 timer_manager；禁止 `time.time()` 手工插值、16ms interval 当帧循环、`threading.Timer` | §8.4 |
| 动画帧不标脏 | 直接 `Animatable` 只改内部状态不调 `request_repaint()`：分层渲染下所在层永远干净 → 视觉冻结 | §8.5 |
| 浮层动画整窗重排 | 显隐/让位/淡入淡出动画帧调用 `request_layout()`：整窗布局 + 全层重绘；应改用绘制期属性，布局动画落在条目级布局根 | §8.7 |
| 对无 property/descriptor 属性赋值 | 直接赋值创建实例属性而非触发 setter → 后续 property 访问失败 | §11 |
| 内建同名参数赋值 | `max`/`min`/`type` 覆盖 Python 内建函数 → `NameError` | §11 |
| super 前置字段初始化 | 手写 property 的依赖字段应在 super 后、setter 前初始化；唯一例外是基类 kwargs 循环触发 setter（必须注释说明） | §11 |
| 初始化阶段 request_repaint | `_root_window` 未初始化时调用 → `AttributeError` | §13 |
| 重复定义 _hex_to_rgb | 使用 `Color.from_hex()` / `Color.to_rgb()` | §16 |
| render 中直接访问枚举映射 | 应使用 `effective_xxx` 统一出口，具体值优先 | §17 |
| 具体值 property 与基类冲突 | `height`/`width` 与基类 `Component` 属性冲突，应使用 `effective_height`/`effective_width` | §17 |
| render 中用 self.offset_x/offset_y 累加定位子组件 | render 不计算坐标或平移，统一用局部坐标 (0,0)，定位由 `paint()` 完成，容器直接调 `child.paint()` | §18 |
| 值类型从 platform.rendering 导入 | `Rect`/`Color`/`Font` 必须从 `core` 导入；`platform.rendering` 运行时 `ImportError` | §20 |
| 手工浮层入栈 | 禁止 `content_stack.push/pop`、`_overlay_layer_name`、`overlay_manager`；用 `layer=` / `adopt/release/dispose` / `show_overlay` | §13 |
| 依赖层名推导 z 序 | 层序不参与 z；z 序 = 条目插入序，调整顺序用 `to_front` / `to_back` | §13 |
| 服务当全局单例 | `window.message` 等是 per-window；可复用组件内禁止取 `window.<service>` | §13 |
| 组件归属读全局窗口 | `get_current_window` 已删除；组件必须走 `get_root_window()` 树解析 | §24 |
| 内容截断后仍绘制 | 可用宽度放不下可见文本的元素不绘制，剩余计入溢出提示（如 `+N`），禁止画空白块 | §19 |
| 命中坐标未守卫 | 局部坐标可能为负或落在输入区，`int()` 向零取整会把负值截成 0；分区域组件先判区域再换算 | §18 |
| 视觉/命中矩形混用 | 图标视觉 12×12、命中 16×16：视觉与命中分开成两个矩形函数，命中区外扩不得反向挤压布局 | §18 |
| 树外绘制对象坐标过期 | 不在组件树中的字形/图标绘制前 `update_absolute_position(force=True)`，否则滚动后沿用旧绝对坐标被视口剔除 | §18 |
| 构造期子组件已读属性 | 子组件在 setter/构造里读 `effective_*` 时，被依赖属性必须先赋值（如 `preferred_height` 先于 options/value） | §12 |
| 容器悬停用捕获阶段 | `capture=True` 会收到子组件 LEAVE；容器 hover 用目标阶段，并自行维护 `_hovered` | §9.2 |
| 面板事件沿 logical_parent 冒泡 | 父面板会把子面板的 MOUSE_MOVE 当自身移动；处理前判 `event.target is not self` | §9.4 |
| 用可用宽度等分代替内容测量 | 先 `get_preferred_size()` 测内容宽度，放不下再等分兜底；等分会把两字标签拉到 250px | §5 |
| 演示里手写 layout/render | 演示辅助组件用 `Container`/`Row` 等组合，只重写 `render` 的自定义组件会 0×0；仅绘图演示例外 | [三条门禁](../AGENTS.md#三条门禁) |
| 容器把整页当一行染色 | 行/项 hover 只属于「行视觉」：ListView 只在行模式（显式 `size` / `row_height`）或显式 `hoverable=True` 时绘制 `fill_secondary`；自由布局把单个 `child` 当一行，默认高亮会让当页面滚动容器用的 ListView 整页变浅灰 | GUIDE_design §4.9 |

## 3. 新建组件交付协议

新增一个组件时按顺序完成，缺一项视为未交付：

1. **归属**：确认组件放 `ui/<domain>/` 下、在 `ui/<domain>/__init__.py` 与 `ui/__init__.py` 导出。
2. **枚举**：需要新枚举时加到 `ui/enums.py`，参数用 `Union[Enum, str]`，构造器 `convert_enum`；不预留未实现成员。
3. **参数分层**：按 AGENTS §10 分三层；样式/尺寸默认 `None`，用户尺寸走 `preferred_width/height`；所有参数都有 property（§11/§12）。
4. **令牌与尺寸**：颜色走 `ui/_component_tokens.py` resolver，尺寸/间距走 `ui/_metrics.py` schema；**不得**硬编码。
5. **布局**：`layout(constraints)` 单次约束驱动，出口 `constrain`；子组件 `set_bounds_internal`（§5/§19）。
6. **渲染与命中**：局部坐标 render；超出布局矩形的绘制重写 `paint_bounds()`；视觉/命中矩形分离（§18）。
7. **事件与状态**：便捷回调接收 `Event`；容器 hover 用目标阶段；面板事件判 `event.target`（§9/§22）。
8. **动画**：用核心动画设施；直接 `Animatable` 逐帧 `request_repaint()`（§8）。
9. **测试**：新增 `tests/ui/<domain>/test_<component>.py`，覆盖默认值/枚举字符串/尺寸档位/布局约束/命中/事件/主题切换至少各 1 例；回归 bug 必须带用例。
10. **示例**：新增 `examples/<domain>/demo_<component>.py`，提供 `create_demo_window()`（或 `create_app()`），同步 `tests/example_smoke/demo_manifest.py`。
11. **文档**：组件 docstring 写清参数语义与默认值；涉及新 token 时同步 `GUIDE_implementation_patterns.md` 令牌表与 `tests/theme/test_component_token_parity.py` 基线。**所有组件**的视觉设计按[设计规范](GUIDE_design.md)评审：antd 对应组件的组件级细节查 antd 官方，自研组件另过 §5 清单。
12. **门禁**：`uv run ruff check src tests examples`、`uv run mypy src`、`uv run pytest` 全绿。

## 4. 历史事故回归清单

近 60 个提交中反复出现的组件缺陷类型（新增组件时逐条自检）：

| 事故类型 | 规则落点 | 证据 |
|---|---|---|
| 绘制超出布局矩形未声明 `paint_bounds` | §18 | 062d24a Slider 值文本 |
| 容器 `MOUSE_LEAVE` 用捕获阶段误判移出 | §9.2 | 175d596 InputNumber |
| 面板事件沿 `logical_parent` 冒泡被父面板误处理 | §9.4 | 8b95213 ContextMenu / a469468 RangePicker |
| 视觉矩形与命中矩形不一致 / 热区挤压布局 | §18 | 3af97bf Tabs / 82c0e69 Select |
| 包装组件未透明代理布局导致子组件无余量 | §8.3 | 3d9f362 AnimatedProps |
| disabled 覆盖语义色导致状态不可辨 | §6 | 0d96d06 Rate |
| 用可用宽度均分代替内容测量 | §5 | 3af97bf Tabs |
| 构造器赋值顺序错误（子组件已读旧属性） | §12 | 4c5f152 Select |
| 局部负坐标被 `int()` 截断成 0 | §18 | 1e4858b Tree |
| 树外绘制对象沿用旧绝对坐标 | §18 | f5e37f2 Transfer |
| 窄宽下仍绘制空白标签 | §19 | 82c0e69 Select |
| 便捷事件回调签名缺少 `event` | §22 | e51acae TimePicker 等 5 次 |
| 演示直接把信号 getter 构造快照 | §4 | 3ca89b3 / e4d60f8 / f11f961 |
| 演示手写 layout/render 导致 0×0 | [三条门禁](../AGENTS.md#三条门禁) | 16e33fa |
| 自由布局 ListView 整页行 hover 染色（demo 全站浅灰） | GUIDE_design §4.9 | 本次修复 |

## 5. 示例冒烟与演示交付

- `tests/example_smoke/` 覆盖 `examples/**/demo_*.py`：新增 / 删除演示必须同步
  `tests/example_smoke/demo_manifest.py`（`test_manifest_covers_every_demo_file` 校验清单与磁盘一致）。
- 窗口型演示提供 `create_demo_window()`（或 `create_app()`）返回 `Window`，不得只在
  `main()` 中内联构造（headless 冒烟依赖该入口）。
- 会打开真实系统对话框的演示（如 `demo_shortcuts`）不参与点击 smoke，需登记到
  `CLICK_EXCLUDED_DEMOS`。
- 点击 smoke 较慢，可用 `-m "not demo_click_smoke"` 跳过。
- 演示 `print` 字面量必须 GBK 可编码；演示辅助组件用 `Container` 等组合，避免手写
  `layout` / `render` 导致 0×0。

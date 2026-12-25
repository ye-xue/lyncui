# Changelog

## 0.26.0 - 2026-12-25

> 本项目更名为 **LyncUI**。**0.25.0 → 0.26.0 为破坏性改名版本**：包名与环境变量前缀变更，不提供旧包名兼容层，升级方式见[迁移说明](docs/MIGRATION_lyncui.md)。

### 破坏性变更：项目更名为 LyncUI

- 发行名与导入包名由 `tiny_gui` 改为 `lyncui`（目录 `src/tiny_gui` → `src/lyncui`），公开 API 符号保持不变；旧 `import tiny_gui` 需改为 `import lyncui`。
- 环境变量前缀由 `TINY_GUI_*` 改为 `LYNCUI_*`（`LYNCUI_BACKEND` / `LYNCUI_RENDERER` / `LYNCUI_FRAME_CLOCK` / `LYNCUI_BITMAP_CACHE` / `LYNCUI_MOTION` / `LYNCUI_BACKGROUND_THREADS` / `LYNCUI_REAL_WINDOW_TESTS`），旧变量不再读取。
- 默认窗口标题与托盘默认 tooltip 改为 `LyncUI`；`lyncui.core.logger` 的 logger 名称改为 `lyncui`；Windows 内部窗口类名、后台线程名与帧时钟名同步更名。
- 项目地址与发布产物改为 `ye-xue/LyncUI` 与 `lyncui-<version>`；`docs/MIGRATION_*.md`、`docs/AUDIT_*` 及更早的 CHANGELOG 条目作为历史记录保留旧名。

## 0.25.0 - 2026-12-25

> 本版新增窗口内非模态 `FloatingWindow`（支持移动、缩放、最大化与还原），补齐 antd 6.6.8 组件令牌并加强覆盖行为回归；综合演示改用 `FloatingWindow` 承载日志浮层。
> **0.24.0 → 0.25.0 无移除的公开 API，但有默认外观、主题覆盖行为与内置图标工厂默认值变化**；仅按旧固定尺寸调用图标工厂或依赖旧默认样式的代码需调整，见[迁移说明](docs/MIGRATION_component_tokens.md)。

### 新增：非模态 `FloatingWindow`

- 新增并从 `tiny_gui.ui` / `tiny_gui.ui.feedback` 导出 `FloatingWindow`，可在宿主窗口内承载任意内容，支持声明式 `open`、命令式 `show_overlay`、`title` / `extra` / `footer` 和 `bounds`；仅使用 `popover` 层，不创建原生窗口、不遮罩、不阻断下层、不安装焦点陷阱。
- 支持拖动标题栏移动、四边 / 四角缩放、可选的关闭件及窗内 ESC；手势经 `FocusManager` 捕获，隐藏、禁用、卸载或释放捕获会中止手势并恢复光标。`on_close` 接收原生事件，可阻止自动隐藏；`on_geometry_change` 报告用户手势或最大化 / 还原后的几何。
- `hide()` / 关闭保留实例、内容状态与用户几何；浮层 `close()` 出层仍保留实例，`dispose()` 为终态。`geometry` 表示当前可见矩形，`bounds` 保留用户几何意图；宿主缩小后收敛，恢复后按意图重新适配。最小 / 最大尺寸、边距、内容内边距、标题栏高度与圆角参数均可在运行期调整并按主题令牌派生默认值。

### 新增：最大化 / 还原

- `FloatingWindow` 新增 `maximize()` / `restore()` / `toggle_maximize()` 与只读 `maximized`；标题栏关闭件左侧提供可键盘操作的最大化 / 还原按钮，双击空白标题栏也可切换。最大化只占满宿主 `popover` 层的可用区域（保留 `margin`），不改原生窗口状态或浮层层序；期间禁用移动与边缘缩放。
- 新构造属性 `maximizable: bool = True`（`False` 隐藏按钮并关闭功能，若已最大化先还原）与 `double_click_maximize: bool = True`（是否允许标题栏双击，可独立关闭而保留按钮 / 程序入口），均可运行期修改。新增 `control` / `control_hover` / `control_bg` / `control_bg_active` 组件颜色 token。
- 保留最大化前的用户 `bounds`，还原后按当前宿主约束收敛并在宿主恢复后重新适配；最大化 / 还原触发 `on_geometry_change`，隐藏 / 显示保留状态，显式设置 `bounds` 退出最大化。[演示](examples/feedback/demo_floating_window.py)与[浮层指南](docs/GUIDE_overlay.md)已同步。

### 变更：Dropdown 独立几何

- `Dropdown` 改用独立 `dropdown` schema 与 `dropdown_metrics()`，对齐 antd 的 32px 行高、4px 面板上下留白、0 行间距、12px 行内留白与 4px 条目圆角，不再继承 `Menu` 的 40px 行高、4px 行间距等几何；未显式覆盖的颜色仍沿用 `Menu`，`components["Dropdown"]` 仍可单独覆盖。依赖旧几何或 `menu_*` 令牌自定义 `Dropdown` 的项目需按新 schema 调整。

### 新增 / 对齐：antd 6.6.8 组件令牌与主题覆盖

- 补齐组件颜色、尺寸、间距与状态令牌映射并增加覆盖行为回归；`Input.active_bg` 独立参与 normal < hover < focus 的背景优先级，`Input` 颜色覆盖支持 `None` 重置。`InputNumber` / `DatePicker` 新增独立宿主 `hover_bg` / `active_bg`，默认同 Input 且互不污染内部 Input 覆盖，四项 parity 升级为 covered；`Button.link_hover_bg` 显式全透明时抑制链接悬停背景。
- **Button solid 文字按角色独立**：新增 `Button.success_solid_text_color`、`warning_solid_text_color`、`info_solid_text_color`，与 `solid_text_color`、`primary_solid_text_color`、`danger_solid_text_color` 各自独立，默认取 `Theme.text_light_solid`；显式 `None` 恢复派生默认。默认 neutral solid 采用实底 neutral 状态矩阵，disabled 文本使用 `text_disabled`。`Tag.solid_text_color` 同样独立于 `theme.white`，默认取 `Theme.text_light_solid`。
- **Button 图标尺寸**：无文字且存在图标／loading 的 icon-only 按钮应用 `only_icon_size`；`0` 恢复 Icon 自身默认（默认主题 16、compact 14），不再解释为继承按钮字号。loading-only 的默认 Spin 槽也应用该 token；带文字按钮的 loading 槽仍读 `loading_icon_size`。显式 `Icon.size`（含 0）优先；非 `Icon` 自定义组件只读取其 `size`，不套用 `onlyIconSize`。
- **内置图标工厂省略尺寸时随主题派生**：[icons.py](src/tiny_gui/ui/display/icons.py) 所有工厂默认 `size=None`，默认主题仍为 16、compact 为 14；旧版本省略即固定为 16，依赖旧行为的调用应显式传 `size=16`，需要跟随主题的保持省略。详见[迁移说明](docs/MIGRATION_component_tokens.md)。
- Image 预览计数和关闭 / 操作件统一读取 `PreviewGroup.preview_operation_color`，兼容字段 `preview_text` 仍保留；悬停按操作颜色 token 切换。其他样式默认外观及组件覆盖的变化见[迁移说明](docs/MIGRATION_component_tokens.md)。

### 修复 / 对齐：主题覆盖、几何与兼容基线

- Button 的图标尺寸解析在测量、布局与绘制间统一，按显式 `Icon.size` > 按钮 token > Icon 默认值生效；Rate 悬停缩放由绘制与 `paint_bounds()` 共用有效倍率，过界提示区保持完整。Descriptions 随主题刷新内置文字颜色，保留显式颜色和用户提供的组件；Badge 状态点的首选尺寸、布局、绘制与 `paint_bounds()` 使用同一几何，约束场景下处理状态环溢出。
- Timeline 首选尺寸、布局与绘制统一使用 `_get_item_metrics()` 的行位置 / 高度 / 步进，修复覆盖 `item_padding_bottom` 时末尾间距、相邻条目位置与首选高度漂移；内描边仍夹到节点半径。
- antd 6.6.8 活跃基线只包含未标 `@deprecated` 的字段：69 个入口 / 585 个字段（全声明 626，其中 41 个官方标记废弃）。`--from-es --check` 仅核对声明集合，不验证 npm 来源；写产物须使用 `--tgz`。
- 基于来源路径审计，Downward 降级过宽的 parity 状态：如 DatePicker/InputNumber 共享几何、Input 单行纵向 padding、Table expanded/sort/border 子项、Tabs cardHeight/padding、Timeline dotBg、Tree/TreeSelect switcherSize。代表样本 506 项中 covered 209 / renamed 64 / derived 17 / partial 111 / missing 42 / n/a 63；可覆盖映射 401/506，**不代表全量对齐或每项已有独立行为回归**。InputNumber/DatePicker 的独立状态底色已通过行为回归；Image 预览操作颜色经 PreviewGroup 操作件 / 计数路径和回归覆盖，其他继承的边框、字号、padding 等仍按实际状态列为 partial / missing。

### 变更：演示与主题文档

- [综合演示](examples/demo_complete.py)的自绘标题栏日志层改用 `FloatingWindow` 并移除旧的自管日志浮层；新增独立浮窗演示，配套测试清单与文档同步。

## 0.24.0 - 2026-12-22

> 本版聚焦虚拟表格：`TableColumn.cell_style` 扩展为完整单元格样式入口（语义色背景 / 边框 /
> 圆角 / 字形 / 对齐），并针对大数据量消除渲染与编辑期的全表扫描、全表行高重算；同时修复
> 菜单滚动条悬停误收起级联子菜单，`Table.data_source` 读取改为直接返回底层列表。
> **0.23.2 → 0.24.0 无破坏性 API 变化**。

### 新增：`TableColumn.cell_style` 扩展样式键

- `TableColumn.cell_style` 回调返回值在既有 `color` 之外新增：`bg_color` / `border_color`
  （接受 `Color`、颜色字面量或主题语义色名，绘制期解析并随主题切换）、`font_size` /
  `font_weight`（正数，取整）、`italic` / `underline` / `strikeout`（`bool`）、`align`
  （`TableColumnAlign` 或等价字符串）、`border_width` / `border_radius`（非负逻辑像素）。
  `render` 返回样式字典时同样支持这些键，且优先于 `cell_style`（此时不调用 `cell_style`）。
- 盒样式（`bg_color` / `border_*`）对所有数据单元格生效：背景在条件格式与内容之前绘制、
  边框在条件格式之后绘制，避免被条件格式底色覆盖；只给 `border_color` 时宽度默认主题
  `line_width`，只给 `border_width` 时颜色沿用表格边框 token，`border_width=0` 不绘制；
  `border_radius` 同时作用于背景填充与边框。树形展开列的盒样式覆盖整格（含缩进区域）。
- 文字样式（`color` / 字形键 / `align`）作用于文本单元格，空值占位 `-` 与 `link` 单元格
  同样生效（`link` 未指定颜色时仍用主题主色）；单元格字号覆盖同时用于省略号截断测量与
  单元格内自动换行行距。`progress` / `checkbox` / `radio` / `image` 等非文本单元格只应用
  盒样式。
- 未知键忽略；非法值（未知 token、非正数、非 bool、未知对齐、非字典返回）记 warning 并
  忽略该键，不中断整帧绘制；`cell_style` 回调抛异常时保持默认样式。
- `docs/GUIDE_implementation_patterns.md` §6.4.3 与 `README` 同步口径，
  `examples/display/demo_virtual_table.py` 新增「16. cell_style 扩展样式」演示；
  `tests/ui/display/test_table_cell_style.py` 覆盖全部新键、优先级、容错、树形列与主题切换。

### 性能：虚拟表格大数据量全表扫描与行高重算

- 行选择：表头选择框状态（`none` / `partial` / `all`）与可选行 key 列表按数据、选择配置
  签名缓存，重绘不再逐帧扫描全表；`select_row` / `deselect_row` 与表头全选只在提供
  `on_change` 时按数据顺序排序一次（无回调直接落集合）；`get_selected_rows` 对平铺未排序
  数据走索引快路径。排序、树形、`row_builder` 或自定义 `get_check_box_props` 仍走完整路径。
- checkbox 列计数：`_get_checkbox_col_state` 缓存签名改为数据结构（数据对象、行数、排序 /
  构建器 / 列定义），单元格写入、编辑器提交、撤销 / 重做、radio 互斥清除、表头全选 /
  全不选、剪贴板粘贴均增量维护计数，不再因内容版本变化重扫全表。radio 点击与表头全选
  改为直接写底层数据并统一失效一次缓存（仍记录为单个批量编辑动作，可一次撤销）。
- 行高：自动换行按换行列的 `(data_index, 内容宽)` 签名惰性比对，仅列宽 / 主题 / 字体变化
  时整表重建；单元格编辑、撤销 / 重做与粘贴只把受影响行标脏，下帧仅重算脏行并重建偏移
  前缀和，`row_height_func` 动态行高同样只重算被编辑行。`get_preferred_size()` 与
  `layout()` 直接读取偏移缓存末项（O(1)）获取内容总高，不再每次布局全表求和；`layout()`
  先落入约束宽度，避免自动换行首次以旧宽度 / 0 回退值构建后再重建。
- 排序：编辑提交、撤销 / 重做与粘贴后，仅当被改列或字段命中当前排序键（或该列使用自定义
  callable `sorter`）才重新排序，编辑非排序列不再重建排序映射。
- 其他：`auto_sum` 汇总按内容版本缓存求和结果并在编辑后失效；树形模式检测 `_tree_mode()`
  按数据签名缓存；挂载与主题 / 字体变化会失效行高缓存，避免沿用卸载或切换前的旧行高。

### 变更：`Table.data_source` 读取不再复制列表

- `Table.data_source` getter 改为返回底层列表本身（不再每次 `list(...)` 拷贝），与可变
  `List[Dict]` 协议及 `Transfer.data_source` / `Menu.data` 一致；整体替换仍走 setter。
  需要独立副本时请显式 `list(table.data_source)`。

### 修复：菜单滚动条悬停不再收起级联子菜单

- 修复 `MenuPanel` 长列表溢出滚动条悬浮在行右侧时，指针从已展开子菜单的父项移向子面板、
  经过滚动条热区会立即关闭子菜单的问题。现在指针位于面板自带滚动条上视为悬停在菜单装饰
  区域：保留本面板已展开的子级联并取消延迟关闭，同时清除旧行高亮、光标切换为箭头；真正
  发生滚动时仍截断与已滚走行脱位的更深级联。
- 覆盖 `Dropdown`（点击 / 悬停展开）、`Menu` 弹层、`ContextMenu`、多层嵌套滚动面板与
  滚动条拖动路径，新增 `tests/ui/navigation/test_menu_panel_scrollbar_cascade.py` 回归。

## 0.23.2 - 2026-12-22

> 本版聚焦菜单体验：`Dropdown` 与 `ContextMenu` 新增子菜单标题回调，`Dropdown` 根面板与
> 级联面板改用共享 `MenuPanel`，长列表溢出滚动条接入真实 `Scrollbar` 并支持拖动 / 点击轨道；
> 同时把全仓 pytest 的完整权限要求前移到测试入口。**0.23.1 → 0.23.2 有破坏性 API / 行为变化**：
> `Dropdown` 新参数改变了已有位置参数的绑定，主题覆盖 `Dropdown.padding` 不再接受，根面板与
> 级联面板默认行间距、主题 token 和几何指标改为 `Menu` 同源。迁移见
> [docs/MIGRATION_0.23.2.md](docs/MIGRATION_0.23.2.md)。

### 新增：`Dropdown` / `ContextMenu` 子菜单标题回调 `on_title_click`

- `Dropdown(..., on_title_click=fn)`、`ContextMenu(..., on_title_click=fn)` 与
  `window.context_menu.show(..., on_title_click=fn)` 统一支持子菜单标题回调；组件上的
  `on_title_click` property 可在运行期替换或清空。触发来源为鼠标点击父项标题或用键盘展开
  子菜单（含更深层级的级联），回调接收与 `Menu` 相同的 `info` 字典：`key`、`item`、
  `key_path`（从根到该父项的完整 key 路径）、`event`、`domEvent`。键盘展开时后两者为 `None`。
- 点击标题只展开 / 保持子菜单，不关闭菜单，也不触发 `on_select`；叶子项仍只走 `on_select`，
  禁用父项、悬停展开和被跳过的分割线不会触发回调。`examples/navigation/demo_dropdown.py`
  与 `demo_context_menu.py` 增加回调演示，`GUIDE_event.md` 补齐两种组件的载荷约定。

### 变更：菜单溢出滚动条统一为真实 `Scrollbar`

- 共享 `MenuPanel` 的溢出滚动由自绘 3px 指示条改为真实 `Scrollbar` 子组件，`Menu` 弹层、
  `ContextMenu` 与 `Dropdown` 根 / 级联面板统一受益。静止只显示滑块、不画轨道；宽度、最小
  滑块高度、圆角、常态 / 悬停颜色、轨道和紧凑度读取 `Scrollbar` 的 token 与 metrics
  （默认宽 8px、最小滑块 20px），随主题切换实时更新，可用 `components["Scrollbar"]` 调整。
  滚动条贴面板右缘悬浮并避让面板圆角，不挤压行内容；不污染 `logical_children`。
- 除滚轮和键盘导航外，现在可拖动滑块、点击轨道跳转，菜单保持打开，行命中随偏移同步。
  鼠标停在滚动条上时清除旧行高亮，回到行上恢复；未溢出时不绘制、不占命中区，不产生右缘死区。
  面板隐藏、卸载或开始退场时中止拖动并释放鼠标捕获；重新打开复用面板 / 滚动条并回到顶部。
  新增密集的拖动、轨道点击、短轨道、主题 / 覆盖和清理回归，旧 3px 几何断言同步改写。

### 破坏性：`Dropdown` 参数顺序、主题覆盖与默认布局

- **位置参数重绑定**：`Dropdown` 在 `on_select` 与 `menu_width` 之间新增 `on_title_click`。
  前七个原有可选参数与 `disabled` 的名称 / 关键字用法不变，但原先按位置传入
  `menu_width` 或 `disabled` 的调用会分别绑定到新回调 / `menu_width`。请将这些实参改为
  关键字；`ContextMenu` 把新参数追加在原参数末尾，旧位置调用不受影响，详见迁移指南 §1。
- **主题覆盖**：`Dropdown` 复用 `menu` schema 与 `Menu` 同名色板，未覆盖时默认值与 `Menu`
  一致；`components["Dropdown"]` 仍提供独立覆盖入口。旧 `panel_bg` 与 `border_radius`
  仍接受，后者映射到规范键 `panel_border_radius`；旧 `padding` 不再受支持，注册 / 解析
  主题时抛 `ValueError: Unknown token 'Dropdown.padding' ...`，需改用 `item_pad_x` /
  `item_margin_y` / `item_height` 等间距令牌。`resolve_component_tokens("Dropdown")` /
  `dropdown_metrics()` 的结果改为菜单色板与几何键，不再返回旧的 `padding` /
  `border_radius` 键；渲染面板继承 `Menu` 覆盖与独立查询 token 的读取差异见迁移指南 §2。
- **默认外观**：`Dropdown` 根面板与级联子面板不再经内嵌 `Menu` 的独立容器绘制，而是与
  `Menu` / `ContextMenu` 共用 `MenuPanel` 及其控制器。默认行高仍为 40px、面板圆角仍为
  8px、宽度仍遵循 `menu_width`，但相邻行之间增加 4px 间距，行内左右留白采用 `menu` 几何；
  默认 4 项面板高度从 168px 变为 180px，紧凑主题也改用 `menu` 的行高 / 字号而非旧的
  2px 容器内边距。行悬停、选中、危险 / 禁用配色、快捷键、分割线与键盘焦点环统一复用菜单
  实现；关闭重开后根面板复用、受控 `open`、悬停延迟关闭及焦点归还语义保留。依赖精确高度 /
  token 键名或旧私有 `_panel` 结构的代码 / 测试需调整，详见迁移指南 §2–§3。

### 变更：pytest 全仓基线在入口强制完整权限

- Windows 上 `pytest_configure` 在收集、创建缓存或临时目录前检查进程令牌：受限令牌或无法
  确认权限时以可操作的中文环境错误退出，不产生测试基线、不提供跳过 / deselect 绕过；非
  Windows 平台不查询 Windows 令牌。普通本机终端与 CI runner 的非受限令牌可直接运行，不要求
  管理员提权。根契约、[发布手册](docs/RELEASE.md) 与 Windows 手动验证说明同步明确切换
  「完全权限」后重跑原命令；新增权限门禁回归覆盖拒绝、放行、探测失败和钩子接线。

## 0.23.1 - 2026-12-21

> 本版聚焦 `Dropdown` 的菜单交互：`MenuItem.children` 级联子菜单、长列表面板内滚动与
> 打开后的键盘焦点导航，同时修复 `Color.lerp` 在单侧透明端点处的插值除零。
> **0.23.0 → 0.23.1 无破坏性 API 变化**。

### 新增：`Dropdown` 级联子菜单、面板内滚动与键盘焦点

- `Dropdown` 内嵌菜单改为 `Menu` 的 `vertical` 模式，`MenuItem.children` 直接形成级联
  子菜单：悬停父项向右弹出子面板，支持多级嵌套；级联展开、延迟关闭与面板内滚动复用
  既有 `MenuPanelController`。`on_select` 覆盖级联子项（按键递归查找），运行期替换
  `menu` 会先收起已打开的级联面板，避免悬停行列与面板内容错位。
- 长列表在面板内滚动：面板高度按锚点上下较大一侧收敛，内容不足时收缩到内容高度，
  超出时以 `ScrollView` 在面板内滚动，`menu_width` 语义不变；重新打开从列表顶部开始
  （面板实例复用但滚动偏移不继承）。
- 打开后焦点交给内嵌菜单：↑↓ 移动、→ 展开子菜单、← 收起、Enter 选中，Esc 先收级联
  面板再关 Dropdown；键盘移动时焦点项自动滚入面板视口。菜单失焦（Tab / 程序化转移）
  会收起 Dropdown；关闭时把焦点归还打开前的组件，若焦点已被用户移出面板则不抢回，
  原组件已卸载时回退到 `Dropdown` 自身。
- 指针语义与外点判定细化：移入级联面板视为仍在 Dropdown 内，取消悬停触发的延迟关闭；
  外点落在面板或触发器内时只收起级联（同一次点击不再先关后开），落在全部面板之外才
  连同 Dropdown 一起关闭；触发器点击处理器只响应触发器子树，不再误收菜单面板冒泡的点击。
- `examples/navigation/demo_dropdown.py` 增加级联子菜单（含三级嵌套）、25 项长列表滚动
  与键盘操作说明；`tests/ui/navigation/test_dropdown.py` 覆盖级联、滚动与焦点关闭路径。

### 修复：`Color.lerp` 单侧透明端点除零

- `Color.lerp(begin, end, t)` 在 `t=0` / `t=1` 时直接返回 `begin` / `end`，与文档契约
  一致：此前单侧 alpha=0 时端点插值后的 alpha 为 0，预乘还原的 `premultiplied / alpha`
  抛 `ZeroDivisionError`。用户可观察到的场景是文字按钮 hover 起步（背景 alpha=0）后
  立即按下、以该状态为起点续播的过渡，不再触发
  `[AnimationController] Listener error: float division by zero`；中间进度仍走预乘插值，
  端点之间不得因端点短路整体退化。
- 补充 `Color.lerp` 单侧透明端点与 Button normal → hover(t=0) → active 续播的回归用例。

## 0.23.0 - 2026-12-20

> 本版聚焦页面切换与组件交互：`RouterView` 内置淡入淡出 / 四向滑动路由过渡，
> 公共 `CloseButton` 统一关闭件，布局容器以 `clip_content` 明确选择是否裁剪，
> 综合演示重写为自绘标题栏 + 单窗口锚定日志浮层。**0.22.2 → 0.23.0 有破坏性 API 变化**：
> `Drawer` / `PerformanceOverlay` 不再把自身注册为焦点目标，`Fullscreen.close_button`
> 改为 `CloseButton`，`Card` 内容区默认不裁剪，关闭回调的原生 `event.target` 改为
> `CloseButton`。迁移见 [docs/MIGRATION_0.23.md](docs/MIGRATION_0.23.md)。

### 新增：`RouterView` 内置路由切换过渡

- `RouterView(transition=...)` 新增 `"fade"`、`"slide_left"` / `"slide_right"` /
  `"slide_up"` / `"slide_down"`，也接受新公开枚举 `RouteTransition`；默认 `"none"`
  立即替换，保持旧行为。字符串忽略大小写与 `-` / `_` 写法，`RouterView.transition`
  可在运行期切换且只影响后续导航；`None` 表示关闭视图过渡。
- 路由级配置优先：`Router` 的声明式字典、`RouteConfig` / `Router.add_route(...)`
  与嵌套子路由均可声明 `transition`（`None` 继承视图设置，显式 `"none"` 可关单条动画）。
  `Router.last_action` 记录最近一次成功导航的 `"push"` / `"replace"` / `"back"` /
  `"initial"`；`back` 自动反转方向性过渡，`push` / `replace` 保持声明方向，初始页不播放。
  非法视图过渡值抛 `ValueError`，非法路由配置记录告警并回退视图设置。新增公开辅助
  `motion_direction(mode, action)` 查询反转后的方向名。
- 时长读主题 `duration_base`，进出场等时长；两端共用启动时读取的 `easing_default`
  和同一进度，旧页滑出距离与新页尚未进入的距离互补，淡出与淡入同时叠加。
  `reduced` / `off` 档位或零时长时立即落位，不注册动画帧；过渡中切到降级档位会立即收尾，
  播放中切换主题不会让两端使用两条曲线。曲线作用于页面不透明度 / 位移，不把页面内
  嵌套的半透明效果合并成一次离屏合成。
- 过渡保持交互与生命周期正确：退场旧页仍绘制但不接收鼠标、悬停、焦点、键盘及待处理点击，
  其名下浮层在离场开始时撤下、收尾后才真正卸载；新页滑动后的命中热区与局部坐标跟随
  可视绘制位置，键盘焦点转入新页。再次导航先收尾仍在退场的旧页，过期回调不会误删新页；
  嵌套路由只切换子页时外层实例保持，内层视图独立过渡。
- 逐帧只重绘不重排：滑动按视图局部矩形统一位移与裁剪，完全在裁剪区外的页面跳过绘制，
  脏边界只报告裁剪区内的保守覆盖。新增 `examples/core/demo_router_transition.py` 与
  `tests/ui/navigation/test_router_transition.py`，`GUIDE_router.md` 补充配置、键盘焦点与
  降级说明。

### 新增：公共 `CloseButton` 统一关闭件

- 新增并从 `tiny_gui` / `tiny_gui.ui` 导出 `CloseButton`：内置 `Close` 图标，支持
  `size`（图标）、`box_size`（按钮盒）、`radius`、`color` / `hover_color` /
  `active_color` / `disabled_color`、`background` / `hover_background` /
  `active_background`、`owner`、`focusable`、`on_click`；样式参数有同名 property，
  未显式指定时由对应的 `effective_xxx` 实时读取主题中性阶，默认无背景。
- 视觉与命中分离：视觉盒不因热区放大而挤压布局，命中以盒中心外扩到至少 24×24；
  `focusable=True` 时挂载注册 FocusManager、绘制统一焦点环、Enter / Space 经原生点击
  链激活；自身或 `owner.disabled` 只阻断交互并保持语义色。`focusable=False` 仅供宿主
  自管焦点 / 键盘的场合使用。
- Alert / Message / Modal / Drawer / Notification / Fullscreen / PerformanceOverlay /
  Picture preview / Tag / Tabs 全部接入公共实现；盒式关闭件保留 Modal 32×32、
  Drawer 24×24、Notification 22×22 与 hover / active 底，行内关闭件保持无底色、仅图标色
  过渡，Modal 关闭件统一提供焦点环与键盘激活。新增 `examples/display/demo_close_button.py`
  与 `tests/ui/display/test_close_button.py`，并更新设计指南的关闭件规范。

### 破坏性：关闭件重构的公开接口变化

- **`Drawer` / `PerformanceOverlay` 不再混入 `FocusableMixin`**：`closable=True` 的
  Drawer 与性能浮层不再把宿主自身注册为焦点目标，改由启用的关闭件子组件
  （`CloseButton`）承担焦点注册、焦点环与 Enter / Space 关闭；`Drawer(..., closable=False)`
  不再注册自身。两类上的 `is_focused()` / `is_focus_visible()` /
  `paint_focus_ring()` 等继承方法不再存在，焦点查询改用 `window.focus_manager` 或
  `CloseButton`；Drawer 遮罩 / ESC 关闭与浮层焦点归还协议保留。详见迁移指南 §1。
- **`Fullscreen.close_button` 类型变更**：返回的退出件由 `Optional[Icon]` 改为
  `Optional[CloseButton]`，仍是右上角可聚焦的退出入口，但不再提供 `Icon` 的 `.text` /
  `.svg` / `.paths` 等图标接口，配色走 `CloseButton` 的常态 / hover / active 属性。
  依赖原具体类型或直接改写图标属性的代码需迁移，见指南 §2。
- **原生关闭回调的目标改为 `CloseButton`**：Alert / Tag / Modal / Drawer 等被迁移组件由
  关闭件触发的 `on_close` / `on_cancel` 仍接收原生 `Event`、仍可 `prevent_default()`，
  但 `event.target`（及派发时的 `current_target`）现在是 `CloseButton`，`local_x` / `local_y`
  也相对关闭按钮，而不再是旧的内部实现。Esc / 遮罩触发的回调不受影响，见指南 §3。
- **默认裁剪策略变更**：`Card` 内容区不再硬编码裁剪，默认 `clip_content=False`，原先依赖
  卡片自动裁掉外溢内容的应用需显式传 `Card(..., clip_content=True)`；其他布局容器新增
  `clip_content` 参数，旧的 `Stack(clip_behavior=...)` 仍等价于新开关。部分容器将新参数放在
  `key` 之前，原来按位置传 `key` 的调用需改为关键字，见指南 §4。

### 新增 / 变更：布局容器 `clip_content` 按需裁剪与 `Badge` 绘制边界

- `Row` / `Column` / `Flexible` / `Expanded` / `Wrap` / `Align` / `Center` / `Padding` /
  `SizedBox` / `Container` / `Stack` 与 `Card` 内容区统一提供 `clip_content`
  （默认 `False`）：不裁剪时按钮光晕 / 焦点环、角标、阴影等子组件外溢绘制保持可见，
  容器 `paint_bounds()` 并入可见子组件的绘制边界，供视口剔除与分层渲染脏区使用；
  视觉外溢不扩大命中。显式 `clip_content=True` 只把子组件绘制裁到容器局部布局矩形，
  不裁自身背景 / 边框 / 阴影，也不影响滚动视口与 `ClipRect` / `ClipPath` 效果器。
- 标准布局容器的 `clip_content` 是纯绘制期开关：运行期切换只请求重绘、不重排；
  `Stack.clip_behavior` 保留为读写同一存储的兼容别名，同时传入时 `clip_content` 优先。
  `Card` 的开关经内部 `Stack` 作用于内容区，切换会重建内部子树并保留卡片自身阴影边界。
  `GUIDE_layout.md`、演示 `examples/layouts/demo_stack.py` 与 `tests/ui/test_paint_culling.py`
  同步覆盖。
- `Badge.paint_bounds()` 补齐三类漏算：圆点 / 数字角标溢出的几何与 `render` 同源（含边框），
  包裹子组件按其可见 `paint_bounds` 外溢（如 Button 光晕 / 焦点环、Transform 位移），
  离场 zoom 全程沿用旧形态边界直到动画归零；空闲空角标保持布局矩形。

### 修复 / 对齐：导航组件尺寸预留与演示日志语义色

- `Steps` 水平模式按当前主题 / 组件 token 的字号与行高计算所需高度：带描述时预留
  圆点、标题间距、标题行高、描述间距与描述行高，描述不再被组件自身高度截断；纯标题步骤
  仍保持原基线高度。
- `Tabs` 水平标题栏布局把栏下 `margin_below` 计入总高与内容区起点 / 高度，活动内容
  底边不再越出 Tabs 自身高度而被父容器裁切，顶 / 底位置与现有外观对齐。
- 综合演示日志按 `ConsoleType` 语义着色：主题 / 路由 / 启动用 `primary`，普通操作
  `info`，成功 `success`，边界 / 取消 / 重置 `warning`，危险确认 `danger`；语义色随亮 / 暗
  主题实时解析，表单回显等明细保持默认前景色。新增颜色、类型与主题切换回归。

### 变更：综合演示 `examples/demo_complete.py` 与文档

- 综合演示重写为无边框主窗口 + 自绘标题栏：`DragArea` 拖动 / 双击最大化，窗口最小化 /
  最大化 / 关闭与主题切换按钮、最大化 / 还原图标随窗口状态同步；九大能力域集中到同一
  窗口的左侧菜单与路由页，首页能力地图与侧栏 / 路由保持一致。
- 日志改用主窗口内的非模态 `AnchoredPanel` 浮层卡片，不再创建第二个顶层窗口；标题栏
  日志按钮切换显示，卡片头部握把可拖动、隐藏期间继续收集，拖拽结束恢复光标；主窗口
  启用内置 `slide_left` 路由过渡并在动效降级时同步替换。README 新增综合演示真实截图，
  演示冒烟测试补全单窗口、标题栏窗口控制、日志浮层拖拽 / 切换与路由过渡回归。
- 新增 `demo_router_transition.py` 与 `demo_close_button.py`（窗口型演示 102 → 104），
  `GUIDE_router.md`、`GUIDE_layout.md`、`GUIDE_design.md` 同步新能力；新增
  `docs/RELEASE.md` 发布操作手册，根契约精简为跨目录底线并将细则归位到各目录契约，
  常驻指南移除当前发布版本声明；README 去除逐版变更与迁移历史，版本说明由本日志和迁移指南维护。

## 0.22.2 - 2026-12-17

> 本版聚焦表单体验：`Form` / `FormItem` 新增 `label_width="auto"`，按表单内可见自动项的
> 最宽标签共享列宽；左侧标签模式按 antd `control-input` 语义统一主控件垂直对齐；
> 重写全量输入组件演示。0.22.1 → 0.22.2 无破坏性 API 变化。

### 新增：Form / FormItem `label_width="auto"` 自动最宽标签

- `Form` / `FormItem` 新增 `label_width="auto"`：左侧标签列宽取表单内所有未固定数值宽度的
  表单项中，最宽标签所需宽度（含可见必填星号、星号间距、冒号与 1px 取整余量），
  各控件左缘对齐、逐帧保持同宽。
- 标签宽度经渲染器 `measure_text` 实测（headless 用确定性测量；失败回退
  `estimate_text_width`），随标签文本（含响应式绑定）、`required` / `Form.required_mark`、
  主题与表单默认值即时重算，增删成员后自动收缩 / 扩展。
- `FormItem(label_width=数值)` 始终优先且不参与共享计算；`label_width=None` 继承表单设置
  （主题 token `Form.label_width=0` 仍为标签在控件上方）；表单级 `label_width` 支持在
  `"auto"` / 数值 / `None` 间运行期与响应式切换，固定宽度与 `None` 行为保持不变。
- 无标签项不占标签列；自动列宽无内置上限，父约束过窄时由 `Row` / `Expanded` 约束取交集裁切。

### 修复 / 对齐：按 antd `control-input` 语义统一主控件垂直对齐

- 左侧标签（固定数值或 `"auto"`）的主控件进入 `min-height = 标签行高` 的对齐槽位：
  所有主控件统一在槽内垂直居中，矮于行高者居中（Slider / Switch / 短 textarea /
  单行选项组等），高于行高者自然撑高槽位并从顶部展开；不再按控件类型维护白名单。
  `help` / `extra` 留在槽位外，常驻说明或校验提示不改变标签与主控件的对齐基准。
- 顶部标签（`label_width=None`）布局不变；运行期增删标签时重建结构并同步对齐槽位。

### 变更：全量输入组件演示 `examples/form/demo_form.py`

- 重写 `demo_form.py`：在同一张 `label_width="auto"` 表单中演示全部公开输入组件，
  提供布局切换与提交 / 重置，并补 auto 列宽回归测试与演示交互测试；
  README 与实现指南同步补充 `label_width="auto"` 说明。

## 0.22.1 - 2026-12-17

> 本版补齐窗口 / 应用生命周期与输入状态契约：创建期 `WindowSpec` 与首帧后显示、
> 窗口尺寸统一为客户区语义并按 DPI 换算约束、无标题栏窗口对齐 winit 的系统样式与投影、
> 键盘失焦合成 `KEY_UP` 与修饰键快照、文件拖拽悬停事件；同时对齐 Button icon-only
> 方形盒与关闭件 active 态，修复 IME 组合提交丢失、Picker 今天单元格悬停样式等缺陷。
> 0.22.x → 0.22.1 无破坏性 API 变化；窗口尺寸语义与无标题栏窗口外观变化见下。

### 新增：创建期窗口规格 `WindowSpec` 与首帧后显示

- 新增不可变值类型 `WindowSpec`（平台层导出）：`title` / `width` / `height` / `x` / `y` /
  `icon_path` / `title_bar` / `frame` / `corner_radius` / `scale_factor`。`Window.open()`
  一次性把规格交给平台窗口；Windows 在 `CreateWindowExW` 阶段直接应用标题、客户区尺寸、
  位置、图标与装饰样式（无标题栏 / 无边框 / 圆角），不再先创建再逐个 setter 调整。
  `WindowsWindow` / `HeadlessWindow` 保留旧构造参数兼容，并新增仅关键字参数 `spec=`。
- `IWindow.show_after_first_paint()`：默认实现直接 `show()`；Windows 实现在隐藏状态先请求
  绘制首帧再 `ShowWindow`。`Window.open()` 非最小化启动优先走该路径，避免空白窗口闪现。

### 新增：文件拖拽悬停事件与 OLE 拖放目标

- 新增 `EventType.DRAG_ENTER` / `DRAG_OVER` / `DRAG_LEAVE` 与 `DragEvent` /
  `DragInputEvent`（`files` 列表 + 客户区逻辑坐标）。组件用 `on(EventType.DRAG_ENTER, ...)`
  等监听；未被子树消费时回退窗口级 `on_drag_enter` / `on_drag_over` / `on_drag_leave`
  回调；落下仍走 `DROP_FILES`。
- Windows 启用文件拖放后注册 OLE `IDropTarget`（`FileDropTarget`），经
  `IDataObject::GetData(CF_HDROP)` 读取文件列表，悬停 / 移动 / 离开 / 落下均产出回调并返回
  `DROPEFFECT_COPY`；禁用时仍由拒绝目标显示禁止光标。
- UI 层在悬停目标切换时向旧目标合成 `DRAG_LEAVE`、向新目标合成 `DRAG_ENTER`，并在失焦 /
  落下时清理目标，保证落区高亮不残留。`Upload` 收到拖拽悬停时显示落区 hover 底色与描边。

### 新增：键盘输入状态契约与统一修饰键快照

- 新增 `EventType.MODIFIERS_CHANGED` 及数据对象 `ModifiersEvent` / `ModifiersInputEvent`
  （`ctrl` / `shift` / `alt`）：修饰键状态真实变化时派发一次，与 `KEY_DOWN` / `KEY_UP`
  同路径优先派发给聚焦组件（无聚焦时整树深度优先）。
- 键盘与鼠标事件统一携带 `ctrl` / `shift` / `alt` 快照：`MouseEvent` 新增 `alt`，
  合成 `MOUSE_LEAVE` 沿用当前快照；`KeyEvent` 新增 `repeat`（自动重复）与 `is_synthetic`
  （合成释放）。`HeadlessRunner` 鼠标注入接口同步支持 `alt`。
- 窗口失焦时按 LIFO 顺序为仍按下的键合成 `KEY_UP`（`is_synthetic=True`，保留按下时的
  修饰键快照），随后派发修饰键复位的 `MODIFIERS_CHANGED`，避免按键状态卡住。

### 变更：App 前后台生命周期上提为 App 级单一状态

- `App(...)` 新增 `on_app_foreground` / `on_app_background` 回调与只读 `is_foreground`。
  `APP_FOREGROUND` / `APP_BACKGROUND` 以 App 为单一事实来源去重：状态真实变化时 App 回调
  触发一次，并向所有已登记窗口的兼容回调各广播一次；重复的窗口级平台事件不再重复触发。
  无 App 的独立窗口保留原单窗口行为。

### 修复：窗口尺寸统一为客户区语义并按 DPI 换算约束

- `Window(width, height)` / `resize` / `set_bounds` / `WindowSpec` 以及 `IWindow.set_size`
  / `get_size` / `get_client_rect` / `set_size_constraints` 统一为客户区语义：Windows 以
  逻辑客户区尺寸乘总缩放（系统 DPI × 自定义 `scale_factor`）得到物理客户区，再按当前装饰
  经 `AdjustWindowRectExForDpi`（旧系统回退 `AdjustWindowRectEx`）扩展为非客户区外框；
  `get_size()` 返回 `GetClientRect` 的物理客户区尺寸。**标准有边框窗口的外框现在比给定
  客户区尺寸多出标题栏 / 边框**（旧实现把宽高当外框尺寸）。
- 客户区大小约束保持逻辑像素：窗口附加前暂存，附加后下发；`WM_GETMINMAXINFO` 每次按当前
  总缩放与装饰换算为物理外框约束，DPI / 自定义缩放变化后自动生效。headless 后端同步
  客户区语义（`get_size` 计入自定义缩放）与约束归一化。
- `DpiChangedEvent` 新增可选 `width` / `height`：DPI 变化建议矩形应用后的客户区逻辑尺寸
  （含自定义缩放）；Windows 在 `WM_DPICHANGED` 应用建议矩形期间抑制自触发的
  `WINDOW_RESIZE`，由 `DPI_CHANGED` 一次性携带新尺寸，不再重复派发。

### 变更：无标题栏窗口对齐 winit（保留框架样式与 DWM 系统投影）

- Windows 无标题栏窗口始终保留 `WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX | WS_MAXIMIZEBOX`
  框架样式位（Aero Snap 等系统行为所需），仅由 `WM_NCCALCSIZE` 去掉非客户区；
  `WS_THICKFRAME` 仍由 `frame` 独立控制。移除 `DwmExtendFrameIntoClientArea` 方案。
- 保留系统边框（`frame=True`）的无标题栏窗口在客户区顶部 / 底部各留 1px 非客户区触发
  DWM 系统投影（对齐 winit `undecorated_shadow`，代价是顶部 1px 描边）；`frame=False`
  时无投影且固定尺寸。最大化客户区由 `WM_NCCALCSIZE` 取所在显示器工作区，
  `WM_GETMINMAXINFO` 只保留尺寸约束。

### 修复：平台事件与帧交付同级，IME 组合提交不再丢失

- `Window.dispatch_event` 入队改用 `TaskPriority.HIGH`（与帧交付同级）：同优先级 FIFO
  保证已入队的输入 / 平台事件先于后到的帧回调处理，同时不被普通 UI 回调挤压；
  `on_pointer_leave` / `on_capture_lost` 同步提升为 HIGH。
- Windows `WM_IME_COMPOSITION` 的 `lParam` 同时带 `GCS_COMPSTR` 与 `GCS_RESULTSTR` 时，
  按「`IME_PREEDIT` → `IME_COMPOSITION_END`」顺序产出多个事件（旧实现处理预编辑后直接返回，
  同一消息中的最终提交文本被丢弃）；消息转换改为可返回事件列表，IME 事件同样携带修饰键快照。

### 修复 / 对齐：Button icon-only、关闭件 active 态与 Picker 今天悬停

- **Button icon-only**（对齐 antd `.ant-btn-icon-only`）：无文字且有 `icon` 或 `loading` 时
  按钮为 `effective_height × effective_height` 方形（SM / MD / LG = 24 / 32 / 40），忽略
  `padding_x` 与文字按钮的紧凑高度；并修复无文字时仍为图标 / loading 保留尾部间距导致
  悬停底右侧多出空白。
- **Drawer / Notification 关闭件**：新增 active 底色 token `close_bg_active`（→ `fill`），
  按下只进入 active 态、释放时仍命中同一关闭件才关闭；移出 / 离开 / 隐藏时清除按下态。
- **Calendar / Picker**：今天单元格的描边与悬停背景独立叠加（旧实现今天分支遮蔽悬停分支，
  每月 15 日 CI 的 RangePicker 悬停用例失败）；补注入 `today` 的确定性回归用例。
- `GUIDE_design` 补充 Button icon-only 与组件内关闭件（Modal 32×32 / Drawer 24×24 /
  Notification 22×22）常态 / hover / active 尺寸与配色规范。

## 0.22.0 - 2026-12-15

> 本版对齐 antd v6.7.2 视觉与动效、拖拽区改为事件期 `DragArea`、拆分
> `Window.title_bar` / `Window.frame`、移除第三方品牌图标，并修复 DComp / D2D
> 渲染、颜色插值、动画生命周期与一批组件交互缺陷。
> **破坏性**：删除静态拖拽区 API（`set_drag_region` / `clear_drag_region`），
> 改为事件期拖拽 `DragArea`；移除全部第三方品牌图标。0.21.x → 0.22.0 迁移见
> [docs/MIGRATION_0.22.md](docs/MIGRATION_0.22.md)。

### 破坏性：移除全部第三方品牌图标

品牌 logo 属于各公司商标，MIT 仅覆盖图形文件的著作权、不授予商标权；框架只保留通用语义图标：

- `icons._ICON_SVGS` 447 → 376（首轮移除 69 个品牌图标后补删 `x` / `discord`），
  同步移除 17 个公开工厂函数（`Docker` / `DotNet` / `HarmonyOS` / `Java` /
  `JavaScript` / `Kubernetes` / `Linux` / `MacCommand` / `OpenAI` / `Pinterest` /
  `Python` / `Ruby` / `Spotify` / `TikTok` / `Twitch` / `X` / `Discord`）与 `__all__` 条目；
  `create_icon("wechat")` 等品牌名现抛 `ValueError`。
- 需要品牌标识时用 `Icon(svg=...)` 内联自有素材；回归用例从字典 / `__all__` / 属性 /
  `create_icon` 四条路径锁定品牌名不得回流。

### 修复：PreviewGroup 预览缺少上一张 / 下一张切换按钮（对齐 antd preview）

此前预览浮层把上一张 / 下一张 / 关闭做成 `variant="text"` 的文字按钮（仅 14×18 的
`‹` / `›` / `✕` 字形），夹在图片两侧且无底色，几乎看不出是切换控件；操作响应也与
antd 不完全一致。现对齐 antd v6 `Image.preview`：

- 新增 `_ImagePreviewPanel` 预览面板：图片居中（最大宽 100% / 高 70%），
  上一张 / 下一张为 42×42 圆形半透明图标按钮（`Left` / `Right` Outlined 图标）
  贴左右边缘垂直居中，关闭件贴右上角，计数居中贴底；单图隐藏左右切换件。
- 新增 `_PreviewActionButton` 操作件：常态 / hover / 按下 / 禁用状态色走
  `PreviewGroup` 组件 token（`preview_operation_bg` / `preview_operation_bg_hover` /
  `preview_operation_color` / `preview_operation_color_disabled`），可聚焦、
  Enter / Space 等价点击、禁用不占 Tab 且光标 not-allowed。
- 操作响应对齐 antd：首张禁用上一张、末张禁用下一张，点击与 ←/→ 均不循环；
  点击遮罩空白 / contain 留白关闭，点图片本体与操作件不关闭；ESC 关闭；
  多图才启用 ←/→ 切换。
- 新增 `PreviewGroup` 指标 `preview_control_size` / `preview_control_icon_size` /
  `preview_control_margin` / `preview_footer_offset` / `preview_image_max_height_ratio`；
  同步组件令牌文档与回归用例（布局几何、禁用点击、边界不循环、操作件配色）。

### 修复：DComp 局部更新未裁剪绘制，半透明底逐帧叠加变深（Table 斑马纹）

DComp 分层渲染做局部更新时，`IDCompositionSurface::BeginDraw(updateRect)` 只限定
`EndDraw` 写回的表面区域，**不会裁剪**其后的 Direct2D 绘制。此前的实现只在
`updateRect` 内 `clear` 后重绘整棵组件树，于是半透明填充（Table 斑马纹 / hover
行背景等 alpha 色）被继续画到更新区域外的旧表面像素上逐帧累积——典型症状：
鼠标在页面中任意表格上移动时，视口内其他表格未被重绘的斑马纹行逐帧变深，
多次 hover 后从 2% 灰变成深灰。

- 渲染器在局部更新时把 `D2DGraphicsContext` 显式裁剪到 `updateRect`（按缩放换算
  回逻辑坐标，与 `updateOffset` 预置的 RT 变换一致），并在 `end_paint_layer`
  对称 `restore_clip` 后再 `dispose`；整表面更新路径不受影响。
- 新增回归：`tests/platform/test_dcomp_renderer.py::TestPartialUpdateClipsDraw`
  （裁剪矩形换算、裁剪/恢复配对），并在真实 DComp 窗口中验证多个表格反复 hover
  后斑马纹像素保持稳定。

### 修复：Tree 选中背景切割箭头 / 压住勾选框、勾选框与文字重叠

此前 Tree 把行高亮画成「整行内缩 8px」的直角色带：`switcher` / 勾选框在色带之外
或与色带交叠（选中首项时箭头左半被切掉），而勾选框与文字起点都按旧布局（20 / 24）
绘制，开启 `checkable` 后勾选框直接压在文字上。现对齐 antd v6 Tree 结构：

- 行内顺序为 `indent → switcher 槽位(switcherSize = 行高 24) → 勾选框(16) →
  node-content-wrapper`，间距统一为 antd 的 `marginInlineEnd = (24 − 16) / 2 = 4`
  （`tree_metrics()["text_gap"]` 20 → 4、`checkbox_gap` 4）；箭头字形在 24px 槽位内
  居中，命中区覆盖整个 switcher 槽位。
- 高亮 / hover 背景改为 **node-content-wrapper 自身**：从勾选框之后开始（不再从
  x=8 起画），带 `paddingInline = 8` 与圆角 6，默认随内容宽度收缩，不覆盖箭头与勾选框。
- 新增 `Tree.block_node`（antd `blockNode`）：为 True 时 content-wrapper 铺满剩余行宽；
  `TreeSelect` 下拉内固定开启（对齐 antd TreeSelect `flex: auto`）。
- 新增回归：`tests/ui/display/test_tree_p1.py::TestTreeSearch::test_selected_band_geometry_antd`
  与 `test_tree_select_panel_uses_block_node`，并同步修正勾选 / 箭头命中与 metrics 断言。

### 修复：Image 预览点击遮罩后叠加多层、越点越黑

预览浮层以缩略图 `Image` 为 `logical_parent`，浮层内的 `CLICK` 会沿声明链冒泡
回缩略图；缩略图的预览开关未校验 `event.target`，于是点预览大图 / 关闭 / 空白
backdrop 都会被当成再次点击缩略图，每点一次新增一层 `ModalMask`（0.45 黑遮罩
叠加，视觉上越点越黑）。现对齐 antd v6 的 preview 行为：

- 缩略图只在**自身**被点击时打开预览；浮层内冒泡回来的 `CLICK` 一律忽略。
- preview body 的透明区域等价 antd 的 mask（antd 为 `pointer-events: none`，
  非图片 / 操作件的点击落回遮罩）：面板空白处与 `contain` 留白按下即关闭预览。
- 关闭 / 上一张 / 下一张按钮点击不再触发重开；预览图片本体不关闭、不叠加。
- 新增回归：`tests/ui/display/test_image_preview.py` 覆盖内容点击不叠加、关闭
  按钮不重开、空白 backdrop 关闭、多图切换不叠加。

### 修复：Menu / ContextMenu 弹层首项贴顶、四边留白不一致

弹层面板此前从 y=0 开始逐行堆叠：hover / 选中背景只在行内上下各缩 1px，
而左右缩 4px（`hover_inset`），首项到面板上边框的距离明显小于到左右边框，
「选项贴着边框」。按 antd v6 `itemMarginBlock`（= `marginXXS` 4，与
`itemMarginInline` 同值）补齐行上下留白与行间距：

- 新增 `menu_metrics()["item_margin_y"]`（默认 4；ComponentToken 公开，可经
  `components.Menu.item_margin_y` 覆盖），面板内容高度 / `row_top()` / 滚动 /
  命中（`_row_at`）统一计入：首行到上边框、末行到下边框、相邻行之间均为 4px。
- hover / 选中背景改为整行高度（去掉上下各 1px 内缩）；`divided` 项顶部的
  分割线仍让位 1px，不被高亮覆盖。
- Menu（水平 / 垂直 / 收起弹层）与 ContextMenu 共用该几何；`vertical_fit` /
  级联子面板对齐改走 `row_top()`，无需另行偏移。
- 新增回归：`tests/ui/navigation/test_menu.py::TestMenuPopupItemInsets::
  test_row_margins_match_hover_inset`（首行背景到上 / 左 / 右边一致、末行到底边
  一致、相邻行间距一致）。

### 修复：浮层盖住标题栏拖拽区时内容不可交互

静态拖拽区在 `WM_NCHITTEST` 返回 `HTCAPTION`，该区域的鼠标消息全部变成非客户区
消息，不进入 UI 命中链——不只是点击，hover / ENTER-LEAVE / CLICK / 右键菜单都
失效，盖在标题栏上的 Modal / Dropdown / Tooltip 因此完全点不动。排除区只能覆盖
应用事先已知的矩形，无法跟随浮层开合。

- 新增 `DragArea`（`tiny_gui.ui.DragArea`）：客户区事件期拖拽，位移超过
  `_metrics.DRAG_THRESHOLD`（4px，< 双击容差 5px）才调 `window.begin_drag()`；
  拖拽区内的按钮 / 输入框自动排除，纯展示组件（含默认 `selectable` 的 `Text`）
  仍可拖动；双击切换最大化 / 还原。
- 新增 `Window.begin_drag()`：清按下态 + 释放逻辑捕获 + 拖拽结束后重同步悬停
  （`start_drag()` 保留为裸平台入口）。
- 删除 `Window` / `IWindow` / 各后端的 `set_drag_region()` / `clear_drag_region()`；
  无边框窗口的 `WM_NCHITTEST` 客户区一律返回 `HTCLIENT`（四边/四角缩放不变）。
- `WindowsWindow.start_drag()` 的 `lParam` 改传当前光标屏幕坐标（负坐标副屏 /
  非 100% DPI 下不再把窗口拽向主屏原点）。

### 新增：Rate 支持组件模板自定义图标（antd `character` 语义）

`Rate.character` 除单字符（默认 `★`）外，还可传入**未挂载**的组件模板
（`Icon` / `Svg` / 任意静态组件）：Rate 按 `count` 为每颗星复制独立实例，颜色与
尺寸随星色 / `star_size` 同步，半星裁剪、`read_only` / `disabled` 语义不变。
模板必须未挂载、无响应式属性绑定、无 `on_click`（图标仅作装饰，交互由 Rate 处理）。

```python
Rate(value=3, character=Icon(text="♥"))
Rate(value=3.5, allow_half=True, character=Heart())   # 内置图标库
```

- 运行期可在字符与组件模板之间切换；`count` 变化重建图标实例，主题 / `star_size`
  变化在布局中同步字号。
- 传入已挂载 / 有响应式绑定 / 带点击回调的模板会抛 `ValueError`，不静默降级。

迁移见 [docs/MIGRATION_0.22.md](docs/MIGRATION_0.22.md)。

### 新增：`Window.title_bar` 与 `Window.frame` 拆为两个正交参数

- 标题栏（caption）与系统边框（缩放粗边框 / 投影 / Aero Snap）不再由 `title_bar`
  单一开关隐含绑定：`frame` 默认 `True`，`(title_bar, frame)` 四种组合均有效
  （标准窗口 / 固定尺寸对话框 / 自绘标题栏 + 系统边框 / 完全无装饰）；原
  `title_bar=False` 代码的观感与行为不变。
- `IWindow` 新增 `set_frame_visible()` / `is_frame_visible()` 与能力位 `frame_control`；
  Windows 样式计算收敛到 `_apply_chrome_styles()` 单一出口，headless 同步记录。
- `Window` 补齐 `title_bar` 公开 property 并新增 `frame` 参数 / property。

### 对齐 antd v6.7.2 视觉与动效（P0–P2）

- 逐组件对账 27 个组件（Avatar / Badge / Divider / Statistic / Timeline / Tree /
  Descriptions / Collapse / Card / Upload / Image / Progress / Table / Segmented /
  Radio / Checkbox / Slider / Switch / Transfer / Tabs / Menu / Steps / Pagination /
  Alert / Message / Notification / Tooltip）的 token 与 motion 规格，三主题
  （light / dark / compact）与 token parity 基线同步，逐条对照表见
  [GUIDE_design §7.1](docs/GUIDE_design.md)。
- P0 零散 token 收口：Button / Tag / Select / Input / Switch / Rate / Empty / FormItem。
- P1–P2 组件补齐：Drawer / Modal / Popover + Popconfirm / Message + Notification /
  Skeleton / Alert / Result / Cascader + TreeSelect / Picker / Menu / Collapse /
  Tree / Carousel。
- 修正 Menu inline 缩进：`menu.indent` 恢复 antd `inlineIndent=24`（顶层
  `base_indent` 保持 20，`inline_indent` 实例覆盖继续生效）。
- Tree 容器补 `bg_container` 底色 + 圆角 6，复选框间距按 antd 行结构收紧。
- Collapse 展开动效补 opacity 与 height 同步过渡；Alert 离场 0.3s 且高度裁剪
  与 opacity 同步，退场期间布局保持到动画完成、绘制期收缩避免逐帧重排。

### 修复：Button 点击波纹改为 antd Wave 光晕语义

覆盖层与控件同尺寸、背景透明，靠 box-shadow spread 0→6px 扩张为沿边框外扩的光晕；
opacity 2s 淡出、`click` 捕获阶段触发（按下→拖出→松开不播放），目标色按
border → background → text 首个非纯白 / 非全透明值选择。`paint_bounds()` 外扩
`WAVE_SPREAD`（6px），避免分层渲染下被视口剔除。

### 修复：颜色插值改为预乘 alpha，修复 Select 选项跨边界闪深

`lerp_color` / `ColorTween` 逐分量插值在半透明与不透明端点之间会经过更深的中间色。
新增 `Color.lerp` 作为唯一权威算法，`ColorTween` 与组件层 `lerp_color` 统一委托；
两端不透明时与逐分量插值逐位相同，其余状态色过渡不受影响。

### 修复：动画基元 dispose / revive 成对，修复主题重建后过渡冻结

组件 unmount 复用后 `MotionValue` / `OverlayMotion` / `Presence` 不再永不推进：
`dispose()` 只停表并保留 listener，`on_mount` 幂等 `revive()` 接回并落位 / 续播被打断的过渡。
覆盖 Switch / Checkbox / Radio / Slider / Input / InputNumber / Tag / Alert / Select /
Show / MenuPanel / AnimatedProps / AnchoredBubble 等组件。

### 修复：D2D clip_path 层未初始化导致 ClearType 文字整体消失

`ID2D1Layer` 推层参数由 `D2D1_LAYER_OPTIONS_NONE` 改为
`D2D1_LAYER_OPTIONS_INITIALIZE_FOR_CLEARTYPE`，修复 Table 圆角表面内表头 / 行文字
全消失（同一根因还影响 Avatar 首字母、Image 占位文字、Skeleton、ClipPath / Wave 子树）。

### 修复：阴影 blur 按 CSS 语义折算（外扩 blur/2），修复小表面光晕过大

分层圆角阴影外扩由全量 blur 改为 `blur / 2`（与 CSS box-shadow 一致），绘制与
`paint_bounds()` 同源；Tooltip 光晕 17px → 9px，Modal 等大表面观感基本不变。

### 修复：Collapse 命中偏移漏算内容区内边距，展开后点击错位

新增 `_header_tops()` / `_header_index_at()` 作为表头几何唯一来源，与 layout 公式同源；
命中 / 悬停 / 焦点环统一改用该结果，`get_preferred_size()` 补上 `contentPadding×2`。

### 修复：删除项后控制流行复用失效代理导致切换报错

`For` 复用判定改用传入 builder 的 item 对象身份，结构删除后位移行重建；store
reconcile 按 key 重排时 wrapper 随 raw 移动，保留子代理与 keyed 移动复用。

### 修复：Tabs 竖向 ink bar 贴标签栏与内容区边界

layout 输出 `_bar_width` 作为唯一出口：LEFT ink bar 贴标签栏右沿、RIGHT 贴左沿，
内容区从标签栏外沿开始，切换标签时横向固定、纵向跟随激活标题。

### 修复：Spin 遮罩圆角继承被覆盖子组件形状

`Spin` / `SimpleLoading` / `Disabled` 共用遮罩圆角解析，圆角继承被覆盖子组件的形状。

### 修复：统一单选 / 多选配色与禁用 / 半选语义（对齐 antd）

抽取共享的 `_selection_controls` 与表单 `_chip` 绘制，统一 Tree / Table / Cascader /
TreeSelect / Transfer 等组件的单选多选配色、禁用行图标色与半选态。

### 修复：独立 Scrollbar 轨道与滑块同粗（交叉轴居中）

独立 `Scrollbar` 的轨道宽度与滑块保持一致并在交叉轴居中。

### 修复：Pagination 换页后尾部按钮消失与窄宽越界绘制

修复页码窗口在换页后丢失尾部按钮，以及宽度不足时按钮越界绘制的问题。

## 0.21.0 - 2026-12-07

> 组件级设计令牌（ComponentToken）从试点铺到全量：全部 metrics / 颜色 schema 可经
> `components` 覆盖，raw style 颜色接受主题 token 名，antd parity 量化到 6.6.8；
> 同时新增实例颜色统一入口（`ColorLike`）与子树主题 `ThemeScope`。
> 后台任务新增进程载体 `executor="process"`，并修复三个"界面停止"类调度缺陷。
> 视觉审计 2026-12-01 / 12-06 全批次落地（空态 / 焦点环 / 命中区 / 字重 / 键盘协议），
> 并按 `https://ant.design/design.md` 对账修正一批默认值与 `motionEaseInOut`。
> 0.20.x → 0.21.0 **无破坏性 API 变化**，行为 / 默认外观变化见
> [docs/MIGRATION_0.21.md](docs/MIGRATION_0.21.md)。

### 修复：三个"界面停止"类调度缺陷（与 GIL 无关）

三条都是纯调度逻辑缺陷，共同症状是界面卡住不动，积压场景下可退化到秒级。
默认视觉与公开 API 不变；`BackgroundTask` 新增 `wait()`。

#### 1. EventLoop 排空无时间预算、不查 `_running`

`run()` 的内层循环为 `while True: process_events()`，生产者比消费快时永不返回：
`pump()` 拿不到控制权（`WM_PAINT` / 输入停止），且 `stop()` / `App.quit()` 退不出去。
实测持续投递时 3 秒内 `pump()` 只发生 **1 次**。

- 新增 `_drain_ui_queue()`：`_DRAIN_BUDGET_S = 0.008`（60Hz 半帧）+
  `_MAX_DRAIN_ROUNDS = 32` 双上限，每轮结束都回到 `pump()`（实测 50 次/3s）。
- 每轮重查 `_running`：`stop()` 最多延迟一个预算即可退出（回归：
  `tests/core/test_event_loop_fairness.py::test_stop_exits_promptly_under_backlog`）。

#### 2. 帧交付排在 `NORMAL` 队尾

`Window.post_frame_callback` 用默认优先级投递，队列积压上万条普通回调时本帧排在
其后，表现为"界面卡住"而不是掉帧。

- 改用 `TaskPriority.HIGH`（与用户输入同级）；同优先级仍是 FIFO，输入与帧的相对
  顺序不变。验收：60Hz 帧 + 后台 5k/50k/200k 事件每秒，三档均 **60/60 帧送达**。

#### 3. 每任务一线程 / 每定时器一线程

- `run_in_background`（`daemon=True`）改为**共享有界线程池**
  （`min(8, max(4, cpu_count))`，`TINY_GUI_BACKGROUND_THREADS` 可覆盖）：
  200 个并发任务线程数 **+6**（原 +200）。`daemon=False` 仍用专属线程
  （池 worker 全为守护线程，无法满足"不阻塞退出"）。
- `TimerManager` 改为**单调度线程 + 最小堆**：100 个 100ms 间隔定时器
  **+1 线程、0 新线程/秒**（原 +100 线程、804 新线程/秒）。线程空闲时自行退出，
  再次 `set_timer` 按需重建；周期重排用 `now + interval`（避免被拖慢后连续补发）；
  `set_interval(..., 0)` 钳制到 1ms 并告警（周期 0 会空转占满一核）。
- 新增 `BackgroundTask.wait(timeout)`：池任务没有专属 `_thread`，等待统一用它；
  回调改为**先入队再进终态**，`wait()` 返回时回调必已可见。
- 新增 `shutdown_thread_pool()`：测试与进程退出前关闭共享池（幂等，惰性重建）。

#### 测试

- 新增 `tests/core/test_event_loop_fairness.py`（8 例：pump 不被饿死、`stop()`
  及时退出、帧优先级、优先级序不变、轮次上限）；
- 新增 `tests/core/test_background_pool.py`（9 例：线程数有界、池满排队、
  线程复用、排队中取消、`wait()` 超时、池重建、`daemon=False` 专属线程、容量覆盖）；
- `tests/core/test_timer_manager.py` 按新内部模型重写（去掉对
  `threading.Timer.fire()` / `args` 的依赖，保留全部行为断言），新增单调度线程
  契约 6 例；
- `tests/core/test_background.py` 的 `_join` 改用 `task.wait()`。

#### 文档

`docs/GUIDE_implementation_patterns.md` 新增 §29.7（线程池契约）与 §30（三个缺陷的
成因、实测数据与修复）。

### 新增：run_in_background 支持 executor="process"

同一入口、同一套参数、同一个 `BackgroundTask` 句柄与状态机，新增进程执行载体，
用于绕开 GIL 执行 CPU 密集任务（线程载体在 4 个纯计算 worker 下把 UI 帧延迟
P95 从 1.7ms 拖到 84ms，进程载体保持 1.8ms）。

- **新增参数** `executor=`（`"thread"` 默认 / `"process"`）、`timeout=`
  （仅 process，秒；超时强杀子进程并走 `on_error(TimeoutError)`）。
- **新增能力** `BackgroundTask.terminate()`（线程模式退化为协作式 `cancel()`，
  进程模式真正强杀）、`BackgroundTask.executor` 只读属性。
- **新增类型** `ProcessTaskHandle`：`pass_task=True` + process 模式下子进程内
  收到的精简句柄（只有 `is_cancelled()`；父进程的 `BackgroundTask` 持有
  threading 原语，无法序列化）。
- **提交期校验**：process 模式要求 `fn` 可 pickle（lambda / 闭包 / 局部函数
  提交即 `TypeError`，附可操作提示）；`timeout` 与线程组合直接 `ValueError`，
  不静默忽略。
- **健壮性**：结果对象不可 pickle 时降级回传 `RuntimeError`，而不是让父进程看到
  "无结果退出"；子进程异常对象跨进程回传并保留类型；父进程启动后立即关闭管道
  写端，子进程崩溃时不会挂起。
- **测试**：`tests/core/test_background_process.py` 新增 20 例（成功 / 容器结果 /
  partial / 异常类型 / 不可 pickle 结果 / 协作取消 / terminate / timeout /
  参数校验 / API 一致性）；受限环境（无命名管道）自动跳过。
- **文档**：`docs/GUIDE_implementation_patterns.md` §29 新增选型表、spawn 硬约束
  与取消 / 终止 / 超时分工；`examples/core/demo_background.py` 示例 5 改为
  线程 vs 进程对照（含 `freeze_support()`）。

### 设计审计 P2 修复：字号 / 数字 / 状态 / compact / 焦点环（2026-12-06）

对应 `docs/AUDIT_design_2026-12-06.md` §三（审计时 9 条快照，已全部修复，见 §九）。

- 字号收口：Chart 轴 / Timeline 时间戳 / Table 辅助文本 12px；Progress 环内字号夹到字阶；
  Spin 的 tip 12 / 20；LoadingService spinner 24（compact 20）。
- 数字排版：`Font(tabular=True)` 接入 DWrite `tnum` 并用于 Chart / Table / Console /
  PerfOverlay；`TableColumn` 新增千分位 / 精度 formatter。
- 状态通道：Select 增加 loading 与空态详情；Empty 默认补「下一步」；Steps 新增 error 态；
  Pagination 激活页码补 primary 边框。
- 表面 / 网格 / compact：Table 默认表面 8px 圆角；Notification 内边距回到 4px 网格；
  Steps / Alert gap 回归网格；`Wrap.run_spacing` 跟随 `spacing`；
  Table / ListView / Upload / Timeline / Notification / Picker 补 compact 档位。
- 焦点 / 命中：7 个组件焦点环补 1px 边框；Button `text` 变体 hover 用 `fill_secondary`；
  ScrollView 补 disabled 闸门；Scrollbar / Console 命中扩到 ≥24；Tag / Card 键盘可达。
- 其他：PerfOverlay 无样本显示 `--`；Chart 新增 `surface_color`；ModalMask 补安全边距；
  Fullscreen 新增 `content_max_width`。
- 测试：新增 `tests/ui/test_p2_typography.py` 与 `tests/ui/test_p2_state_and_surface.py`
  （合计 500+ 断言），既有期望值按新值同步。

### 设计审计 P1 修复：空态 / 响应式 / 命中区 / 焦点（2026-12-06）

对应 `docs/AUDIT_design_2026-12-06.md` §二 的 7 条 P1；默认视觉不变（除窄宽降级与空态），
无破坏性 API 变化。

- Console：无日志时在内容区居中绘制统一空态（`draw_empty_state`：「暂无日志」+
  「日志输出会显示在这里」），有日志时零额外绘制。
- Chart：新增 `MIN_WIDTH/MIN_HEIGHT` = 280×200；窄 / 矮画布隐藏图例并回收行高，
  图例总宽溢出时逐项省略 `…`（`start_x` 不为负），轴标签按可用宽高抽稀，
  `show_values` 数值标签碰撞抽稀。
- Tabs：标题按实际可用宽度（扣除关闭槽 / 内边距 / 图标）截断 + `…`，不再压到相邻标签；
  宽松宽度仍走估算自然宽快路径。
- Button：全变体命中矩形经 `expand_hit_rect` 扩到 ≥24×24；`text` / `link` 视觉高 18、
  布局不变，solid 命中恒等。
- Select：clear 命中 14→≥24；多选 chip 关闭命中 10→≥24，并钳制在本 chip / 触发器内。
- Cascader / TreeSelect：补 FOCUS_IN/OUT 重绘与统一焦点环（1px 语义色边框 + 2px 10% 外环），
  `paint_bounds` 外扩；error / warning 保留语义色。
- RangePicker：`on_mount` 注册 FocusManager（Tab 可达）+ 焦点环；补 Enter/Space/↑/↓
  打开面板、Esc 关闭；鼠标按下请求焦点。
- 测试：新增 8 个回归文件（Chart 响应式 / Console 空态 / Tabs 溢出 / Button 与 Select
  命中区 / Cascader / TreeSelect / RangePicker 焦点）。
- 文档：GUIDE_design §4.1 / §4.2 现状锚点与建议表、§7 差距表同步；
  `docs/AUDIT_design_2026-12-06.md` 追加 §八 执行记录。

### 与 `ant.design/design.md` 对账：默认值改为 antd 真值

按 `https://ant.design/design.md` 与 antd 发布包源码逐条对账，消除"文档写的是 antd 值、
代码却不是"的漂移。**API 无变化，只有默认外观变化**（逐项旧 → 新见
[MIGRATION_0.21.md §6](docs/MIGRATION_0.21.md)）。

- 动效：`theme.easing_default` 由 fastOutSlowIn `(0.4,0,0.2,1)` → `motionEaseInOut`
  `(0.645,0.045,0.355,1)`。
- 圆角：Input / Select 触发器 4 → 6（控件档）；Alert 4 → 8（表面档）。
- 内边距：Button `padding_x` 12 → 15（SM 8 → 7 / LG 16 → 15）；Input / Select 触发器
  12 → 11；Tag `padding_x` 12 → 7 且字号 14 → 12（随 `fontSizeSM`，不再随 size 档）；
  Card `padding` / `header_padding` 16 → 24、`actions_padding` 8 → 12；
  Table 单元格 / 表头 / 汇总内边距 12 → 16。
- Modal 内边距拆为 `padding_v` 20 / `padding_h` 24（对齐 `contentPadding: 20px 24px`）；
  `components={"Modal": {"padding": ...}}` 保留为 `padding_v` 的**兼容别名**。
- 测试：同步 22 个文件的期望值。

### 修复：动效档位不确定与 reduced 下的加载指示器

`demo_loading` 第 5 节点击切换加载后指示器不转，成因是两处叠加：

- **档位解析不确定**：系统「减少动态效果」偏好是惰性读取的，platform system 初始化前读到
  `False`（full）、之后读到 `True`（reduced），于是挂载早的 loading 按 full 注册了循环、
  点击后才启动的那个按 reduced 拒绝注册——同一窗口内「其它在转、这一个不转」。
  `Window.open()` 现在在挂载组件树之前调用 `refresh_system_motion_preference()` 固化偏好，
  保证整棵树看到同一档位。
- **降级不回滚**：full → reduced / off 时已注册的循环没有收尾，新旧状态并存。新增
  `_LoadingBase.stop()` 并纳入 `AnimationManager.finish_all()` 契约，降级时立即注销帧循环
  并重绘一次。
- **状态型循环不再被 reduced 抑制**：新增 `should_animate_status()`。装饰动效仍判
  `should_animate()`（reduced 即停）；loading 三件套 / Progress indeterminate /
  Skeleton 扫光只在 `off` 停——停转会让用户分不清「加载中」与「卡死」。基线依据：
  antd v6 的 `genNoMotionStyle` 只接入 Button / Switch / Checkbox，Flutter 的
  `AnimationBehavior.preserve` 是重复动画默认值。
- 测试：新增 `tests/ui/test_motion_tier_determinism.py`；`test_loading_reduced` /
  `test_progress_reduced` 按新分档语义更新。

### 焦点环改为外侧描边 + 全局 focus-visible 输入模态

- 统一焦点环不再往主体内部填充：路径外扩 `spread/2`、`border_width=spread`，色带只落在
  表面外侧，选中底色不再被 10% primary 二次叠色（Menu / Tree / Transfer / Console /
  Button 等）。
- `FocusManager` 新增 keyboard / pointer 输入模态（`Window` 事件路由在鼠标按下 / 键盘输入
  时记录）；`FocusableMixin` 与直接调用方统一按模态决定是否绘制焦点环，Menu 删除局部
  `_pointer_focus`。
- Table / DatePicker 焦点环内缩到单元格内缘，避免被 clip 裁切或压到相邻格。
- 测试：新增 `tests/ui/_focus_ring_helpers.py` 与 FocusManager 模态单测，迁移 15 个焦点环
  测试文件的断言。

### 修复：ListView 行 hover 误染整页（2026-12-05）

- `ListView.hoverable` 默认 `True` → `None`（跟随行模式），新增 `effective_hoverable`：
  只有显式 `size` / `row_height`（行模式）或显式 `hoverable=True` 时才绘制
  `fill_secondary` 行 hover。修复前 `ListView(padding=..., child=page)` 这种「页面
  滚动容器」用法下，唯一的 `child` 被当成一行，鼠标移入即把整页刷成 `Color(0,0,0,15)`
  叠白底的浅灰——`demo_chart` 等几乎全部演示都有此现象（与 F-PRIM-10「opt-in、
  自由布局不受影响」的契约不符）。
- 未启用 hover 时不再记录 `_hover_pos`、不再 `request_repaint()`：鼠标在页面上移动
  不再触发所在视觉组整层重绘（DComp 分层渲染下的无谓全层刷新）。
- 退出行模式 / 关闭 `hoverable` / disabled 时清空悬停残留（`_sync_hover_state`），
  避免下次开启后旧坐标复活。
- 测试：`tests/ui/layouts/test_list_grid_residuals.py` 新增 4 例（自由布局不高亮 /
  显式 `hoverable=True` 仍高亮 / `None` 跟随行模式 / 退出行模式清残留）。
- 文档：GUIDE_design §4.9 明确行视觉（行高 / 分割线 / hover）属于行模式；
  CHECKLIST §2 新增陷阱、§4 登记本次回归。

### ComponentToken Phase 3（全量铺开与治理，2026-12-05）

对应 `docs/PLAN_component_token_system.md` Phase 3；默认视觉不变（零视觉迁移），
无破坏性 API 变化。

#### 3.1 剩余组件迁移（全组件覆盖）

- `TOKEN_META` 覆盖**全部** metrics / 颜色 schema 组件：新增
  `_fill_missing_meta()` 自动补缺（`*_font_size` → font、`*_weight` → internal
  size、其余 → size），新增 schema key 不需要两处维护。
  `COMPONENT_METRICS_PENDING` 清空：`Svg` / `Spin` / `SimpleLoading` /
  `DotLoading` / `ModalMask` 补真实 schema（`svg` / `spin` / `simple_loading` /
  `dot_loading` / `modal_mask`）；`Spin` 不再别名到 `Loading`。
- 26 个组件补齐组件级颜色 / 尺寸 / 字号 token 并改为读 `resolve_component_tokens()`：
  Checkbox / Radio / Switch / Slider / Rate / Progress / Segmented / Avatar /
  Badge / Collapse / Divider / Carousel / Empty / Icon / Scrollbar / Skeleton /
  Breadcrumb / Dropdown / Tooltip / Popover / Splitter / Svg / Spin /
  SimpleLoading / DotLoading / ModalMask。逐组件 key 表见 GUIDE §6.4.3。
- 直读 Alias 预算（棘轮）：Phase 3 迁移文件剩余直读只限共享语义
  （派生字号 / 焦点环 / 圆角几何），由 `test_direct_alias_reads_within_budget`
  锁定，新增直读会失败。

#### 3.2 raw style 语义色

- 新增 `ui/_color.py::resolve_style_color()`：`TableColumn.cell_style` /
  `Table.row_classes` / `RowSeriesNumber.style` / `header_style` 的颜色字段
  接受颜色字面量或**主题 token 名**（`"primary"` / `"text_secondary"` /
  `"warning_bg"` …），绘制期解析、跟随主题；非法 token 记 warning 并回退默认色，
  不再中断整帧绘制。Descriptions 的 `label_style` / `content_style` 继续经
  `Text` 的语义名通道。

#### 3.3 antd parity（锁定 6.6.8）

- 新增 `tests/theme/antd_component_token_map.py`：21 个组件 / 183 个代表
  antd 组件 token → 本仓 key 的映射与分类（covered / renamed / derived /
  partial / missing / n/a）；新增
  `tests/theme/test_antd_component_token_map.py` 做结构与覆盖率校验
  （整体可覆盖 128/183 ≈ 70%，下限 60%）。
- **版本锁定**：token 名称与默认值锁 antd **6.6.8**（与
  `antd_reference_data.ANTD_VERSION` 一致）；视觉规范仍以 GUIDE_design
  （6.7.2）为准。分工见 GUIDE §6.4.4。

#### 3.4 文档 / 3.6 门禁

- AGENTS §6 补充 ComponentToken 全覆盖 / raw style / antd parity 契约；
  GUIDE §6.4.3 / §6.4.4 增加 Phase 3 逐组件 token 表与 parity 量化；
  README 主题章节补充全组件覆盖示例。
- 质量门禁：ruff 0 / mypy 0 / pytest 全绿。另做一次性新旧树绘制调用差分
  （22 组件 × light / dark / compact，0 差异），确认默认视觉零迁移。

### ComponentToken Phase 1–2（基础层与高价值组件，2026-12-05）

对应 `docs/PLAN_component_token_system.md` Phase 1 / Phase 2；默认视觉不变。

- Phase 1：新增 `ui/_token_meta.py`（`TokenMeta` / `TOKEN_META`，试点全量登记 + public
  标注）；`_build(theme)` 补齐试点圆角 / 字号派生，`prepare_component_colors()` 派生静态
  颜色；拆出 `build_component_tokens()` / `apply_component_overrides()`，新增
  `resolve_component_tokens()` 与 5 个 token 访问器；Button / Input / Card / Table / Select
  改为读组件 token（默认值零视觉迁移）；Table 的 ComponentToken 按主题 identity 缓存
  （支持 `ThemeScope`）。
- Phase 2：新增 `line_width` / `line_width_bold` / `font_weight_*` 全局 token，替换
  1 / 2 / 400 / 600 / 700 字面量；扩展 16 个组件颜色 schema（Menu / Tabs / Modal / Drawer /
  Message / Notification / Steps / Timeline / Pagination / Tree / Upload / Transfer /
  Chart / Image / PreviewGroup / Fullscreen），Table 补字号 / 圆角 / 行高 token；
  Form / FormItem / FormList / Image / PreviewGroup / Fullscreen 补 metrics schema
  （移出 `COMPONENT_METRICS_PENDING`）；`resolve_component_tokens()` 按主题 identity 缓存。
- 规划调整：实例级 `tokens=`（`TokenRef` / typed `Style`）移出 Phase 3，单实例差异仍用
  typed 参数；原 Phase 4 顺延为 Phase 3。
- 测试：新增 `tests/theme/test_component_tokens_phase1.py`（103 例）与
  `tests/theme/test_component_tokens_phase2.py` 回归矩阵。

### ComponentToken Phase 0（正确性收口，2026-12-05）

- `SeedTokens(components=...)` 校验改为按**组件实际消费的 schema 并集**
  （`COMPONENT_METRICS_SCHEMAS`）：Button 现在可覆盖 `loading_gap` /
  `loading_icon_size`；Segmented / TreeSelect / Console / Skeleton 的
  `control_metrics()` 改传自己的 `component=`，组件级覆盖不再落空。
- 没有独立 schema 的公开组件名给出明确替代入口：7 个别名
  （`RangePicker` → `DatePicker`、`CheckboxGroup` → `Checkbox`、`Spin` →
  `Loading` 等，`COMPONENT_METRICS_ALIASES`）与 10 个待补 schema 的名字
  （`Form` / `Image` 等，`COMPONENT_METRICS_PENDING`，Phase 2.4 补 schema）；
  `InputNumber` 的控件 key 会提示改 `components={"Input": {...}}`。
- `Notification.padding_right` 废弃为 `group_right` 的别名（组件从未读取该 key）；
  schema 与默认值删除该死 key，旧配置仍可用，规范 key 同时出现时优先。
- 修复构造期快照：Button 的 icon/loading 间距与图标尺寸、Calendar 面板几何、
  TimePanel 的 item/column/viewport/font 改为逐轮读 metrics，存活实例在
  主题 / compact / 组件覆盖切换后刷新；TimePanel 显式构造参数继续优先。
- 测试：新增 `tests/theme/test_component_override_consistency.py`；
  `test_metrics_component_overrides_all_keys.py` 现在覆盖全部 schema（含
  `button`）；`test_token_discipline.py` 新增 `control_metrics` 必须传
  `component=` 的源码守卫。文档：GUIDE §6.4 组件覆盖名 / 别名对照表。

### 实例颜色与子树主题（P0 / P1，2026-12-04）

#### P0 颜色输入统一（ColorLike）

- 新增 `ui/_color.py`：`ColorLike` / `coerce_color` / `coerce_color_list` /
  `is_color_literal`，颜色参数在**赋值时**归一化为 `Color`，非法值立即
  `ValueError`，不再把字符串留到绘制期。
- `reactive_attr` 新增 `coerce=` 参数与 `color_attr()` 工厂；所有颜色属性
  （Badge / Divider / Progress / Svg / Image / Chart / Table / Checkbox /
  Radio / Rate / Slider / Switch / Select / Tabs / Alert / Tooltip / Spin /
  ModalMask / Fullscreen / Console / Container / Background / Border / Shadow /
  Disabled 等）统一经该入口，支持 `Color` / `#RGB` / `#RRGGBB` /
  `#RRGGBBAA` / `rgb()` / `rgba()` / RGB(A) 元组。
- 手写颜色 setter（Button / Tag / Text / TimelineItem / Avatar / Icon /
  Alert / Select / Tooltip / ConsoleLine）补 `rgb()` 字面量与响应式支持；
  `effective_xxx` 统一返回 `Color`。
- 测试：`tests/ui/test_color_inputs.py`（覆盖 40+ 颜色参数与 Signal 绑定），
  更新 `tests/ui/test_color_params.py` 的字符串契约。

#### P1 子树主题 ThemeScope

- 新增 `ThemeScope(theme=Theme | 注册名, child=builder)`（控制流组件，
  布局透传）；子树内挂载 / 布局 / 绘制 / 事件回调读
  `theme_manager.current_theme` 得到作用域主题，全局与其它子树不变。
- `theme/manager.py` 新增 `theme_scope()` 作用域栈与 `ThemeManager.get()`；
  `Component` 在挂载时沿 `logical_parent` 解析 `_resolved_theme`，绘制 /
  事件分发 / 主题变更通知按作用域恢复；浮层子树继承声明处主题。
- `ui/_metrics.py` 度量缓存改为按主题 identity 分槽，避免全局 / 作用域主题
  同帧交替时反复重建。
- 测试：`tests/theme/test_theme_scope.py`（渲染 / 布局 / 挂载 / 事件 /
  嵌套 / 全局切换 / 动态子组件 / 浮层继承 / 注册名 / 非法主题）。
- 文档：README「实例级颜色」「子树主题」、GUIDE §6.8、AGENTS §6。

### 视觉审计修复（2026-12-01 起）

> 依据 [`docs/AUDIT_design_2026-11-30.md`](docs/AUDIT_design_2026-11-30.md) §10 批次与 §12.4 DoD
> 逐步落地。批次顺序：**P0 空态 → P1-A 字重/焦点/命中/浮层阴影 → P1-B disabled/键盘/错误双通道 → P2 一致性**。
> 视觉变化项（§12.3 ①–⑨）已于 2026-12-01 经用户确认，按审计推荐口径执行
> （700→600、焦点 P1、命中严格 ≥24、浮层统一阴影、Drawer 圆角 8、disabled 保色降透明度、
> compact 按 antd size map、表面圆角 8）。

#### P0 空 / 加载 / 错误三态（2026-12-01）

- 新增 `ui/_empty_state.py` 共享三态基础设施（唯一实现）：`create_empty_view`（`Empty` 统一构造，
  支持 description / details / extra）、`create_loading_view`（`Spin` 居中、保持尺寸）、
  `create_error_view`（`Alert` + 可选重试）、`draw_empty_state`（自绘面板用绘制式空态，
  与 `Empty` 同字阶 / 色板 / 图标度量）。
- **Chart**（F-CHART-01）：新增 `empty` / `show_empty` / `loading` / `error` / `on_retry`
  参数与 property；空数据显示「暂无数据 + 配置数据后显示」、加载显示 Spin、错误显示
  Alert + 重试；状态视图为子组件（保留 title/subtitle、跳过 plot/legend、阻断 hover），
  优先级 loading > error > empty。
- **Table**（F-TB-01/02/03）：`empty_tip` 默认文案「暂无数据」（对齐 antd emptyText），
  dict 支持 `text` / `icon` / `details`；新增 `show_empty` / `loading` / `error` / `on_retry`；
  loading 在 body 叠 Spin 并阻断行交互，error 用容器底色遮住陈旧行并显示 Alert + 重试。
- **Transfer**（F-TR-01）：新增 `empty_tip`（str / dict：text/details/icon）与 `show_empty`，
  两侧空列表在列表区居中显示统一空态（不覆盖表头 / 边框）。
- **Select / TreeSelect**（F-SEL-01）：Select 新增 `empty` / `show_empty`，无选项时下拉显示
  「暂无数据」且面板高度按空态令牌推导（不再 0 高）；TreeSelect 新增 `empty` 并透传 Tree，
  空树面板高度 ≥120（不再 8px）；搜索无匹配仍保留「无匹配结果」单行。
- 示例：`examples/display/demo_empty_state.py` 扩展为「ListView / Tree / 数据组件三态」演示
  （Chart 三态+重试、Table 三态、Transfer 双面板空态、Select/TreeSelect 空下拉）。
- 测试：新增 8 个测试文件 / 90+ 用例（`tests/ui/test_empty_state_infra.py`、
  `tests/ui/chart/test_chart_state.py`、`tests/ui/display/test_table_state.py`、
  `tests/ui/form/test_{select,tree_select,transfer}_state*.py` 等），全量 9300+ 全绿。

#### P1-A 字重 / 浮层阴影 / 表面圆角 / 焦点·命中基础设施（2026-12-01）

- **字重体系**（审计 §4.2）：`Text.strong` 语义改为 **600**（内部强调），新增
  `Text.bold`（用户显式 700，优先于 strong）；Avatar / Badge / Progress / Tabs /
  Steps / Pagination / Divider / Chart / Table / Drawer / Notification 内部强调统一
  700/500 → 600，Console 用户显式 `line.bold` 保留 700。新增
  `tests/test_design_token_scan.py` 扫描固化（内部 700/500 白名单、禁止
  `Color.from_rgb*` 与渲染期 `#RRGGBB`）。
- **浮层阴影成组 + 表面圆角 8**（审计 §4.5；§12.3 决策 ⑤⑥⑨）：
  `feedback/_shadow.py` 新增 `paint_shadow_group` / `shadow_group_bounds`（light /
  medium / secondary 同档成组、8 层、位图缓存 + headless 回退）；Modal / Drawer /
  Popover / Popconfirm / Tooltip / PerfOverlay / Menu / Dropdown / ContextMenu /
  Cascader / Select / TreeSelect / Picker 面板统一 secondary 软阴影 + 表面圆角
  `border_radius_lg`，移除假阴影与仅表达抬升的 1px 描边；Drawer 圆角 0 → 8；
  Card hover 阴影由 medium 实心矩形改为 light 成组软阴影，Card 表面圆角 6 → 8。
- **焦点环基础设施**（审计 §4.3）：新增 `ui/_focus_ring.py`——统一规格
  「2px 10% primary 扩散外环 + 可选 1px primary 边框」（等价 antd controlOutline /
  Input activeShadow），提供 `paint_focus_ring` / `focus_ring_bounds`（paint_bounds
  外扩、不扩大命中）/ `FocusableMixin` / `register_focusable`。
- **命中区基础设施**（审计 §4.4）：新增 `ui/_hit_area.py`——视觉矩形与命中矩形分离，
  `expand_hit_rect` 以中心为基准外扩到 ≥24×24、`contains_hit` 负坐标守卫。
- 测试：新增 `test_overlay_shadow.py` / `test_card_shadow.py` / `test_font_weight.py` /
  `test_focus_ring_hit_area.py`，并更新受视觉语言变化影响的既有断言（主题/阴影/字重）。
- 说明：焦点环与命中外扩的**逐组件接入**（Button/Tag/表单控件/导航/浮层关闭件等）
  与键盘协议留待后续批次。

#### P1-A 逐组件焦点 / 键盘 / 命中接入（2026-12-01，第二批）

- **焦点基础设施修复**：`FocusableMixin` 的 FOCUS_IN/OUT 订阅改为目标阶段
  （F-FOCUS-01：FocusManager 以 AT_TARGET 派发，捕获阶段永不触发）；新增
  `dispatch_click()`（键盘激活等价点击，回调仍收原生 Event）；新增焦点环
  `paint_focus_ring` / `focus_ring_bounds` / `register_focusable` 统一出口。
- **Button**（参考接入）：可聚焦 + 焦点环；Enter/Space 等价点击。
- **展示/反馈**：Tag（closable/checkable 焦点+Enter/Space+关闭件 10→24 命中）、
  Icon（clickable 焦点/键盘/hover-active/disabled/命中 16→24、死 `_pressed` 复活）、
  Alert/Message/Notification 关闭件（14–20→24 命中 + 焦点 + Enter/Space）、
  Modal/Drawer/PerfOverlay 关闭件（14/16/20→24 命中 + 焦点 + hover + 键盘）。
- **导航/树/表格**：Tabs（方向键 roving focus + Enter/Space + 关闭件 12→24）、
  Pagination（方向键/PageUp/PageDown/Enter）、Steps（方向键/Home/End）、
  Breadcrumb（链接可聚焦 + Enter + hover 主色 + 命中高 14→24）、
  Menu（水平条/inline 键盘可达 + 焦点环）、Tree（↑↓/←→/Enter/Space + 焦点行 +
  箭头/勾选 20→24）、Table（焦点格改统一焦点环，去掉 2px 实心色块；on_mount 注册）、
  Console（焦点注册死代码修复 + 焦点环）。
- **选择控件（部分）**：Checkbox / Radio / Switch / Slider 焦点环 + 键盘
  （Space 切换、←/→ 调值）+ 命中 16–22→24；Checkbox/Radio/Switch/Slider 的
  paint_bounds 纳入焦点环外扩。
- 测试：新增 10 个测试文件 180+ 用例；更新受焦点/命中/字重变化影响的既有断言
  （modal 焦点陷阱允许弹层内部新增焦点停靠点、Slider paint_bounds 含焦点环外扩）。

#### P1-A 逐组件焦点 / 键盘 / 命中接入（2026-12-01，第三批：表单与剩余展示件）

- **选择控件补齐**：Rate（焦点环 + ←/→ 步进 + 16/20→24 命中 + paint_bounds union）、
  Segmented（FocusableMixin + 焦点环 + 方向键/Enter·Space 选中）。
- **选择器焦点**：Select 触发器注册 FocusManager（F-SEL-03）+ 聚焦/展开绘制统一焦点环
  （F-SEL-02）+ 点击请求焦点；Picker 家族焦点环去重（F-PK-01：删除
  `_picker_base._render_focus_ring`，保留 Input activeShadow 单点绘制）。
- **输入件命中**：Input clear/eye（14→24）、InputNumber stepper（22×15→24）、
  RangePicker 清空（14/18→24）——视觉/布局不变，相邻按钮外扩区按视觉中心归属；
  disabled/read_only 时子按钮不响应（F-IN-02）。
- **Cascader / TreeSelect**：清空件 12→24 命中（组件层显式化 + 0 尺寸守卫）。
- **Transfer**：FocusableMixin + 行级 roving focus + 焦点环；↑↓/←→ 移动、Space 切换勾选、
  穿梭按钮触发 on_change；disabled 只禁交互（清 hover / 光标复位 / 保语义色）。
- **Upload**：删除件 16→24 命中（release 才删除）+ hover/按下态 + 焦点环 +
  ←/→ 移动焦点 + Enter/Space 删除 + 注册随文件列表增删同步。
- **Carousel**：圆点 10→24 命中 + 可聚焦 + ←/→ 移动焦点 + Enter/Space 切换 + 焦点环；
  箭头/圆点交互区用 hit-testing 命中自身（轮播项 Text 会 stop_propagation）。
- **Collapse**：表头可聚焦 + ↑↓ 移动 + Enter/Space 展开/收起 + 焦点环（F-DB-01）。
- 说明：Image 预览控制件的焦点接入（依赖真实文件/预览浮层）留待后续；Modal/Drawer
  的 ESC 与初始焦点归还属 P1-B 键盘协议批次。

#### P1-B disabled 闸门 / 键盘协议 / 错误双通道（2026-12-01）

- **disabled 只禁交互、不灰化语义色**（AGENTS §6，审计 §4.9 disabled 清单）：
  - Chart：`disabled` 时禁用 hover/tooltip/命中，清理残留 hover 状态与光标；静态图颜色不变。
  - Console：禁用文本选择 / Ctrl+C 复制 / 复制动作 / 右键菜单 / 双击三击选择，选区清理与光标复位；日志语义色不变。
  - Scrollbar / Splitter：禁用拖拽、轨道点击、滚轮与 on_resize 触发，光标复位，视觉不变。
  - ListView / GridView：禁用滚轮与滚动条交互（程序化 ScrollController 不受影响）。
  - Segmented：补禁用视觉（轨道 `fill_quaternary`、未选中 `text_disabled`，选中语义色保留可辨）。
  - Effects.Disabled：遮罩默认改 `bg_mask` 语义 token（修暗色提亮）、圆角继承子组件/主题圆角（F-PR-06）。
- **校验态双通道**（F-IN-04 / F-SEL-06）：Input / Select 的 `status=error/warning`
  除语义色边框外，新增右侧状态图标（error 圆环 + 感叹号、warning 三角环 + 感叹号，
  仅读 `theme.error` / `theme.warning`）；Input 用既有右侧槽位、textarea 绘制期叠加，
  Select 槽位为 0 宽不激活，**控件布局尺寸不变**（测试锁定）；disabled + error 仍保留语义色。
- **浮层键盘与焦点协议**（F-FB-06 / F-FB-07 / F-INFRA-02 / F-INFRA-03）：
  - `OverlayHost.sync_focus_trap()` 公共协议：barrier + focus_trap 条目打开时记录并移入
    焦点（无可聚焦件时延迟到子组件挂载后），关闭/release/dispose 归还打开前焦点；
    嵌套 modal 逐层记录/归还；Tab 不逃逸。
  - Modal：打开自动进入焦点、关闭动画收尾归还、内联/服务/声明式 open 路径全覆盖。
  - Drawer：新增 `keyboard=True` 参数；ESC 统一走 `_request_close`（受控由回调更新 open），
    焦点进入/归还同 Modal。
  - Picker 面板键盘导航（F-PK-02）：↑↓←→ 移动、Enter 选中并关闭、ESC 关闭并归还触发器
    焦点；DatePicker 跨月导航 + 焦点格焦点环；TimePicker 时间列导航；键入态方向键仍归输入框。
  - Fullscreen（F-LO-13/14）：右上角可见退出按钮（命中 ≥24、焦点环、点击/Enter/Space 退出，
    仅激活时显示）；打开焦点进入、退场收尾归还（复用 `sync_focus_trap`）。
  - Image 预览（F-DB-07）：打开焦点进入首个控制件、关闭/ESC 归还，多图 ←/→ 切换，
    控制件键盘可达。
- 测试：新增 8 个测试文件 150+ 用例；按新协议最小更新既有断言（barrier 打开后焦点在浮层内、
  Tab 遍历前显式清空），保留原断言强度。
- 已知后续项：Picker 面板（popover 非 barrier 层）Tab 未做焦点作用域（需 window/宿主级
  非 barrier trap，属 P2 基础设施）；Chart error 重试按钮不随 Chart.disabled；Table
  disabled 时 hover 高亮未收口（P2）。

#### P2 一致性 / compact / 动效收口（2026-12-01，收尾批次）

- **动效 token 收口**（F-PRIM-11 / F-PRIM-14 / F-PK-04）：
  `AnimatedProps` 构造期 `0.3 + EaseOutCurve` 快照改为启动期 `motion_duration("slow")` /
  `motion_curve("default")` 解析（reduced/off 直接落终值、零注册）；
  Scrollbar 淡出 0.6s Linear → `motion_duration("slow")` + `motion_curve("leave")` 并判 reduced；
  TimePanel 0.15s → `fast` 档 + reduced 降级；Collapse 时长/曲线改启动期 token 解析；
  `_wave.py` 确认已走 `duration_slower` + antd 0.4s 例外注释。新增动效纪律扫描测试。
- **compact 覆盖矩阵 + 4px 网格**（F-GT-06 / F-GT-08 / F-CON-05 / F-GT-12）：
  `console`（padding_x 6→8、`line_height` 走 `line_height_sm`=20、compact padding 4 /
  line_height 18 / line_spacing 0）、`perf_overlay`（padding 10→12、compact 宽 200 / header 16 /
  row 14 / chart 36）、`grid_view`（spacing 10→12、compact 8）、`icon`（默认随
  `font_size_base + 2`、compact 14、显式 size 优先）、`empty`（compact icon 40）；
  新增 schema 键同步 `_SCHEMA_KEYS` / `COMPONENT_METRICS_SCHEMA`。
- **Effects.Shadow 同档成组**（F-GT-05）：新增 `shadow="light"|"medium"|"secondary"` 语义参数，
  颜色/offset/blur 按同一档 token 解析，删除跨档拼装；自定义项文档化为高级覆盖。
- **Loading 遮罩不覆盖主题**（F-GT-11 / F-LO-02）：`Spin` / `SimpleLoading` / `DotLoading`
  的 `overlay_opacity` 默认 `None` = 使用 `bg_mask` 自带 alpha，显式 0–1 才覆盖。
- **Chart 数字与长文本**（F-CHART-15/17/18）：新增 `precision` / `unit`，数值/轴刻度/tooltip
  统一 `_format_number()`（千分位、自动精度、None/NaN → `-`）；轴标签宽度改用 CJK 感知
  `estimate_text_width`；hover 提亮改用 `X_hover` / `make_variants().hover` 色板档。
- **Table 一致性**（F-TB-07/16）：disabled 清理并跳过 hover 高亮；普通文本列空值绘制 `-`
  （`text_tertiary`，自定义 render / 非文本列不注入）。
- **Divider 长标题溢出**（F-DA-26）：按可用宽度截断 + 省略号，不再画出组件矩形。
- **演示冒烟**：新增 `examples/core/demo_focus_ring.py`（焦点环 / 键盘激活 / Modal 初始焦点
  与 ESC 归还），已登记 `demo_manifest.WINDOW_DEMOS`。
- **文档**：AGENTS §13.2/§13.3 增补 `OverlayHost.sync_focus_trap()` 与焦点归属契约
  （最后校验日期更新为 2026-12-01）。
- 测试：新增 7 个测试文件 80+ 用例；Console/GridView/AnimatedProps 等冲突断言按新值最小更新。

#### P2 收尾（2026-12-01，遗留项清理批次）

- **Chart 圆角**：背景作为「表面」改用 `border_radius_lg`（4→8）；图例色块圆角独立为
  `legend_swatch_radius`（`bar_radius=0` 时不再变方）。
- **Effects 圆角**（F-PRIM-05/06）：Background / Border 的 `radius` 默认 `None` → 主题
  `border_radius` 统一出口 `effective_radius`（显式 0 仍直角）；Shadow 新增 `radius`
  参数（圆角分层近似，`None` 保持旧绘制）。
- **Console**（F-CON-06/07/11）：复制成功轻提示 `window.message.success("已复制")`
  （`show_copy_feedback` 可关、同 key 复用）；新增 `mono=True` 等宽字体（主题
  `font_family_mono`，缺省 `Consolas` 兜底；`bg_code` 终端底）；内部滚动条命中
  视觉 8px → 外扩 ≥12（拖动/轨道点击/hover，视觉布局不变）。
- **Table**（F-TB-15/17）：多列排序序号 10px → `font_size_sm`(12)；展开三角命中
  14 → ≥24（视觉不变，disabled 不响应；首列水平滚出时保留原裁剪带）。
- **Pagination**（F-NAV-23/24/28）：`total=0` 且无附属内容时不渲染（页码/箭头/焦点
  全部不存在）；small 档字号 10→12；禁用箭头改 `text_disabled`；组件 disabled 时
  活跃页码保留 `primary` 语义色。
- **Steps**（F-NAV-27）：可点击步骤 hover 补 `primary` 反馈（无回调/disabled 不显示）。
- **4px 网格**（F-TB-18）：Table `tree_indent` 15→16、`expand_arrow_gap` 6→8。
- **文档**：`GUIDE_overlay.md`「事件与焦点」补焦点归属协议与 ModalMask 职责边界；
  `GUIDE_design.md` §7 对应行更新为 ✅。
- 测试：新增 6 个测试文件 100+ 用例；按新值最小更新既有断言（Pagination small 字号、
  Table 树缩进/箭头间距、Chart 背景圆角）。

#### P2 残余项（2026-12-01，收尾第二批）

- **Picker 面板 Tab 焦点作用域**（关联 F-INFRA-03 / F-PK-02）：`OverlayHost` 新增
  `set_focus_scope / clear_focus_scope / focus_scope_root / is_in_focus_scope` 非 barrier
  焦点作用域协议；`Window` Tab 遍历在作用域存在时只遍历该条目子树（作用域内无可聚焦件
  时 no-op、不逃逸）。Picker 面板打开即注册作用域、关闭/ESC/选中/外点关闭即清理并恢复
  页面顺序；barrier trap 优先（modal 叠在面板上时按 modal 陷阱）。
- **Chart compact 度量表**（F-GT-06 残余）：标题/副标题/图例/轴位置/间距在 compact 下
  收缩（小数按 4px 网格），圆角键随主题 Alias；非 compact 基线不变。
- **Scrollbar 圆角统一**（F-PRIM-12）：新增 `Scrollbar.radius = size/2` 唯一出口，
  轨道与滑块同源胶囊圆角，视觉尺寸不变。
- **Table 字号与几何 token 化**（F-TB-15 残余 / F-TB-17 副项）：进度百分比字号
  10→12 且条高独立为 `progress_bar_height`（视觉不变）；展开三角与排序指示器
  手绘字面量迁入 `table_metrics()`（`expand_caret_*` / `sort_indicator_*` 10 个键），
  渲染与命中同源、默认视觉零变化。
- **Effects 使用边界文档**（F-PRIM-16）：`Border` / `Shadow` 模块 docstring 补
  「边框 vs 阴影」与「透明度可访问性」边界（阴影只表达抬升、不作状态通道）。
- 测试：新增 4 个测试文件 50+ 用例（含 Tab 作用域、modal 优先级、metrics 快照）。

#### 用户确认的视觉/行为修复（2026-12-02）

> 决策来源：用户在 2026-12-02 明确确认执行以下 4 项（CHANGELOG/提交信息留痕）。

- **Chart 分类色与语义色分离**：新增 `_component_tokens.chart_colors(theme)`——由
  `theme.primary` 的 HSV 色相 +36° 旋转派生 10 个分类色（首档即 primary，保持 S/V；
  与 `error/success/warning` 语义 token 防撞微调）；Chart 默认系列/饼图切片改用它，
  语义色不再充当分类色。显式 `colors=` / dataset `color` / `slice_color` 覆盖不变。
- **Chart 暗色表面跟随**：新增 `Chart._surface_color()`（显式 `background_color` 优先，
  否则主题 `bg_layout`），替换折线/雷达数据点内芯与环形图中心的 `bg_container`，
  暗色主题下挖空区域与所在表面一致。
- **Steps 点击闸门**：无 `on_change` 时步骤不可点击（不切换、不聚焦、光标保持箭头、
  无 hover 反馈）；有回调且未禁用时行为不变；`next/prev/reset/current=` 程序化 API 不变。
- **Container 表面角色**：`border_radius` 默认 `0` → `None`（None 取
  `theme.border_radius`，显式 0 仍直角，统一 `effective_border_radius` 出口）；新增
  `shadow="light"|"medium"|"secondary"` 可选阴影（`paint_shadow_group` 成组绘制，
  `paint_bounds` 并入 shadow bounds），默认不画阴影。
- **ListView 行视觉**（F-PRIM-10，opt-in）：新增 `size` / `row_height` / `row_mode` /
  `divided` / `hoverable`；行高 32/40/48（读 table metrics）、相邻行 1px
  `border_secondary` 分割线、行 hover `fill_secondary`（disabled 不显示）；自由布局
  路径不受影响，滚动/命中/虚拟滚动语义不变。
- **GridView 布局能力**（F-PRIM-08）：新增 `gutter`（默认 `spacing_md`=16，显式
  gutter > 显式 spacing > 主题）、`cell_padding`、`min_cell_width`（默认
  3×height_large=120）；未显式 `columns` 时按宽度自动减列（窄宽不溢出），显式
  `columns` 不调整。
- **Scrollbar / Splitter compact 档**（F-PRIM-15）：compact 下 scrollbar 8→6 /
  min_thumb 20→16，splitter bar 6→4 / handle 20→16 / icon 8→6 / button 20→16。
- **Path 圆角钳制**：D2D 与 headless `add_rect` 在 `radius > min(w,h)/2` 时钳到短边
  一半，消除小组件大圆角的弧段翻转/自交；合法半径视觉零变化。
- 测试：新增 6 个测试文件 80+ 用例；既有断言按新语义最小更新（Steps 点击、Container
  半径、ListView/GridView 几何）。

#### 收尾细节（2026-12-02）

- **Steps 键盘一致性**：与点击闸门一致——无 `on_change` 时方向键/Enter/Home/End 只移动
  焦点环、不切换 `current`（显示型 Steps 键盘导航不改状态）；有回调且未禁用时行为不变。
- **Container alignment setter**：补相等守卫（重复赋同值不触发重排，F-PRIM-20）。
- **文档**：Chart `background_color` docstring 与实现对齐（None = 无背景，
  Color = 圆角表面/挖空表面色）；`Path.add_rect` 接口文档注明后端圆角钳制契约；
  AGENTS §13.2 增补 `set_focus_scope` 焦点作用域 API 与 §13.3 焦点归属补充。

#### P2/P3 残余（2026-12-02，第三批：Table / 展示组件 / Console / 导航 / Chart 可访问性）

- **Table**（F-TB-11/12/13/14/16）：汇总行/进度轨道改 `fill_secondary`、图片占位
  `bg_container`；新增 `background_color` + `border_radius`（圆角表面，默认不绘制）；
  条件格式默认色改 primary（data_bar=primary、color_scale=primary 色板两端，语义色仅显式配置）；
  冻结列 Tooltip 锚点与绘制同源（并修正右冻结列命中优先级 F-TB-22）；空态补「说明 + 下一步 +
  extra」并裁剪到可视矩形。
- **展示组件**（F-DA-20/21/22/23/24/25/27/29）：Card loading 改 Skeleton 占位（尺寸不变、
  内容不可交互）；Progress `font_size` 重排 + indeterminate `stop()` 兜底；Badge 状态文案通道、
  自定义色对比度、processing 动效 token、几何/描边环 token；Avatar 字号按尺寸缩放 +
  无图占位；Empty 默认图形改可主题染色矢量插画；Tag/Card 手型光标与 disabled 视觉。
- **Console / Shortcuts**（F-CON-08/10、F-INFRA-04）：Console 表面圆角确认走
  `border_radius_lg`（补回归）；新增「跳到最新」按钮（上滚暂停时显示，≥24 命中、焦点环、
  Enter/Space，点击回底并恢复自动滚动）；Shortcuts 新增 `conflicts()` 诊断 API 与注册期
  `logger.warning` 冲突列表。
- **导航**（F-NAV-20/21/22/25/26）：Steps 两位数不裁剪、图标槽入 metrics、圆点 28→32、
  finished/active/waiting 三态视觉区分；Breadcrumb 链接/分隔符 token、行高 token、
  长路径折叠 `...` 可展开、命中 ≥24；Tabs disabled 光标 ARROW、card 未选中 `fill_tertiary`、
  line 模式去除条带；pagination/steps/breadcrumb/dropdown 补 compact 档。
- **Chart 可访问性**（F-CHART-18）：新增 `series_symbols=True`——折线/雷达/散点按系列使用
  circle/square/triangle/diamond 形状标记（单系列视觉不变），图例色块形状同步；
  `series_symbols=False` 回退纯圆点。
- **GridView / ForEach**（F-PRIM-18/22）：GridView 负偏移取整用 `floor`（命中与视觉同源）；
  `ForEach` 新增 opt-in `highlight_new` + `highlight_duration`（新增行 `primary_bg` 渐隐，
  reduced/off 直接终值，key 复用不重复）。
- 测试：新增 10 个测试文件 150+ 用例；按新语义最小更新既有断言（Card loading、
  Steps 圆点 32、Breadcrumb 分隔符 token）。

#### 基础设施 P2/P3 收尾（2026-12-02）

- **Loading 服务**（F-INFRA-05/06）：非阻塞遮罩移除 0.7 自造系数，默认直接用
  `theme.bg_mask` 自带 alpha；新增 `overlay_opacity: Optional[float]`（None=不覆盖，
  0–1 显式覆盖）并经 `LoadingService.show()` 透传；`loading` schema 补 compact
  （spinner 32→28、gap 8→4）。
- **浮层字面量**（F-INFRA-07/08/09/10）：命令销毁延迟改为
  `motion_duration("slow")*1000 + 50` 启动期解析（reduced/off 仅 50ms）；
  `_AnimatedOverlayBase` 兜底时长改主题原始 token 链；新增 `overlay` metrics
  （`gap`/`margin`/`hidden_scale_ratio`/`hidden_offset_y`，默认 4/4/0.8/8 不变），
  `AnchoredPanel` 的 `gap`/`margin` 默认读 metrics（显式优先），`hidden_pose` 几何入 metrics。
- **RouterView 焦点**（F-INFRA-11）：页面切换前若焦点在旧页面内先清空；新页面挂载后
  按 `focus_order()` 移入首个可聚焦组件（无可聚焦件保持清空）；页面外/无焦点场景行为不变。
- **App reduced-motion**（F-INFRA-12）：`App.pump_once()` 每泵步刷新系统 reduced-motion
  偏好（程序化 `set_motion_tier` 仍优先）。
- 测试：新增 3 个测试文件 26 用例；Loading 服务非阻塞遮罩断言按新语义最小更新。

#### 展示组件 compact 补档（2026-12-02）

- 审计 F-DA-28：Avatar / Card / Progress / Badge / Empty / Divider 增加 compact 收缩档
  （`_apply_compact_tables` + schema 登记）：
  - Avatar 24/32/40 → 20/28/36（字号继续随 `font_size_base/sm/lg`）；
  - Card padding/header_padding 16→12、actions_padding/content_gap 8→4；
  - Progress bar_height 6/8/12 → 4/6/10、circle_size -8、新增 `info_gap`/`info_pad`；
  - Badge 新增 `count_size` 16→14、`offset` 4→2、dot_size 6→4；
  - Empty 新增 `padding` 16→12（icon_size 48→40 沿用既有映射）；
  - Divider 新增 `divider` schema（margin_vertical 24→20、title_padding 16→12、
    dash 5/3→4/2、线宽不变）。
- 组件侧仅做 metrics 消费改造（Avatar/Card 已全量读 metrics，无需改代码）；非 compact
  基线零视觉变化；新增 `divider_metrics()` 出口与别名。
- 测试：新增 `tests/theme/test_display_compact.py` 28 用例；3 处精确 dict/key 集合断言
  按新 schema 最小补键（不改行为）。

#### 审计决策收尾（2026-12-03）

- 用户确认决策 ④（hover 底色）：按 antd 分型——表格行 / 菜单项 / 下拉选项 / Tabs 项等
  控制项用 `fill_tertiary`（antd `controlItemBgHover`），其他可点击件用 `fill_secondary`
  （antd `colorBgTextHover`）；仅修正 GUIDE_design §3.2，组件现状不变。
- 用户确认「扩展渲染器错误通道」：`IGraphicsContext.draw_image` 返回 `ImageDrawResult`
  （`ok` / `reason`）；D2D / headless 实现，测试 SpyContext 可注入失败；Avatar 在解码
  失败时同帧回退占位并缓存失败结果，不再逐帧重试；新增 conformance 契约与 Avatar 回归用例。
- 用户确认「只补 headless 矩阵」：新增 `tests/headless/test_design_matrix.py`，覆盖
  4 主题 × 41 组件状态 + 7 交互组件 × hover/focus，共 220 用例；仅断言布局与绘制
  链路，不替代真机像素级视觉走查。
- 用户确认「P3 两项都修」：Text 新增 `italic` 与 `TextType.TERTIARY`（映射
  `text_tertiary`，`type=` / `color="tertiary"` 均可用）；Table `icon_set` 图标槽
  20 → `table_metrics()["icon_slot"]`；新增 Text 4 用例与 icon_set 宽度断言。
- 用户确认「尝试联网核对」：按 antd 6.7.2 源码修正 4 处——Transfer 表头/条目
  字号 14、Steps 标题/描述 16/14、Segmented 轨道/选项圆角 6/4（sm 4/2、lg 8/6）、
  Notification offset 24；补 4 条回归用例。
- Text 新增 `TextType.DISABLED`（`type="disabled"` / `color="disabled"` →
  `text_disabled`；只改语义档，不改变 base `disabled` 的交互闸门）。
- 示例缺口收口：Table demo 空表加 loading/error 按钮；Select/Input demo 加
  focus / Tab 示例；Console/PerfOverlay 标注初始空态与样本状态。

### 兼容性提示

- **无破坏性 API 变化**：0.20.x → 0.21.0 不需要改代码；`Modal` 的 `padding` 覆盖名继续
  生效（`padding_v` 的别名）。
- 需要留意的变化：`components` 覆盖名全量可用、raw style 颜色接受主题 token 名、
  以及 antd 对账后的默认内边距 / 圆角 / 缓动曲线。逐项说明与「覆盖回旧值」写法见
  [docs/MIGRATION_0.21.md](docs/MIGRATION_0.21.md)。

### 其他

- 文档：新增 `docs/MIGRATION_0.21.md`、`docs/AUDIT_token_coverage_2026-12-04.md`、
  `docs/AUDIT_design_2026-12-06.md`、`docs/PLAN_component_token_system.md`；
  GUIDE §6.4.1–§6.4.4 / §29 / §30 与 GUIDE_design §2 / §3 同步。
- 质量门禁：ruff 0 / mypy 0 / pytest 全绿。

## 0.20.0 - 2026-11-30

> 对齐 antd v6 动效体系（批次 0–3）：新增全局动效策略 `full` / `reduced` / `off`、
> 统一浮层 pose 与 motion token，数十个组件接入状态过渡 / 入场 / 退场动画；
> Menu 对齐 antd 长列表、溢出折叠与交互能力，弹层改为描边无阴影。

### 全局动效体系（antd v6 对齐）

- 新增 `ui/motion.py`：`MotionTier` 三档策略（`full` / `reduced` / `off`），来源优先级
  为程序化 `set_motion_tier()` > 环境变量 `TINY_GUI_MOTION` > 主题 `motion` 开关
  （`SeedTokens(motion=False)` 降级为 `reduced`）> 系统 reduced-motion > `full`；`should_animate()` / `motion_duration()` / `motion_curve()` /
  `lerp_color()` 统一出口，禁止组件自建开关或在构造器快照时长。
- 新增 `MotionValue` 状态过渡基元：可中断 0→1 进度、逐帧 `request_repaint()`，
  无窗口 / 动效关闭时直接落终值。
- 新增 `ui/overlay/_motion.py`：`OverlayMotion` + `OverlayPose`（opacity / scale / dx / dy /
  clip），支持可中断 reverse 与 `on_settled` 回调，浮层显隐与退场统一走该基座。
- `core/animation.py`：补充 6 条 antd 曲线（`ease_out_circ` / `ease_in_out_circ` /
  `ease_out_back` / `ease_in_back` / `ease_out_quint` / `ease_in_quint`）、
  `curve_from_css()`、`Tween(clamp=False)`、`AnimationController.complete_immediately()`、
  `AnimationManager.finish_all()` 与 `register()` 兜底门禁。
- 主题新增 motion 种子；`ISystemTheme.is_reduced_motion()` 接入系统偏好
  （Windows `SPI_GETCLIENTAREAANIMATION`）。
- 组件接入：
  - P0：Input / Switch / Checkbox / Radio / Tabs / Progress / Button / Tag 状态过渡；
    Modal zoom；Tooltip / Popover / Popconfirm `zoom-big-fast`；
    Select / Dropdown / Cascader / TreeSelect / RangePicker 下拉 `slide-up`。
  - P1：Collapse / Badge / Card / Rate / Upload / Carousel；Slider / InputNumber /
    Form help / Picker；Menu inline 展开收起；Drawer 命中与绘制同源、时长 token 化。
  - P2：Button wave；Skeleton 渐变扫光；Tag / Alert / Fullscreen 离场；
    Message / Notification v6 stack（默认关闭）与列表高度过渡；
    MenuPanel / ContextMenu 整体退场；`ui/_presence.py` 通用 appear/leave 与
    `Show(transition=True)`（默认关闭）。
- `Transform` 支持任意缩放原点；动画期间命中测试按 pose 逆变换与视觉同源。

### Menu：长列表、溢出与交互对齐

- 弹层最大高度 + 内部滚动（滚轮 / 键盘 / 命中 / 滚动条），级联面板按 hover 行
  start/end 对齐。
- 水平栏溢出收进 `…` 子菜单（`overflowed_indicator`）；弹层宽度上限 `popup_max_width`
  与长标签省略。
- `inline_collapsed` 子菜单改为右侧浮层；恢复 `MenuMode.VERTICAL`（子菜单浮层，不内联撑高）。
- 新增 `MenuTriggerAction`（`hover` / `click`）、`trigger_submenu_action` 与打开 / 关闭延迟。
- 新增 `danger`、Menu 级 `disabled`、`open_keys` 全层级、键盘焦点作用域，以及
  `on_select` / `on_deselect` / `on_click` 载荷（key / item / selected_keys / key_path /
  event / domEvent）。
- 新增 `selectable` / `multiple` / `default_selected_keys` / `default_open_keys` / `inline_indent`。
- inline 子菜单展开收起动画（motion-collapse）与弹层关闭退场动画。
- 弹层去掉投影改为 1px 描边，`paint_bounds` 收缩，降低长列表每帧绘制开销。

### 兼容性提示

- `Menu.on_click` 改为 antd `onClick` 业务回调，载荷由原生 `Event` 变为 `info` 字典；
  需要原生事件时用 `menu.on(EventType.MOUSE_CLICK, ...)`。详见
  [docs/MIGRATION_0.20.md](docs/MIGRATION_0.20.md)。

### 其他

- 性能基准工具从 `benchmarks/` 迁移到 `examples/benchmarks/`（纯文件移动，内容不变；
  `examples/` 已被 pytest `norecursedirs` 排除）。
- 文档：新增 `GUIDE_animation.md` §8 动效策略 / token / 组件矩阵 / 验收清单，
  补充 `AUDIT_animation_2026-11-29.md` 附录 A。

## 0.19.0 - 2026-11-28

> 新增窗口级实时性能浮层 `window.perf_overlay`（FPS 波动图 / 布局 / 绘制 / 事件 /
> 动画 / 层数 / 队列指标）与按需帧指标采样；主题令牌审计修复（B0–B4）。

### 实时性能浮层（PerformanceOverlay）

- 新增 `window.perf_overlay` 窗口服务：`show()` / `hide()` / `toggle()` /
  `is_visible` / `set_target_fps()`，默认停靠右上角（四角可切），随窗口 resize 跟随。
- 新增 `PerformanceOverlay` 组件：FPS 主数值（按目标帧率着色）+ 最近 5 秒 FPS
  波动柱状图 + `FRAME`（平均帧间隔）/ `CPU`（整帧 P50）/ `LAYOUT` / `DRAW` /
  `EVENT` / `EVT/s` / `ANIM` / `LAYERS` / `P95` / `JANK` / `DROP` / `QUEUE`；
  右上角关闭按钮带放大命中区与 `on_close` 回调。
- 新增 `core.frame_metrics.FrameMetrics`：**按需开启**的固定容量帧节奏采样
  （帧间隔 / 整帧耗时 / 分位数 / 卡顿与丢帧 / 可选的布局、绘制、事件分段），
  默认关闭；显示浮层、`window.enable_frame_metrics(True)` 或
  `enable_perf_stats(True)` 时才记录，全部关闭时每帧零额外采样。
- 分阶段计时按需开启：浮层可见时通过 `Window._perf_probe_count` 引用计数开启，
  隐藏后归零（不写日志、不常驻开销）；事件耗时只在该观测窗口内逐事件采样。
- 浮层可见期间由 `Animatable` 驱动连续帧以测量真实提交帧率；分层渲染只重绘浮层
  视觉组，隐藏后帧循环自动空闲。新增示例 `examples/feedback/demo_perf_overlay.py`
  与指南 `docs/GUIDE_perf_overlay.md`。

### 主题令牌审计修复（配合 `docs/AUDIT_theme_2026-11-28.md` / `_fixplan.md`）

> 目标：让「圆角 / 间距 / 字号」全部可随主题配置切换（此前 25 处圆角、约 56 组内部间距
> 为字面量，Dropdown 面板存在持久冻结缺陷）。默认值全部对齐迁移前视觉，仅 4 处 antd 对齐项
> （Table / Tree / Transfer 勾选框圆角 3/2→4、Table Progress 胶囊 4→8）为有意视觉变化。

- **B0 metrics schema 扩展**：`ui/_metrics.py` 新增约 110 个组件内部尺寸 key（Table / Chart /
  Modal / Drawer / Notification / Menu / ContextMenu / Steps / Tabs / Pagination /
  Popconfirm / Popover / Tooltip / Card / Timeline / Upload / Select / Cascader /
  TreeSelect / Picker / Calendar / Checkbox / Radio / Switch / Slider / Segmented /
  Input / InputNumber / Transfer / Tree / Console / Dropdown），并补齐 Chart / Card /
  Timeline / Steps / InputNumber / Dropdown 的组件覆盖别名；compact 收缩档位改为合并，
  避免新 key 在紧凑主题丢失。
- **B1 圆角 / 字号 token 化（25 处）**：Table / Tree / Transfer 勾选框统一
  `border_radius_sm`；Table Progress 列、Upload 进度条、Tree 内条、Transfer 自绘滚动条
  按 §0.1 决策使用「胶囊」尺寸派生（`min(bar_radius, h/2)` / `w/2`，不随圆角种子变化）；
  Chart 背景/图例、Image 缩略图、Upload 行底改主题圆角；Table 编辑错误文本 / 空态字号、
  Image 预览计数色改 token；`Chart.bar_radius` 默认 `None` 回退 `border_radius_xs`。
- **B2 内部间距 token 化（约 56 组）**：Table / Chart / Modal / Drawer / Notification /
  Menu / ContextMenu / Steps / Tabs / Pagination / Popconfirm / Popover / Tooltip /
  Card / Timeline / Upload / Select / Cascader / RangePicker / Calendar / Checkbox /
  Radio / Switch / Slider / Input / Segmented / TreeSelect / InputNumber / Transfer /
  Tree / Console / Spin 的 padding / spacing / gap / 行高 / 图标槽改读
  `*_metrics()`；删除组件内私有间距常量；接通 `steps.circle_gap`、`loading.gap`、
  `skeleton.avatar_size`、`carousel.arrow_size` 等「已定义未读取」key。
- **B3 动态切换 / 快照修复（13 项）**：Dropdown 弹层表面（颜色/边框/圆角/padding）每次
  layout 重读主题；Select 打开态切主题重建触发器与下拉面板；Table 重挂载字体缓存失效；
  Notification / Message / Popconfirm 图标语义色随主题刷新；Form / FormItem / FormList
  spacing 主题监听；Console 已写行字号不再固化；Scrollbar / Loading 服务 / Empty /
  Statistic / Tag / Upload metrics 实时读取；Shadow 默认几何回退 shadow token；
  MediaQueryData.breakpoint 即时计算。
- **B4 纪律测试**：`tests/theme/test_token_discipline.py` 扩展为全量组件的
  radius / padding / spacing / gap / font_size 字面量扫描 + 死 key 扫描；
  新增主题切换集成矩阵（light→dark→light 恢复 / compact / 自定义 seeds / 浮层打开态）、
  每个 schema key 的 `SeedTokens(components=…)` 覆盖矩阵、B-1/B-2/B-3/B-7 决策专项断言。

> Console 组件改为「按行缓存折行度量 + 行高 Fenwick 前缀和 + 二分可见区间 + 只物化可见行」：
> 追加日志 / 滚动不再随缓冲行数退化（500 行追加帧 366ms → 1.5ms，1 万行仍 1.2ms）；
> 首屏改为「估算高度 + 可见行精确升级」，10 万行中文日志首屏 0.6s（原 28s）。

### 变更

- **Console 虚拟化**：折行度量按行缓存（`_metrics`），行高/顶部偏移走 `_HeightIndex`
  （Fenwick 树：点更新 / 前缀和 / 按偏移定位均 O(log N)，内容总高 O(1)），行首扁平
  偏移走 `_flat`（选择/复制仍按扁平字符索引）。`write()` 只新增一行度量，`layout()`
  只补算新行，滚动/重绘只重建可见行（±1 行 overscan）；仅当可用宽度或行距变化时
  全量重算一次。拖选命中改为索引定位（O(log N)），不再逐行扫描。
- **超大数据量首屏**：行数超过 `_EXACT_BUILD_LIMIT`（256）时只做「估算高度」
  （字符宽标定 + 折行段数估算，不做文本测量），可见行进入视口时再升级为精确度量，
  并按视口上方高度变化补偿 `scroll_offset`（滚动不跳）。小缓冲（≤256 行）仍走
  精确建表，行为与之前一致。
- 单行折行优先用一次 `measure_text_cumulative` + O(字符) 累加（上下文不支持累积
  宽度时回退逐 token `measure_text`），折行结果与旧实现逐段一致；10k 行精确建表
  成本由 ~1.14ms/行（逐 token，ASCII）降到 ~0.30ms/行。
- 新增回归测试：折行快路径与逐 token 结果逐段一致、追加只测量新行、滚动不重排、
  `max_lines` 裁剪与度量同步、内容总高等于前缀和、拖选命中映射、`_HeightIndex`
  前缀和/定位/点更新、估算行可见即升级、锚点行高度变化不移动视口。
- 示例：`examples/feedback/demo_console.py` 新增「超大数据量」区——写入 1 万 / 10 万行、
  继续追加 1 万行，并显示生成耗时与当前缓冲行数；控制台改为不裁剪缓冲，用于演示
  10 万行下仍可流畅滚动与选择复制。
- **Console 自带边框**：新增 `border_color` / `border_width` 参数与
  `effective_border_color` / `effective_border_width`：默认取主题 `border` token、
  宽度 1px（`border_width=0` 关闭），边框在内容 / 滚动条之后绘制；
  `border_radius` 改为默认 `None` → 主题 `border_radius`（显式值优先，0 = 直角），
  背景与边框共用同一半径；示例不再单独设置底色 / 边框 / 圆角。

### 修复

- **Container 边框在子组件之前绘制**：边框改为在子组件之后绘制，避免被子组件背景
  覆盖（圆角处表现为边线“断开”）；Container 布局尺寸语义不变（边框仍是装饰层）。
  Console 自身边框同样在内容之后绘制。
- **滚动条滑块最小长度**：新增轨道比例下限 `Scrollbar.MIN_THUMB_RATIO`（8%），
  长度取「绝对下限 `min_thumb_size`(20) / 轨道 8% / 内容比例」三者最大值。
  此前 400px 级轨道上、内容数十万行时滑块恒为 20px（不到轨道 5%），8px 宽时几乎
  不可见；同时新增 `thumb_hover_color`（hover/拖拽色），Input 多行滚动条改用同一
  `compute_thumb_extent()` 口径，视觉与命中区域保持一致。
- **Console 配色改为跟随主题（浏览器控制台风格）**：默认底色由固定深色的 `bg_code`
  改为 `bg_container`（亮色主题白底 / 暗色主题深底），默认文字与滚动条随底色走
  `console_colors(theme, dark_surface=...)` resolver：亮底用
  `text` / `fill_secondary` / `fill`（AntD `colorText` / `colorFillSecondary` /
  `colorFill`），深底（暗色主题或实例覆盖深色 `bg_color`）用
  `text_light_solid`（`colorTextLightSolid`）+ darkAlgorithm 的 fill 家族；
  并监听主题切换刷新。日志级别色仍走既有语义 token
  （`info` / `success` / `warning` / `error` / `primary`）。
- **修复切主题丢日志**：`Window._clear_measure_caches()` 原先把任何组件的 `_lines`
  当排版缓存清空，导致 Console 切换主题 / 改 DPI 后日志全部消失；现在 `_lines` 默认
  仍按缓存处理，Console 用 `_lines_are_measure_cache = False` 标明它是用户数据，并新增
  `_on_measure_cache_cleared()` 钩子只失效自身的折行度量缓存。

### 性能（真实窗口 DComp，760×420，每 100ms 追加一条）

| 场景 | 改造前 | P1（全精确） | 估算 + 可见升级 |
|:---|---:|---:|---:|
| 500 行追加一帧 | 366ms | 1.5ms | 1.5ms |
| 10 000 行首屏 | — | 2.8s | **0.07s** |
| 100 000 行首屏 | — | ~28s | **0.72s** |
| 100 000 行追加一帧 | — | — | **1.2–1.4ms** |
| 100 000 行滚轮一格 | — | — | **0.65ms** |

估算精度（随机日志语料 400 行）：总高误差约 −3% / −1% / +1%（视口宽 280/480/740），
可见行始终精确；滚动条总高与拇指位置会有几个百分点偏差，随滚动逐步收敛。

## 0.18.1 - 2026-11-27

> 修复无边框窗口（`title_bar=False`）在系统任务栏不显示程序图标 / 任务栏条目缺失。

### 变更

- 窗口创建前自动补 `AppUserModelID`（按入口路径派生；应用已显式设置的值不覆盖），
  任务栏按钮使用窗口图标（`icon_path` / `set_icon`），不再回退到解释器图标。

### 修复

- 无边框窗口（`title_bar=False`）系统任务栏不显示程序图标：`set_title_bar_visible(False)`
  现在补 `WS_EX_APPWINDOW`（显式声明任务栏条目，恢复标题栏时只撤销库补的那一份）；
  创建窗口前补 `AppUserModelID`，避免任务栏显示 `python.exe` / `pythonw.exe` 的图标。
  应用侧的 `WS_EX_APPWINDOW` 补丁（如 hc_tools 的 `_ensure_taskbar_button`）可删除。

## 0.18.0 - 2026-11-27

> 无边框窗口（`title_bar=False`）的系统对接下沉到平台层：客户区铺满、最大化贴工作区、
> 四边/四角缩放、标题栏拖拽与双击、圆角裁切；应用侧不再需要子类化 WndProc。
> 完整旧 → 新映射见 [docs/MIGRATION_0.18.md](docs/MIGRATION_0.18.md)。

### 新增

- **无边框窗口系统集成（Windows 平台）**：`set_title_bar_visible(False)` 现在同时启用
  `WM_NCCALCSIZE`（客户区 = 窗口矩形，去掉系统边框缝）、`WM_GETMINMAXINFO`
  （最大化贴合窗口所在显示器的工作区，按 `MonitorFromWindow` 取 `rcWork`，
  多显示器不再跳到主屏）、`WM_NCHITTEST`（DPI 感知的四边/四角缩放热区 +
  拖拽区 `HTCAPTION`）、`CS_DBLCLKS`（标题栏双击最大化 / 还原）、`SetWindowRgn`
  圆角裁切（最大化 / 最小化 / 全屏自动取消，恢复后重新裁切）。
- **公开 API**：`IWindow.set_corner_radius(radius)` / `Window(corner_radius=...)` /
  `window.corner_radius` 属性（逻辑像素，0 = 直角；仅无边框窗口可见生效）；
  `Window.set_drag_region(rects, exclude=None)` 支持传回调（随布局求值）与排除区
  （标题栏内的按钮 / 输入框不参与拖拽）；新增能力位
  `BackendCapabilities.frameless_chrome`（Windows True / headless False）。
- 真实窗口验收测试 `tests/platform/windows_gui/test_frameless_window.py`（`--windows-gui`）。
- 示例：`examples/platform/demo_window.py` 新增「无边框窗口与圆角」演示段
  （无边框开关、圆角 0/8/16、拖拽条 + `set_drag_region` 回调）。

### 变更

- `set_title_bar_visible(False)` 保留 `WS_MINIMIZEBOX` / `WS_MAXIMIZEBOX`（此前一并移除），
  以便系统处理标题栏双击最大化与 `Win+↑`。
- 窗口类样式增加 `CS_DBLCLKS`（进程内所有窗口）；`WM_LBUTTONDBLCLK` 仍映射为
  `MOUSE_DOWN`，组件级双击仍由 `ClickSynthesizer` 合成，行为不变。
- 应用侧 `WindowChrome` 式的 WndProc 子类化可以删除（参见 `hc_tools` 迁移）。

### 修复

- 无边框窗口客户区比窗口小一圈（4K/175% 下每边约 11px 露出桌面）。
- 无边框窗口最大化后客户区等于整块屏幕（3840×2160），底部被任务栏遮住（工作区 2108，
  多出 52px）。
- 设置 `set_drag_region()` 后四边/四角无法缩放。

## 文档重构 - 2026-11-23

> `AGENTS.md` 从 92,740B 压缩到 44968B（-52%）：**全部规则在
> workspace 指令预算 65,536B 内完整可见**，实现细节下沉 docs，并加文档门禁防回归。

### 文档

- **结构**：删除目录（2.2KB，标题已可见）与文档分工表；新增 §0 任务路由（10 类任务）
  与 §0.1 组件红线 12 条；**§1–§24 编号与标题冻结**（14 处跨文档 `AGENTS.md §N` 引用
  保持有效）。
- **新建 `docs/CHECKLIST_component.md`**：43 项检查清单 + 29 条陷阱速查 + 新建组件
  12 步交付协议 + 14 类历史事故回归清单（含证据 commit）+ 示例冒烟清单。
- **细节下沉既有 GUIDE**：Enum / 令牌 / 平台后端 → `GUIDE_implementation_patterns.md`；
  帧调度、逐帧失效与核心能力表 → `GUIDE_rendering.md` / `GUIDE_animation.md`（新增
  §5.2 收尾帧、§7 核心能力、§10 帧循环生命周期）；消息优先级与 `WM_DESTROY` →
  `GUIDE_event_priority.md`；浮层 API / 生命周期 / 服务契约 / 命中三态 →
  `GUIDE_overlay.md`；多窗口 12 条细则 → `GUIDE_lifecycle.md`。
- **新增 7 条组件规则**（由近 60 个修复提交反推）：容器悬停必须用目标阶段监听
  （`capture=True` 会收到子组件 LEAVE）、面板事件沿 `logical_parent` 冒泡前判
  `event.target is not self`、视觉矩形与命中矩形分离 + 命中前区域守卫（负坐标不得
  `int()` 截断）、包装/效果组件布局透明代理、`disabled` 只禁交互不覆盖语义色、
  内容驱动尺寸先测内容再等分、新增 property 前确认构造期依赖。
- **门禁**：新增 `tests/test_agents_md.py` 五项——原始字节 < 65,536B 且归一化 ≤46,000B、
  链接/锚点、跨文档 §引用、§1–§24 编号冻结 + 关键规则关键词、CHECKLIST 完整性。
- **行尾**：`.gitattributes` 为 `AGENTS.md` 指定 `eol=lf`，避免 `core.autocrlf` 把
  524 行 CRLF 折算成 +524B 计入注入预算。
- **结果**：92,740B / 1,151 行 → 44968B / 524 行；ruff 0 / mypy 0 / pytest 全绿。

## 0.17.0 - 2026-11-18

> 移除顶层 `Match`，控制流 `Switch` / `Match` 统一从 `tiny_gui.ui.control_flow` 成对导入（破坏性升级）。
> 完整旧 → 新映射见 [docs/MIGRATION_0.17.md](docs/MIGRATION_0.17.md)。

### 破坏性变更

- **顶层不再导出 `Match`**：`from tiny_gui import Match` 改为
  `from tiny_gui.ui.control_flow import Match`。`Match` 仅是 `Switch(cases=[...])`
  的分支描述符（数据类，非组件），单独导入没有用途，因此与 `Switch` 一样只从
  `tiny_gui.ui.control_flow` 成对导入。
- 顶层 `Switch` 行为不变（仍是表单开关，与 `tiny_gui.ui.Switch` 一致）。
- 顶层控制流导出收敛为 `Show` / `For` / `Index` / `Provider` / `ErrorBoundary`。

## 0.16.0 - 2026-11-15

> DatePicker / TimePicker 视觉对齐 antd，DateTimePicker 并入 DatePicker（破坏性升级）。
> 完整旧 → 新映射与搜索替换命令见 [docs/MIGRATION_0.16.md](docs/MIGRATION_0.16.md)。

### 破坏性变更

- **删除 DateTimePicker**：改用 `DatePicker(show_time=True)`（默认格式 `YYYY-MM-DD HH:mm:ss`，
  支持 `hour_step` / `minute_step` / `second_step` / `show_now` / `need_confirm`）。
- **Calendar 面板重做**：276 宽（7×36 内容 + 12 左右内边距）、24×24 / 4px 圆角格子、
  14px 字号、周一开头、相邻月日期可见可选；header 年/月按钮支持 date / month / year 视图切换。
- **TimePanel 固定 antd 尺寸与列样式**：列宽 56、行高 28、列高 224（8 行）；输入框
  `size` 不再影响面板尺寸。列内 8px 滚动条（`colorTextTertiary` 色）、非首列 1px 分隔线、
  选中项顶端对齐 + 末尾补白（末尾值也能滚到列顶）、点选后 0.15s 平滑滚动到列顶、
  40×28 / 4px 圆角高亮（左右各 4px 留白）、列顶/列底滚动指示三角。
- **metrics 覆盖 key 变更**：`"Picker"` 仅保留触发器 `height` / `font_size` / `padding_x` /
  `padding_y`；面板尺寸改用 `"Calendar"` / `"TimePanel"` schema（`date_panel_metrics` /
  `time_panel_metrics`）。
- **默认占位符**：DatePicker `"请选择日期"`、TimePicker `"请选择时间"`。
- **TimePicker 默认新增 footer**：`show_now=True` 显示“此刻”；`need_confirm=True` 时显示
  “确定”并延迟提交（默认仍为点选即提交）。

### 新增 / 调整

- **DatePicker**：新增 `show_time`（日期时间面板 = 月历 + 时间列）、`show_today`、`show_now`、
  `need_confirm`（None 时 show_time=True 默认需确认）；footer“今天/此刻 + 确定”。
- **TimePicker**：新增 `need_confirm` / `show_now`；共享 `PickerFooter` / `PickerPanel`。
- **触发器对齐 antd**：圆角 6、水平内边距 11（small 7）、聚焦 2px 半透明光晕、后缀图标 hover
  变三级文字色、清空按钮改为实心圆叉；面板 8px 圆角 + `shadow_secondary_*` 阴影 +
  0.2s 淡入 / 淡出收起（淡出结束后才出层，淡出期间不可交互）。
- **Calendar / TimePanel** 公开组件同步新视觉；RangePicker 面板圆角 / 阴影 / 触发器圆角同步。
- 示例：删除 `demo_datetimepicker.py`，`demo_datepicker.py` / `demo_timepicker.py` /
  `demo_complete.py` 更新；示例冒烟清单同步（104 个模块 / 97 个窗口演示 / 96 个点击演示）。

## 0.15.0 - 2026-11-15

> 组件库缺口补齐（全部为新增能力，无破坏性变更）。范围：S 档 6 项 + A 档 5 项。

### 新增组件

- **Skeleton / SkeletonButton / SkeletonAvatar / SkeletonInput / SkeletonImage / SkeletonNode**：
  骨架屏与子组件；`active` 脉冲动画、`loading` 切换包裹内容、配置对象（dict / dataclass）。
- **Descriptions / DescriptionsItem**：描述列表（bordered / 响应式 column / span / 纵向 / size）。
- **Statistic / StatisticCountdown**：统计数值（precision / 千分位 / 前后缀 / loading 骨架）与倒计时
  （每秒刷新、归零回调一次、卸载清理）；新增 `font_size_xxl` / `line_height_xxl` 排版令牌。
- **Result**：结果页（success / error / info / warning / 403 / 404 / 500），`result_colors` 状态配色。
- **Segmented / SegmentedOption**：分段控制器（滑块动画 / 键盘导航 / block / size / 禁用项）。
- **Popconfirm**：气泡确认框（异步确认 loading、四方向、hover/focus/click 触发、ESC / 外点关闭）。
- **Cascader / CascaderOption**：级联选择（多选 / 搜索 / 懒加载同步与异步 / change_on_select / field_names）。
- **TreeSelect**：树选择（单选 / 多选 / checkable 级联 / 搜索 / 懒加载 / 展开受控）。
- **FormList / FormListField / FormListFields / FormListOperations**：动态字段（增删 / 移动 / 清空、
  行 key 稳定、列表级规则、值按 key 保持）。

### 新增功能

- **NamePath**：`FormItem(name=("users", 0, "name"))` 等嵌套路径；`FormInstance` 读写 / 校验 / 重置
  支持前缀路径；错误 key 统一格式化 `users[0].name`；未注册路径写入参与 `values` 装配。
- **Table 树形数据行**：`children_column_name` / `default_expand_all_rows` / `default_expanded_row_keys` /
  `tree_expanded_row_keys` / `on_tree_expand` / `indent_size` / `tree_expand_on_row_click`；
  逐兄弟层递归排序筛选、顶层分页、全选含折叠子行、`check_strictly=False` 级联 + 半选。
- **compact 紧凑主题**：`SeedTokens(compact=True)` + `Theme.compact`；字号 10/12/14/16、三档高度
  21/28/35、`_metrics.py` 全部 schema 紧凑值；`compact` 与 `is_dark` 正交。

### 命名说明

- Table 既有 `expanded_row_keys` / `on_expand` 属于**明细行展开**；树形展开使用
  `tree_expanded_row_keys` / `on_tree_expand`（避免语义冲突）。
- `Descriptions.layout` 构造参数对应属性名 `layout_mode`（基类 `layout()` 为布局入口）。
- `Result.children` 构造参数对应属性名 `content_children`（基类 `children` 返回全部管理子组件）。

## 0.14.0 - 2026-11-15

> 布局词汇恢复 Flutter 语义（破坏性升级）。完整旧 → 新映射与搜索替换命令见
> [docs/MIGRATION_0.14.md](docs/MIGRATION_0.14.md)。

### 破坏性变更

- **删除 AntD 栅格 / 布局**：`Col`、`Flex`、`Space`、`Layout` / `Header` / `Sider` / `Content` /
  `Footer` 从公开面移除；对应模块 `grid.py` / `flex.py` / `space.py` / `layout.py` 删除。
- **恢复 Flutter 命名**：`HBox` / `VBox` 改回 `Row` / `Column`；`tiny_gui` 与
  `tiny_gui.ui` 均导出 `Column`，`Row` 恢复为 Flutter 水平布局（`spacing` /
  `main_axis_align` / `cross_axis_align` / `main_axis_size`）。
- **Form / FormItem 布局**：删除 `layout`（horizontal / inline）与 24 栅格 `label_col` /
  `wrapper_col`；改为 `label_width` 固定标签宽度（None = label 在控件上方，数值 = label
  在左侧、控件 `Expanded`）。`FormLayout` 枚举删除。
- **FlexFit 命名**：`FlexFit.FILL`（`"fill"`）改为 `FlexFit.TIGHT`（`"tight"`），对齐
  Flutter `FlexFit.tight`；`Expanded` / `Spacer` 行为不变。
- **主题令牌**：删除 `grid_breakpoint_*`（`MediaQuery` 使用的 `breakpoint_*` 保留）。
- **示例与测试**：删除 `demo_grid` / `demo_flex` / `demo_space_layout` 与
  `test_grid` / `test_flex` / `test_space_layout`；`demo_hbox` / `demo_vbox`、
  `test_hbox` / `test_vbox` 改名为 `demo_row` / `demo_column`、`test_row` / `test_column`。

> 引擎不变：单趟约束布局、`set_bounds_internal`、逻辑像素与主题令牌契约保持原样。

## 0.13.0 - 2026-11-14

> AntD 6 公共 API 收口（破坏性升级）。完整旧 → 新映射、载荷变化与搜索替换命令见
> [docs/MIGRATION_0.13.md](docs/MIGRATION_0.13.md)。

### 破坏性变更 — P0 命名/结构（A1–A10）

- **Dropdown**：`trigger=<组件>` + `items=` + `trigger_mode=` → `child=` + `menu=` + `trigger=`（单值或序列）；`menu` 接受列表或 `{"items": [...]}`。
- **Form / FormItem**：`instance=` → `form=`；`label_width=` → `label_col` / `wrapper_col`（24 栅格，`int` span 或 `{"span", "offset"}`，`horizontal` / `inline` 生效）。
- **Table**：`border=True` 默认 → `bordered=False` 默认；`select_mode=` / `on_select=` 删除，改用 `row_selection`（dict 或 `TableRowSelection`，`type` / `selected_row_keys` / `on_change(selected_keys, rows)` / `get_check_box_props` / `column_width`）；`TableSelectMode` 删除；`stripe` 保留为扩展。
- **Tabs**：`variant=` → `type=`（line / card / editable-card）；`extra=` → `tab_bar_extra_content=`；`TabItem.child` → `children`；Tabs 级 `closable` / `on_close` 删除，`editable-card` 用 `on_edit(key, "add" / "remove")`。
- **Modal**：`window.modal.confirm({...})` 支持配置对象（`title` / `content` / `on_ok` / `on_cancel` / `ok_text` / `cancel_text` / `ok_type` / `ok_button_props` / `cancel_button_props` / `after_open_change` / `owner`）；`Modal` 新增 `ok_type` / `ok_button_props` / `cancel_button_props` / `confirm_loading` / `footer`，异步 `on_ok` 自动 confirm loading。
- **Select**：`SelectOption.group=` 删除，改用嵌套 `{"label": "组名", "options": [...]}` 或 `SelectOptionGroup`；`render_option=` → `option_render=`；空组不渲染。
- **Radio**：`RadioVariant` 拆为 `RadioOptionType`（default / button）+ `RadioButtonStyle`（outline / solid）；`Radio.variant` 删除，按钮样式用 `RadioButton` 或组级 `option_type`。
- **Card**：`shadow=` → `variant`（`outlined` 默认 / `borderless`）；`hoverable` 悬停阴影走主题 token。
- **Collapse**：`CollapseItem.child` → `children`，新增 `extra` / `show_arrow`。
- **Button**：`ButtonType` / `ButtonVariant` 增加 `DASHED` / `LINK`；新增 `danger`（与显式 `color` 冲突抛 `ValueError`）与 `ButtonShape.CIRCLE`。

### 新增 — P1 常用能力（B1–B9）

- **Picker**：`DatePicker` / `TimePicker` / `DateTimePicker` 新增 `allow_clear=True`；有值时 hover / 展开显示清空按钮，清空写回 `""` 并触发 `on_change`。
- **Space**：`size="middle"`（= medium 16）、`align="baseline"`、`separator`（Component / str）。
- **Row**：`gutter` 支持断点字典 `{"xs": 8, "md": (16, 12)}`（按 MediaQuery 当前断点解析）。
- **Tooltip / Popover**：`trigger` 支持单值或序列（hover / click / focus 任意组合），与 Dropdown 共用解析工具。
- **Notification 服务**：新增 `success` / `info` / `warning` / `error` severity 方法，与 `open` 共用队列 / 上限 / 自动关闭策略。
- **Upload**：`files=` → `file_list=`、`file_types=` → `accept=`；新增 `before_upload` / `max_count` / `show_upload_list`；`max_size` / `on_reject` 保留为扩展。
- **Sider**：新增 `collapsible` / `collapsed`（受控）/ `default_collapsed` / `collapsed_width=80` / `breakpoint` / `on_collapse(collapsed, type)` / 自定义 `trigger`；折叠宽度由 AnimationController 驱动，运行时展开宽度用 `expanded_width`。
- **Progress**：新增 `ProgressType.DASHBOARD` 与 `format`（`fn(percent) -> str`），line / circle / dashboard 同步支持。
- **Drawer**：新增 `size`（default / large / 数值）、`closable` / `extra` / `footer`，命令式 `window.drawer.open` 同步透传；`resizable` 保留为后续子项。

### 文档

- 新增 [docs/MIGRATION_0.13.md](docs/MIGRATION_0.13.md)：A1–A10 / B1–B9 旧 → 新映射、载荷变化、搜索替换命令、扩展项与 AntD 6 差异。
- 同步 README 组件表与版本说明、GUIDE_implementation_patterns（0.13 公共 API 收口速览）、GUIDE_layout / GUIDE_overlay、AGENTS 文档索引与门禁基线、CHEATSHEET 交叉链接。

### 测试

- 新增 `tests/ui/test_antd_api_surface.py`：断言 P0/P1 新签名可用、旧名明确失败（`TypeError` / `ValueError`）、载荷契约与已删除枚举。
- `uv run ruff check src tests examples`：0 错误。
- `uv run mypy src`：0 错误（244 文件）。
- `uv run pytest`：**7629 passed, 22 skipped**（headless 默认，约 59s，含示例构建/按钮点击冒烟与新增 API 面契约测试）。
- `windows_gui` 真实后端 11 用例需 `--windows-gui` 或 `TINY_GUI_REAL_WINDOW_TESTS=1`；本次发布面检查未运行（无真实桌面交互验证）。

### 性能与资源回归

- 仅公共词汇/参数与组件能力补齐，未引入二次布局、逐帧轮询或新的渲染路径；单趟约束布局与 OverlayHost 插入序 z 序不变。
- Sider 折叠动画走 `AnimationController`，Picker 清空按钮与 Upload 校验均为事件驱动；未新增常驻定时器。

## 0.12.0 - 2026-11-14

> 布局公共词汇向 Ant Design 收敛（破坏性升级）。完整映射与升级步骤见
> [docs/MIGRATION_0.12.md](docs/MIGRATION_0.12.md)。

### 破坏性变更 — 布局词汇

- **`Row` / `Col` 改为 Ant Design 24 栅格**：`Row` 支持 `gutter` / `justify` / `align` / `wrap`，`Col` 支持 `span` / `offset` / `xs`–`xxl` 响应式取值；`Row` 默认 `wrap=True`、`justify="start"`、`align="top"`，`Col` 默认 `span=24`、`offset=0`。
- **删除兼容别名**：删除 `row.py` / `column.py`；`Column` 不再导出（`ImportError`），Flutter 语义改用 `HBox` / `VBox`。
- **公开面补齐**：`Col` 从 `tiny_gui` / `tiny_gui.ui` 导出；`HBox` / `VBox` / `Flexible` / `Expanded` / `Spacer` / `Wrap` / `Stack` / `Align` 继续作为低层原语公开。
- **参数校验**：`span` / `offset` 限 0..24，`span + offset > 24` 时截断；`gutter` 只接受非负有限值或二元组；`wrap` 只接受布尔值；`align="stretch"` / 未知响应式键 / CSS `flex` 简写等未支持参数抛 `ValueError`。
- **无限宽约束**：`Row` 无法解析 24 等分时 span 退化为内容宽度，并记录一次 debug 日志。

### 新增

- 示例 `examples/layouts/demo_grid.py`（24 栅格 / gutter / offset / 响应式）、`examples/layouts/demo_flex.py`（justify / align / gap / vertical / wrap）。
- 栅格契约测试覆盖公开导出、默认值、越界校验、响应式回退与无限宽日志。

### 文档

- 更新 [docs/MIGRATION_0.12.md](docs/MIGRATION_0.12.md)、[docs/GUIDE_layout.md](docs/GUIDE_layout.md)；README 组件表补充 `Row` / `Col`。

## 0.11.0 - 2026-11-13

> 公共接口向 Ant Design 语义收敛（破坏性升级）。完整旧 → 新映射、原生差异与
> 「旧行为的新写法」见 [docs/MIGRATION_0.11.md](docs/MIGRATION_0.11.md)。

### 破坏性变更 — 全局契约

- **禁用参数统一**：UI 组件 `enabled=True` → `disabled=False`；`enabled` 变为只读取反查询。`enabled=getter` 迁移为取反 Memo。
- **三档尺寸**：`ComponentSize.DEFAULT`（`"default"`）→ `ComponentSize.MEDIUM`（`"medium"`）；组件覆盖键同步改为 `"medium"`。
- **原生事件回调**：`on_click` / `on_focus` / `on_blur` / `on_hover_enter|leave` 等便捷回调统一接收原生 `Event`；`Input.on_press_enter` 接收 `Event`；`Tag` / `Alert` / `Drawer` 关闭回调、`Modal.on_ok|on_cancel`、`Breadcrumb.on_click` 亦按各自契约接收 `Event`/`(item, event)`。
- **回调可更新**：所有回调支持构造时为 `None`、运行期赋值/替换/置 `None`，内部始终读取当前值；此前 `Input.on_change|on_press_enter|on_clear`、`Modal/ModalMask/Drawer.after_open_change`、`Modal.on_ok|on_cancel`、`ModalMask.on_mask_click`、`Popover.on_open_change`、`Alert.on_close`、`Tree.on_select|on_expand`、`Window.on_ready`、`TimePanel.on_scroll`、`Fullscreen.on_enter|on_exit` 只有构造期生效。
- **未知参数报错**：未知构造参数（包括拼写错误的 `on_*`）在公开边界抛 `ValueError` / `TypeError`，不再静默忽略。
- **枚举拆分**：`ComponentType` 不再承担所有语义，改为领域枚举 `ButtonType/ButtonVariant/ButtonColor/ButtonShape`、`TagVariant`、`TextType`、`AlertType`、`ProgressType`、`InputVariant`、`ModalType`、`MessageType`、`AvatarShape`、`DividerOrientation/DividerVariant`、`DrawerPlacement`、`StepsOrientation`、`NotificationPosition`、`SortOrder`；删除别名 `DividerDirection` / `DialogType` / `DrawerDirection` / `StepsDirection`。`convert_enum` 统一大小写与 `_`/`-` 容错。

### 破坏性变更 — 组件命名与导入

- `EmptyState` → `Empty`；`VirtualTable` → `Table`；`Dialog` → `Modal`；旧裸遮罩 `Modal` → `ModalMask`；`Spinner` → `Spin`；删除 `Loading`（用 `Spin(spinning=True, ...)`）。
- 顶层 `tiny_gui.Switch` 改为**表单开关**（与 `tiny_gui.ui.Switch` 一致）；控制流 `Switch` 只从 `tiny_gui.ui.control_flow` 导入。

### 破坏性变更 — 组件参数/默认值

- **Input**：`input_type→type`、`readonly→read_only`、`clearable→allow_clear`、`show_word_limit→show_count`、`on_submit(text)→on_press_enter(event)`、`borderless→variant`、`autosize/min_lines/max_lines→auto_size`、不限长度改为 `max_length=None`、`show_password→password_visible`、`password_toggle→visibility_toggle`。
- **Checkbox/Radio**：`label→text`；`checked`/`indeterminate` 独立；`value` 仅在 `None` 时回退文本，`0`/`""`/`False` 保真。
- **Switch**：`active_text/inactive_text→checked_children/un_checked_children`，外侧标签 `label→text`。
- **Slider**：`min_val/max_val→min/max`；修复 `min=1, step=2` 量化越界；`step` 必须为正有限值。
- **Select**：`filterable→show_search`；选项只接受字典/`SelectOption`；`on_change(value, option)`。
- **Rate**：`max_count→count`、`icon→character`、`readonly→read_only`。
- **Calendar**：`on_view_change(year,month)→on_panel_change(date, mode)`（`mode="month"`）。
- **Transfer**：`data→data_source`、`value→target_keys`、`Item.label→title`、`on_change(target_keys, direction, move_keys)`。
- **Button**：`type` 仅 `default/primary/text`；彩色语义改 `color` + `variant="solid"`；`plain→fill`、`only_text→text`、`round→shape="round"`；`error→danger`。
- **Tag**：`type/light/dark→color+variant`（`filled` 默认）；无 color 为中性；不再默认蓝色。
- **Text**：`bold→strong`、`type="error"→"danger"`、默认 `type=None`。
- **Divider**：`direction→orientation`、`text→title`、`dashed→variant`、线色统一 `color`。
- **Empty**：主文本 `description`、旧描述 `details`、`icon→image`、`action→children`。
- **Progress**：`value/max_value/percentage→percent`（0–100）；`circle→type`、`show_text→show_info`、`color→stroke_color`、`track_color→rail_color`；圆形 + indeterminate 明确拒绝。
- **Badge**：`value→count`、`max→overflow_count`。
- **Avatar**：`circle→shape`；档位 `small/medium/large`=24/32/40。
- **Card**：`header→title`、`sub_header→subtitle`。
- **Collapse**：`Item.title→label` + 显式 `key`；`on_change(index, expanded)→on_change(active_keys)`。
- **Timeline**：`Item.type→color`。
- **Tree**：`nodes→tree_data`、`Node.label→title`、选择/展开收敛到 `selected_keys` / `expanded_keys`，回调 `(keys, info)`。
- **Carousel**：`items→children`、`show_arrows/show_indicators→arrows/dots`、`on_change→after_change`、`current_index` 写入 → `go_to()`。
- **Icon**：运行时 `icon_size→size`。
- **Menu/ContextMenu**：`active_key→selected_keys`、`Item.expanded→open_keys`、`on_select(info)`、`on_open_change(open_keys)`、`collapsed→inline_collapsed`；旧 `vertical` 平铺迁移为 `inline`。
- **Tabs**：`active_index→active_key`、`TabItem.key` 必填、`on_change(key)`。
- **Breadcrumb**：`Item.text→title`、`on_navigate→on_click(item, event)`。
- **Steps**：`direction→orientation`、`Item.description→content`；修复 `icon` 未渲染。
- **Pagination**：`on_change(page, page_size)`、`show_total` 改为 `None` 或 `callback(total, range)`。
- **Splitter**：`Panel.min_size/max_size→min/max`。
- **Table**：`records→data_source`、列字段 `key→data_index`（key 成为独立列身份）、`field_format/custom_render→render(value, record, index)`、`custom_style→cell_style`、`resizeable→resizable`、`sortable→sorter`（callable 为 `(a,b)->int` 比较器）、`asc/desc→ascend/descend`、`filter_options→filters`、`filter_func→on_filter(filter_value, record)`、`on_sort→on_change(pagination, filters, sorter, extra)`；删除 `frozen_row_count`；`scroll_to_cell→scroll_to_row`。
- **Modal/ModalMask/Drawer**：`Modal` 使用 `on_ok/on_cancel(event)`、`ok_text/cancel_text/closable/mask_closable/keyboard/panel_width`、`after_open_change(open)`（实际动画完成后）；`ModalMask` 使用 `mask_closable/on_mask_click(event)`；`Drawer` 使用 `placement/mask/mask_closable/on_close(event)`。
- **Tooltip/Popover**：`content→title`、`position→placement`、`delay→mouse_enter_delay`；Popover `on_open_change(open)`，click 触发改为合成点击。
- **Alert**：`message→description`、`show_icon` 默认 `False`、`on_close(event)` 可取消。
- **Spin**：`loading→spinning`（默认 `True`）；独立使用时 `spinning=False` 隐藏且不占位。
- **窗口服务**：`window.dialog.*→window.modal.*`（`alert→info`）、裸模态 `window.modal.show→window.modal_mask.show`、`message.show→open`、`message.close/close_message/clear→destroy`、`notification.notify→open`、`notification.close/clear→destroy`；`drawer.open(placement=...)`。

### 新增

- **A01 公共 API 契约测试**：`tests/test_public_api_contract.py` 固化新组件名/枚举/默认值/回调可替换性/旧参数失败行为。
- **迁移指南**：`docs/MIGRATION_0.11.md`（全量映射、载荷、时间单位、原生差异冻结、旧行为新写法）。
- `Spin` 独立模式下可见性跟随 `spinning`（不占位）；`TimePanel.on_scroll`、`Fullscreen.on_enter/on_exit`、`Window.on_ready` 公开可替换属性。

### 修复

- `Modal` / `ModalMask` / `Drawer` 构造 `open=True` 被初始化覆盖；`Tooltip/Popover(open=True)` 访问未初始化字段。
- Slider 最小值/步长量化越界；Radio `""`/`0` 被文本替换；Checkbox 三态互相清除；Select 字典选项被字符串化。
- Rate `read_only`、Select `show_search` 运行期双向切换失效。
- Image `fit` 四种值未参与绘制；`StepItem.icon` 未渲染。
- Progress `value/max_value` 语义矛盾；Tree 隐藏子树遗留选中态；Pagination 数据变化后当前页越界；Table 取消最后排序不通知。
- ContextMenu 构造 kwargs 未透传；Empty 内容属性假更新；Carousel 悬停暂停未真正停止定时器。
- Table 内置排序未按 `data_index` 取值（key ≠ data_index 时排序无效）；单元格 `render` 返回的字符串/样式字典未传给文本单元；编辑器回车提交参数名错误（`on_submit` 从未生效）。
- 表格 `on_change` 的 `sorter.field` 使用列身份而非 `data_index`（现同时提供 `column_key` 与 `field`）。
- `Spin` 独立 `spinning=False` 仍占位渲染。

### 保留能力与原生差异

- 保留：Component 组合、Signal/Memo 单向绑定、单次约束布局、逻辑像素、虚拟表格、OverlayHost 插入序 z 序、窗口级服务、原生扩展组件（Console/Fullscreen/Chart/Svg/TimePanel/ContextMenu/ModalMask/SimpleLoading/DotLoading）。
- 明确不补齐：Form/InputNumber/Cascader/Upload 等新组件，Select 多选、Tree 勾选、日期范围、Table 分页/树形行、Image 预览、Button loading/icon/link、Promise 确认等（详见迁移指南第 10 节）。

### 测试

- `uv run ruff check src tests examples`：0 错误。
- `uv run mypy src`：0 错误（233 文件）。
- `uv run pytest`：**7105 passed, 22 skipped**（headless 默认，含示例构建/按钮点击冒烟与新增契约测试）。
- `uv run pytest --windows-gui tests/platform/windows_gui tests/platform/test_real_backend.py`：**11 passed**（真实窗口生命周期、DComp 分层/脏层、设备丢失恢复、DPI、资源释放、多窗口/托盘/帧隔离）。
- **未实际验证**（需人工交互，不以 headless 通过替代）：真实桌面下的主题切换视觉效果、真实 IME 候选窗跟随、托盘图标人工点击、D2D 与 DComp 视觉一致性逐项截图核对。CI/本机自动化仅覆盖上述用例。

### 性能与资源回归

- 布局仍为单次约束遍历，本次改名/属性拆分未引入二次布局或每帧轮询；`Spin` 的可见性跟随只在 `spinning` 变化时请求一次布局。
- 虚拟表格保持索引映射 + 虚拟化渲染，未退化为全量组件（`tests/ui/display/test_virtual_table_optimizations.py`、回归套件通过）。
- 动画/定时器仍走 `AnimationManager` / `timer_manager`；DComp 脏层局部重绘、浮层表面回收与卸载订阅由现有真实窗口用例覆盖通过。

## 0.10.0 - 2026-11-09

### 新增

- **`App` 多窗口运行时（ADR 0007）**：`App` 独占唯一 `EventLoop` 与线程级 `IMessageLoop`，窗口只是注册项；`App.create_window()` 默认立即打开，`App.run()` 驱动所有窗口，`App.quit()` 统一退出。
- **应用级托盘**：`App.bind_tray()` 单图标 + 多窗口菜单；`Window.bind_tray()` 在 App 内复用同一图标，关闭非最后绑定窗口不隐藏。
- **`Window.open()` / `Window.is_open`**：打开窗口但不启动消息循环；`Window.run()` 保留为单窗口兼容入口（隐式 App）。
- **`App.attach_window()`**：嵌入式宿主 / headless 测试登记已 attach 的窗口，不创建平台窗口。

### 变更

- **`Window.close()` 只清理自身**：不再停止进程消息循环；最后一个窗口的退出由 `App` 的 `quit_on_last_window_closed` 策略处理。
- **组件归属改为树解析**：`Component.get_root_window()` 使用 mount 缓存 + `parent` / `logical_parent`；未挂载返回 `None`。
- **renderer 所有权**：默认 renderer 归窗口，close 顺序为 `cleanup(hwnd)` → 平台窗口销毁 → 自有 renderer `shutdown()`；注入 renderer 归调用方。
- **Windows 窗口类生命周期**：`WindowsWindowManager.cleanup()` 在无存活窗口时注销窗口类，避免下一轮复用已释放的 WndProc。

### 移除（0.10 破坏性）

- 删除 `get_current_window()` / `set_current_window()` 与 `core/current_window.py`；使用 `get_active_window()` / `get_current_app()`，组件归属走树解析。迁移见 `docs/MIGRATION_0.10.md`。
- 已挂载组件跨窗口 `add_child` / `insert_child` 抛 `ValueError`（需卸载后重建）。

## Unreleased

（O6 文档 / O7 发布检查进行中）

### 多窗口复审整改（2026-11-09）

- **托盘激活恢复最小化窗口**：`App._activate_window()` 统一「恢复 → 显示 → 聚焦」流程；最小化窗口经托盘菜单 / 双击图标激活后不再保持最小化（`SW_SHOW` 本身不恢复最小化状态）。
- **active window 按 MRU 回退**：`App` 维护最近使用顺序（窗口获得焦点时更新，注册 / 注销时清理）；关闭 active window 后选择 MRU 中下一个存活窗口，而不是最后注册窗口。全部关闭后 `active_window` / `get_active_window()` 同步为 `None`。
- **shutdown 后 API 守卫**：`App.create_window()` / `attach_window()` / `bind_tray()` / `show_tray()` / `hide_tray()` 在 App 已 shutdown 时抛 `RuntimeError`，避免产生“窗口已显示但消息循环已停止”的僵尸窗口。
- **单活动 App 约束（行为变更）**：一个进程 / 线程只允许一个未 `shutdown` 的 `App`；构造第二个 `App` 抛 `RuntimeError`（原为 warning 后覆盖 current app）。前一个 App shutdown 后允许重建。
- **窗口初始位置 / 自动级联**：`Window` 与 `App.create_window()` 新增 `x` / `y` 参数，`open()` 时应用平台窗口位置；未指定时按 30px 步长自动级联，避免多窗口完全重叠。
- **托盘菜单标题刷新**：`Window.title` 变化时，若 App 已配置托盘，立即调用 `refresh_tray_menu()`，菜单不再显示旧标题。
- **托盘显示 / 隐藏入口**：新增 `App.show_tray()` / `App.hide_tray()`（幂等，未配置返回 `False`）；`App.bind_tray(show=False)` 之后 `Window.bind_tray()` 会在图标未显示时按需显示。
- **`close_all()` 运行中退出语义**：运行中调用 `App.close_all()` 与逐个关闭窗口语义一致——`quit_on_last_window_closed=True` 时停止事件循环并走正常退出；`False` 时保持驻留，需显式 `quit()`。
- **测试**：新增 `tests/ui/test_app_window_isolation.py`（双窗口浮层 / 服务 / 主题 / 焦点隔离）、`tests/platform/windows_gui/test_tray_activation.py`（真实后端恢复最小化）、`tests/platform/windows_gui/test_frame_isolation.py`（真实双窗口帧调度 / 最小化隔离）；补充 MRU 回退、shutdown 守卫、位置级联、托盘标题刷新与显示入口、`close_all()` 退出策略用例。
- **文档与清理**：README / AGENTS §24 / `docs/MIGRATION_0.10.md` 同步上述约束与入口；删除已完成的复审任务清单 `TODO.md`。

### 新增

- **选择器支持直接键入（含输入法，面板实时联动）**：`DatePicker` / `TimePicker` / `DateTimePicker` 的触发器改为可编辑 `Input`，可聚焦后按 `format` 直接键入日期时间（中文输入法组合与全角数字 / 标点经 NFKC 归一化）。键入过程中合法值实时写回并联动面板（月历切换浏览月份与选中高亮、时间列选中与滚动），与 AntD 行为一致；Enter / 失焦规范化显示，非法输入回退到上次有效值；Esc 回滚到编辑前的值与面板状态。点击输入框/面板之外的任意区域会移除输入焦点（面板打开时经浮层外点路径同效），点击面板本身保持焦点；面板打开时点击输入框不会关闭面板，光标移动到点击位置（浮层锚点点击放行）。面板选择行为不变，且会覆盖未提交草稿。
- **窗口级命令式浮层服务**：`window.modal.show(child=...)`（裸模态，`modal` 层）、`window.drawer.open(child=..., direction=...)`（抽屉，`modal` band）、`window.fullscreen.enter/exit/toggle`（单实例复用，`fullscreen` 层）；与 `window.dialog` 一起构成唯一的命令式浮层入口。
- **Message 服务补齐关闭回调与统一关闭入口**：`window.message.show/success/warning/error/info` 新增 `on_close`（条目真正移除后回调一次，覆盖自动关闭、手动关闭、`clear()` 与等待队列移除）；新增 `close(id 或 MessageItem) -> bool`，`close_message(id)` 保留为按 id 兼容入口。

### 变更

- **默认主题切换为 Ant Design v6 色板（0.9 破坏性）**：默认种子改为 `#1677ff` / `#52c41a` / `#faad14` / `#ff4d4f`（`info` 同 `primary`）；色板算法移植 `@ant-design/colors` v8 与 AntD `darkAlgorithm`，`Theme` 暴露 AntD map token（`X_bg` / `X_bg_hover` / `X_border` / `X_border_hover` / `X_hover` / `X_active` / `X_text*`），`primary_bg` 改为 AntD `colorPrimaryBg` 语义；暗色主题 `color_bg_base` 默认 `#000000`。EP ramp（`X_lightN` / `X_dark2`）已删除。详见 `docs/MIGRATION_0.9.md`。
- **组件级 token 覆盖（新增）**：`SeedTokens(components={...})` 支持按组件覆盖颜色与尺寸/间距，优先级「实例参数 > 组件覆盖 > size 档位 / 类型默认」；未知组件 / key / 类型抛 `ValueError`。
- **浮层 z 序改为条目插入序（ADR 0005，破坏性）**：绘制 / 命中 / 焦点 / 视觉组顺序统一由 `_OverlayRecords._entries`（底 → 顶）决定；新 `adopt` / `show()` / 服务新增条目追加到栈顶，同一时刻后触发的在上。层名（`loading` / `modal` / `message` / `notification` / `popover` / `tooltip` / `fullscreen`）降级为语义预设，只提供默认 `barrier` / `focus_trap` 与布局约束，**不再决定 z 序**。`handle.to_front()` / `to_back()` 改为全局（跨层）生效。
- **显示即置顶**：`OverlayComponent.show()` / 动画浮层 `show()` / 已采用条目重复 adopt / `Message.append_item` / `Notification.add_item` / `LoadingService.show` 把条目移到栈顶（已在栈顶时零开销早退）；`notification` 与 `message` 谁后触发谁在上，`loading.show()` 可盖过已打开的 modal。
- **视觉组改为每条目 token**：DComp 分层渲染的视觉组从「一个命名层一个 token」改为「一个可见条目一个 token」（token = 条目根组件自身）；隐藏 / release 条目不声明 token，表面由渲染器回收；嵌套宿主条目随外层内容绘制并归 `BASE_LAYER`。
- **`barrier` / `focus_trap` 条目化**：由层整体拦截改为逐条拦截——barrier 条目只遮挡其下方（插入序更早）的条目与内容；`focus_trap` 取最靠上的可见 barrier + trap 条目限制 Tab 范围。
- **Message 服务时长单位统一为秒（破坏性）**：`window.message.duration` 与 `show(duration=...)` 从毫秒改为秒，与 `window.notification` 及动画/延迟类 API 一致；`0` 表示不自动关闭（0.7 `Message` 组件的毫秒值需除以 1000）。`MessageItem` 默认时长同步为 `3.0` 秒。
- **UI 时间参数统一为秒（破坏性）**：`Carousel.interval` 从毫秒改为秒（默认 `3000` → `3.0`，调度 timer 时在边界 ×1000）；主题 `duration_fast/base/slow/slower` 从 `100/200/300/400` 改为秒值 `0.1/0.2/0.3/0.4`，与 `AnimationController` 一致。`TimerManager` / 平台 API 继续使用毫秒并保留 `_ms` 后缀（约定见 AGENTS.md §8.6）。
- **表单组件绑定值参数命名统一（破坏性）**：`Switch.value` → `Switch.checked`（布尔勾选态与 `Checkbox` / `Radio` 对齐）；`Input.text` → `Input.value`（任意值绑定统一）。属性访问同步改名（`switch.checked` / `input.value`），不提供别名。
- **浮层外点判定改为「面板 ∪ 锚点 = inside」（rc-trigger 语义）**：`handle_overlay_outside_press` 依据 `entry.placement.anchor_rect()` 放行锚点（触发器）内的点击，不再消费事件；Select / Menu / Popover 等锚定浮层由触发器自身处理点击（Select 再点关闭、Popover 切换开合）。`Popover` 的触发器 `MOUSE_DOWN` 改在捕获阶段处理，避免子组件（可选文本等）吞掉事件导致无法切换。
- **浮层外点默认放行（`consume_outside_press`，交互变更）**：`dismiss_on_outside_click` 关闭浮层后，同一击继续路由到下层组件（对齐 Flutter `consumeOutsideTap=false` 与 rc-trigger），Select / Menu / Popover / Picker 关闭后可直接激活下层控件，无需再点一次。需要吞掉外点时传 `consume_outside_press=True`（`show_overlay` / `OverlayHost.adopt` / `Overlay` / `OverlayComponent.overlay_consume_outside_press` / 服务 adopt）；barrier 条目仍按命中协议拦截下层。

### 行为变化（浮层 z 序，ADR 0005）

- `window.overlays` 顺序 = 条目插入序（底 → 顶），不再按层名分组；跨层后显示的浮层在上。
- `tooltip` / `popover` 失去"永远最上"的保证：后显示的浮层（如 dialog / message）会盖过它们；需要时显式 `to_front()`。
- 同层多个条目的 barrier 从「整层拦截」变为「逐条拦截」：同层上方非 barrier 条目不会被下方 barrier 条目遮挡，反之亦然。
- `loading` 不再固定位于 `modal` 之下：`loading.show()` 在 modal 之后触发时显示在其上并遮挡其交互。

### 移除

- **删除 EP ramp 与旧间距别名（0.9 破坏性）**：`Theme` 上的 `X_light3/5/7/8/9`、`X_dark2`（30 个）、`error_bg_active`、`border_light`、`padding_*` / `margin_*` 全部删除（公开属性 244 → 204）；`SemanticVariants.light3/5/7/8/9` / `dark2` 同步删除。替代关系见 `docs/MIGRATION_0.9.md` §4。
- **组件专属 token 归位（T12b）**：删除 `Theme.default_*`（12 个）、`tag_height*` / `tag_close_size`、`alert_padding_v/h`（公开属性 204 → 186）；Button 默认矩阵内置于 `ButtonColors`，Tag/Alert 尺寸/间距走 `components={"Tag"/"Alert": {...}}`。`Text` 默认文字色改用 `text`。
- **控制组件尺寸 token 归位（T12c）**：删除 `checkbox_size*` / `radio_size*` / `switch_*` / `slider_*` / `rate_*` / `progress_*` / `avatar_size*` / `pagination_item_size*` / `tabs_tab_height*` / `option_height*` / `time_column_width*`（公开属性 186 → 138）；默认值移入 `ui/_metrics.py`，覆盖走 `components={"<组件>": {...}}`。
- **其余组件 token 归位（T12d）**：删除 `menu_item_height` / `tree_indent` / `badge_dot_size` / `tabs_indicator_height` / `transfer_*` / `modal_width` / `drawer_width` / `notification_width` / `message_top` / `tooltip_padding_*` / `popover_padding_*`（公开属性 138 → 124）；`Theme` 不再持有组件专属扁平尺寸 token。
- **移除 `OverlayHost.set_layer_order()`**：层顺序不再影响 z 序，无需该 API；调整顺序用 `handle.to_front()` / `to_back()` 或重新 show（显示即置顶）。不提供兼容 shim。
- **删除 `Dialog.info/success/warning/error/confirm/create` 命令式 classmethod**：改用 per-window 服务 `window.dialog.*`（补齐 `success` / `warning` / `error` / `create`，支持 `**dialog_kwargs` 透传）；`ui/overlay/component.py` 的 `resolve_command_window` 一并删除，命令式浮层不再依赖 `get_current_window()`
- **删除命令式裸模态 `show_modal`**：改用 per-window 服务 `window.modal.show(child=...)`（`modal` 层，关闭后延迟自动销毁）；`tiny_gui.ui` / `tiny_gui.ui.feedback` 的导出同步移除
- **异步数据层移出核心 API**：删除 `create_resource` / `Resource` / `ResourceControls` / `ResourceState` / `suspense_scope`（`core/resource.py`）与 `Suspense` 控制流组件，`tiny_gui` 顶层 / `tiny_gui.core` / `tiny_gui.ui` 导出同步移除；响应式系统保持同步、主线程独占语义。`ErrorBoundary`（同步异常边界）与 `run_in_background`（通用后台任务）保留。`demo_fetch_app` 及其专属测试删除，示例冒烟清单同步（83 个演示）
- **仓库清理：移除 `TODO.md`**：E 批次 14 项（E1–E9、E10a–E10c、E11、E12）已完成并通过验收，实施拆解与偏差记录归档到 git 历史；ADR 0004 / `GUIDE_overlay.md` / `MANUAL_VERIFICATION_WINDOWS.md` / `test_real_backend.py` 中的指向引用同步修复
- **移除 `Dynamic` 控制流组件**：`Dynamic` 及其顶层 / `tiny_gui.ui` / `tiny_gui.ui.control_flow` 导出删除。类型响应式切换改用 `Show(when=..., keyed=True, builder=lambda cls: cls(**props))` 或 `Switch`+`Match`，重建语义（切走销毁、切回新建）不变。`demo_dynamic` 及其专属测试删除，示例冒烟清单同步（82 个演示）

### 修复

- **window.loading 遮罩全黑且吞掉标语**：`_LoadingView.render` 误把已是 0–255 的 `bg_mask.a` 再乘 255，alpha 被钳制为不透明黑；改为直接使用 token alpha（`blocking=False` 时 ×0.7），标语固定用 `theme.white` 在深色遮罩上可读
- **window.loading 无文本 show 沿用旧标语**：`show()` 每次按本次 `text` 更新标语（`None` = 无标语），「加载中…」不再残留在后续无文本加载中
- **window.loading 默认改为阻塞交互**：`show()` 默认 `blocking=True`（条目 barrier 拦截命中/焦点，与 `loading` 层默认一致），视觉提示场景传 `blocking=False`；修复遮罩显示时底层按钮仍可悬停/点击的问题
- **Carousel 在已有窗口时构造崩溃**：`__init__` 先赋值 `interval` 再赋值 `autoplay`；`_start_autoplay` 增加 `_is_mounted` 守卫，构造期不再向当前窗口注册定时器，`mount()` 启动 / `unmount()` 停止的契约不变（E1）
- **fetch/resource 演示的后台线程边界**：`fetch_flaky` 提为模块级函数，故障标志改为 resource 的 `source`，fetcher 只依赖入参、不再在后台线程读取 Signal；ErrorBoundary 示例恢复「初始拉取成功 → 注入故障 → 重试恢复」的真实行为（E2）
- **demo_overlay_host dispose 后无法再次显示**：增加 `_new_notice` / `_new_tip` 工厂与 `_overlay_for` 惰性重建，dispose 清空实例引用；「显示 → close → 显示」保持同一实例，「显示 → dispose → 显示」创建新实例（E3）
- **演示在默认 GBK 控制台崩溃**：`demo_reactive` / `demo_router` / `demo_event_priority` / `demo_button` 的 print 字面量与执行日志 emoji 改为 ASCII 标记（`[OK]` / `[!]` / `->` / `*` 等），GUI Text 中的 emoji 保留；新增 AST 静态编码测试扫描全部示例的 print 字面量（E4）
- **demo_index 重复 key**：「修改第一项」改为递增编号（`★ 更新 #n`），补充「For 默认 key 为列表值，需唯一」的说明；新增点击序列测试（无重复 key 警告、行数保持 4）（E5）
- **演示文案与实现对齐**：`demo_responsive` 的 `MediaQueryPanel` 改为在 `on_mount` / `on_window_resize` 经 `MediaQuery.of()` 读取尺寸与断点（窗口级 `on_resize` 无组件上下文，保留 `MediaQueryData` 手动快照并注释用途）；`demo_button` / `demo_message` 的 `__main__` 与面板文案改为当前 API（`size` 档位 / `close_message`）。`Window._notify_resize` 调整为**先同步 `MediaQueryData` 再通知回调**，组件 resize 钩子内 `MediaQuery.of()` 读到本次新尺寸（内部顺序调整，公开 API 不变）（E6）
- **fetch/resource 演示的资源 owner**：`demo_fetch_app` / `demo_resource` 新增 `ResourceHost(Column)`，resource 改在 `on_mount` 中创建（owner 随组件生命周期，卸载自动 dispose，重复 mount 不重复创建）；消除 `[RESOURCE] ... 无 owner` 警告（E7）

### 示例

- **示例统一 0.8 枚举命名**：`demo_router_overlay_owner` / `demo_dialog` / `demo_message` / `demo_notification` 改用 `ComponentType`，`demo_popover` / `demo_tooltip` 改用 `OverlaySide`；框架保留的旧别名不再出现在示例中（E8）
- **demo_message 同步秒制时长与关闭 API**：自定义时长文案改为秒（`0` = 不自动关闭），手动关闭示例改用 `close()` 并演示 `on_close` 回调
- **示例补齐窗口工厂**：5 个 `main()` 型演示（animation_declarative / animation_explicit / lifecycle / router_declarative / router_overlay_owner）抽出 `create_demo_window()`；`demo_context` / `demo_fetch_app` / `demo_todo_app` 增加 `create_demo_window()` 包装；`demo_timer_api` 补工厂并修复一次性定时器卸载后未取消（E9）
- **demo_overlay_host 补齐浮层高级 API**：`OverlayPlacement` 锚定浮层（四方向切换 / flip / clamp）、`dismiss_on_outside_click=True`、`handle.to_front()` / `to_back()` 层内 z 序（E10a）
- **demo_list_view 补齐滚动能力**：新增 `ScrollController` 章节（`jump_to` / `animate_to` / `scroll_to_end` / `on_scroll`）与独立 `Scrollbar` 章节（`scrollbar_mode="never"` + 手动同步 `scroll_offset` / `max_scroll` / `viewport_size` / `content_size`，滚轮与拖拽均生效）（E10b）
- **demo_lifecycle 补齐 create_root**：新增 `RootScopePanel`，演示 `create_root` 内 effect / `on_cleanup` 的清理顺序（effect → root）与 `dispose_root()` 幂等、卸载兜底（E10c）
- **新增 demo_theme**：内置 light/dark 切换；`SeedTokens` → `Theme(seeds)` → `theme_manager.register` → `set_theme`；`overrides` 覆盖 `bg_container` / `border_radius_sm`（E10c）

### 测试

- **浮层插入序与每条目视觉组矩阵**：新增 `tests/ui/overlay/test_z_order_insertion.py`（notification → message / message → notification / modal → loading / tooltip → dialog / release 再 show / to_front·to_back 跨层 / 命中与焦点顺序 / focus_trap 范围）与 `tests/ui/overlay/test_entry_visual_tokens.py`（token 列表 = BASE + 可见条目 / 隐藏与 release 回收 / 嵌套宿主归因 / message 动画仅标脏自身 token / 换层不改变 z）；原有层序断言同步改为插入序（全量 5940 passed）。
- **示例冒烟矩阵纳入 pytest**：83 个演示导入、77 个窗口型演示 headless 构建（2 帧 + 事件处理 + 浮层/定时器清理断言）、76 个演示逐按钮点击 smoke（`demo_click_smoke` 标记，可 `-m 'not demo_click_smoke'` 跳过）；清单与 `examples/**/demo_*.py` 磁盘扫描校验，新增/删除演示漏登记会失败（E9 / E10）
- **Message 服务契约用例**：覆盖 `close(id/item)` 返回值、`on_close`（退出动画结束 / pending / `clear()`）、`duration=0` 不自动关闭、窗口关闭不触发用户回调；既有毫秒时长用例同步改为秒

### 0.8 架构收敛（冗余概念清理）

- **C2 控制流 `Switch` 文档说明（不改名）**：
  - 顶层 `tiny_gui.Switch` 为控制流组件；表单开关显式导入 `from tiny_gui.ui import Switch as FormSwitch`
  - README / AGENTS / 顶层 docstring 同步；导出面不变
- **C3 Padding/Container 约束计算共享**：
  - 新增 `ui/layouts/_insets.py`：`normalize_insets` / `deflate_constraints` / `inflate_size`
  - `Padding` 与 `Container` 的 padding / margin 归一化与约束收缩、尺寸膨胀统一走 helper；继承关系与 shrink-wrap / fill 语义不变
- **C1c Notification 策略移入 Service**：
  - `Notification` 视图保留条目渲染、hover/关闭按钮命中与布局；`add_item` / `remove_item` 只做低层增删
  - `NotificationService` 持有 `max_count`、自动关闭定时器与条目移除回调；`on_dispose` 只清理服务持有的定时器
  - 删除组件内 `max_count` 配置、`_schedule_auto_close` 与 `timer_manager` 直接依赖
- **C1b Message 策略移入 Service**：
  - `Message` 退化为纯视图：`append_item` / `remove_item` / `clear` / `items`，只保留渲染、布局与进出场动画
  - `MessageService` 持有 id 计数、`max_count` / `duration` / `default_closable` 配置、等待队列、自动关闭定时器与 `clear()`
  - 删除组件级 `show/success/error/.../close_message`、`_set_overlay_visible`、`_cached_message_components` 并行列表；条目部件改走 `add_child/remove_child`
  - `window.message.*` 行为不变；新增 `MessageItem` 公共导出（`tiny_gui.ui`）
- **C1a 统一 Message/Notification 条目模型**：
  - 新增 `ui/feedback/_items.py`：`TransientItem`（type/duration/timer_id/visible/on_close）+ `MessageItem`（content/动画/部件/几何）+ `NotificationItem`
  - `Message` 内部由 `List[dict]` 改为 `List[MessageItem]`；`active_messages` / `pending_messages` 元素改为属性访问
  - `NotificationItem` 迁入 `_items.py`，`feedback.notification` 保持 re-export（导入路径不变）
- **B6 Layer 名称收敛**：
  - `DEFAULT_LAYERS` 纳入 `fullscreen`（7 层）；删除 `LAYER_BAND_ORDER`
  - 新增 `LAYER_ALIASES`（`dropdown` / `fixed` / `sticky` → `popover`）：宿主入口解析，不产生独立层；同名层共享 z 序
  - `Select` / `Picker` / `Menu` 默认层改为规范名 `"popover"`；`Fullscreen` 的 `"fullscreen"` 成为默认层
  - 层默认表删除旧键；新增别名解析 / 同层顺序 / `set_layer_order` 规范化测试
- **B5 宿主查询面收敛**：
  - `OverlayHost` 用户面只保留 `of / contains / layer_for / is_overlay_component`、层管理、`adopt/release/dispose` 与 `active_overlay_components`（`window.overlays` 依赖）
  - `entries / entry_count / get_entry / get_render_list / content_components / visual_layers` 下沉为 `_entries / _entry_count / _get_entry / _get_render_list / _content_components / _visual_layers`
  - 框架内部（`window` / `window_pipeline`）与白盒测试迁移；新增公开面/内部面契约测试
- **B4 Tooltip/Popover 共享锚定气泡基座**：
  - 新增 `ui/feedback/_anchored_bubble.py`：`_AnchoredBubbleBase`（放置描述 / 解析方向 / 箭头尖端 / `paint_bounds` / 命中透明）+ `build_bubble_path`（圆角面板 + 箭头轮廓）+ `wrap_text`
  - `_TooltipBubble` / `_PopoverBubble` 删除重复的 placement、箭头路径与换行代码；触发方式与内容排版保留在各自组件
  - 新增 14 个 characterization 用例（四方向 / 翻转 / 夹取 / 箭头边界 / 外点关闭 / 响应式 open）
- **B3 Dialog/Modal 共享遮罩基座**：
  - 新增 `ui/feedback/_modal_surface.py`：`render_mask`（alpha 随动画进度）/ `layout_centered_panel`（浮层居中 / inline shrink-wrap）/ `point_in_panel`（面板命中）
  - `Dialog` / `Modal` 删除重复的遮罩绘制、居中布局与命中计算；遮罩关闭策略保留在各自组件
  - 新增 14 个 characterization 用例（alpha / 居中 / resize / 命中 / 遮罩点击），行为不变
- **B2 命令式 API 统一返回 `OverlayHandle`（方案 B）**：
  - `Dialog.info/success/warning/error/confirm/create` 与 `show_modal` 统一返回 `OverlayHandle`（组件用 `handle.component`）
  - 内部改经 `window.show_overlay(...)` adopt + 挂载 + 显示，`owner` 固定为窗口；`layer` 从 kwargs 提取（默认 `"modal"`）
  - 关闭路径统一：`handle.close()`（release）与 `component.hide()` 均触发延迟自动销毁
- **B1 浮层生命周期动词/状态统一**：
  - `OverlayComponent` 删除 `close()` / `toggle()` / `is_open()`：显隐只用 `show()` / `hide()` / 声明式 `open`；出层用 `OverlayHandle.close()`（release）
  - `Message.close(id)` / `MessageService.close(id)` 改名为 `close_message(id)`
  - `OverlayHandle.is_open` 语义修正为「组件可见」（与 `component.visible` 同源，含退出动画帧）；新增 `is_adopted` 表示「仍在宿主层内」；`repr` 同时显示两者
  - 测试 / 示例 / 文档全部迁移；新增 B1 动词契约用例
- **A8 `OverlayComponent` 迁入 `ui/overlay/`**：
  - 新增 `ui/overlay/component.py`，承载 `OverlayComponent` / `_AnimatedOverlayBase` / `COMMAND_DESTROY_DELAY_MS` / `resolve_command_window` / `destroy_component_from_window` / `schedule_overlay_destroy`；`ui/overlay` 不再反向依赖 `ui/feedback`
  - `ui/feedback/_overlay_base.py` 兼容 re-export 已移除；公共面 `from tiny_gui.ui import OverlayComponent` 不变
  - 新增导入方向契约测试（AST 静态检查）并更新 `GUIDE_implementation_patterns.md` §13
- **A10 层默认表去重**：
  - 新增 `ui/overlay/_defaults.py` 作为 `LAYER_BARRIER_DEFAULTS` / `LAYER_FOCUS_TRAP_DEFAULTS` 唯一来源
  - 删除 `_OverlayRecord.LAYER_OPAQUE_DEFAULTS` 副本与未知层名校验分支；公共导出名不变
- **A2 `Center` 并入 `Align`**：
  - `Center` 改为 `Align(alignment=CENTER)` 的便捷子类，删除约 60 行重复布局代码；公开名与行为不变
  - 新增 Center/Align 布局等价性参数化测试
- **A3 `Visible` 并入 `Show(keep_alive=True)`**：
  - `Show` 新增 `keep_alive` 参数：条件为假只隐藏主分支（保留实例与状态，布局收缩为 0），恢复时复用；与 `fallback` 互斥
  - `Visible` 改为 `Show` 的薄包装（多 children 由 Column 承载），删除自有布局实现；公开名与行为不变
  - 新增 keep_alive 专项测试（身份保留 / 布局收缩恢复 / 互斥校验 / 卸载清理）
- **A4 方向枚举统一 `OverlaySide`**：
  - `OverlaySide` 移入 `ui/enums.py`；`TooltipPosition` / `PopoverPosition` 变为类型别名（成员值不变）
  - Popover/Tooltip 删除 `position.value` → `OverlaySide` 的翻译层，直接使用枚举
- **A5 状态枚举统一 `ComponentType`**：
  - `ComponentType` 新增 `CONFIRM`；`MessageType` / `DialogType` 变为类型别名（成员值不变）
  - 枚举遍历会看到 `DEFAULT/PRIMARY/CONFIRM` 等额外成员，`isinstance` 对所有 `ComponentType` 成员成立
- **A6 Dialog 细节清理**：
  - 删除重复的 `default_layer` 赋值；构造参数 `width=` 改名为 `dialog_width=`（旧参数抛 `TypeError`）
  - `dialog_type` 保留为 `type` 的旧别名；新增 Dialog 参数契约测试
- **A7 Message 遗留接口清理**：
  - 删除 `get_window_manager` / `_create_message_components` / `all_children` 重写
  - 删除 `Message.spacing` / `Message.closable` 别名属性（构造参数不变，内部改用 `message_spacing` / `default_closable`）
- **A9 icons 取消星导出**：
  - `ui.display` 不再星导出 394 个图标工厂；`display.__all__` 只含组件名，`display.Tag` 明确为组件
  - 图标统一从 `tiny_gui.ui.display.icons` 导入；新增 icons 命名空间契约测试
- **A11 删除 `Event.get_data()`**：
  - 事件数据只保留类型化属性（`event.mouse/key/window/focus/scroll/drop/dpi/monitor`；`CustomEvent.custom_data`）
  - 框架、示例与测试全部迁移，`rg "get_data\(\)"` 无结果
- **A12 收缩 `core.__all__`**：
  - 移除 `bind` / `SchedulerBinding` / `EventLoop` / `FocusManager` / `TimerManager` / `AnimationManager` / `Animatable` 等 11 个内部机械（模块属性与显式导入保留）
  - `__all__` 只列用户原语；新增 core 导出面契约测试
- **A13 `palette.alpha/mix` 退出公共导出**：
  - `theme.__all__` 移除 `alpha` / `mix`（`generate_palette` / `generate_neutral_palette` 保留）
  - 颜色工具统一到 `Color.with_alpha` / `Color.mix`；新增 theme 导出面契约测试
- **A1 删除 `Portal`，顶层导出 `Overlay`**：
  - 删除 `tiny_gui.Portal` / `tiny_gui.ui.Portal` / `tiny_gui.ui.control_flow.Portal`；顶层 `tiny_gui.Overlay` 可用
  - 测试迁移为 `test_overlay_declarative.py`（显式 `layer="modal"`），等价性覆盖合并；文档与 ADR 0004 补充注记

- **AGENTS.md 重写（O6.1）**：
  - §1 分层：`OverlayHost` 是窗口唯一内容根；内容 `BaseLayer` + 有序命名层，条目元数据私有
  - §9 新增「树的双重身份」：布局/命中/悬停走 `parent`，事件/context/owner 走 `logical_parent`；barrier/焦点/Tab/外点关闭规则
  - §13 整节重写为浮层宿主与组件：目标模型、公开 API、生命周期契约、窗口级服务、禁止项
  - §20 增加浮层公开导入清单与旧符号禁令；检查清单/陷阱表同步；门禁基线更新为 202 文件 / 5411 passed

- **文档定稿（O6.2）**：
  - `GUIDE_overlay.md` 定稿：模型图、layer/z 序、命令式/声明式、服务作用域、生命周期、事件/焦点、`OverlayPlacement`、常见错误
  - `GUIDE_rendering.md` 更新为「每个活动命名层一个视觉组、层内多条目共享」；`GUIDE_event.md` 新增「命中路径 vs 传播路径」与 `local_x/local_y` 契约
  - `GUIDE_implementation_patterns.md` §13 重写为 OverlayComponent/OverlayHost/命名层模型；`README` 浮层与服务章节、导入源示例同步

- **示例迁移（O6.3）**：
  - `demo_overlay_host.py` 覆盖命令式 / 声明式 `Overlay` / 四类窗口服务 / 嵌套宿主 / Select 共存
  - Dialog 示例去掉 `add_child(dialog)`（单组件惰性 adopt）；Message / Notification 示例改用 `window.message` / `window.notification`
  - 新增 headless 示例冒烟测试（4）；门禁：ruff 0 / mypy 0（202 文件）/ pytest 5415 passed, 18 skipped

- **ADR 状态与文档索引（O6.4）**：
  - ADR 0004 标记「0.8.0 已实施完成」并补实施/验证入口；ADR 0002 superseded 注记更新
  - 新增 `docs/adr/README.md`（0001–0004 索引与当前浮层入口）；README 目录树、AGENTS 文档索引同步
  - 修复 `GUIDE_windows_gdi_emoji.md` 两处 `font_fallback.py` 死链；本地 Markdown 链接检查 0 死链

- **全量门禁与真实后端回归（O7.1）**：
  - headless：ruff 0 / mypy 0（202 文件）/ pytest **5415 passed, 18 skipped**（27.6s）
  - `pytest --windows-gui`（DComp + 真实窗口）：**5422 passed, 11 skipped**，退出码 0
  - 30 个真实后端/窗口/渲染契约用例单独运行全通过；skip 均为 D2D/DPI/opt-in 环境限制，无失败掩盖；无新增 `time.sleep`

- **性能基线与浮层专项（O7.2）**：
  - 新增基准 `S13_overlay_burst_100`（100 浮层 adopt/release 突发）、`S14_nested_host_5`（5 层嵌套宿主）、`S15_anchored_scroll_200`（锚定浮层滚动跟随）
  - 对照重构前基线 139 指标 10% 阈值 0 回归：S1 -1.6%、S3 -1.8%（布局 P95 -10.2%）、S9 -0.7%、S11 -21.9%、S12 +1.1%
  - `benchmarks/baseline.json` 刷新为 0.8 基线（含新场景）；S13 峰值内存 6.6MB（100 个保留层）

- **生命周期 / 泄漏 / 路由 / 服务回归（O7.3）**：
  - 新增 `tests/ui/lifecycle/test_overlay_leak_regressions.py`（11）：adopt/release/re-adopt、dispose 幂等、Overlay remount、路由页面级/shell 级、窗口 close 清理、焦点/捕获/hover 校正、嵌套 owner 级联、服务重复调用、GC 回收
  - 全部用例确定性事件驱动，无 `time.sleep`；门禁：pytest 5426 passed, 18 skipped

- **发布检查与手动 Windows 验证（O7.4）**：
  - 版本 0.8.0 / CHANGELOG / MIGRATION_0.8 / ADR 索引 / 文档链接最终检查通过（本地死链 0）
  - headless：ruff 0 / mypy 0（202 文件）/ pytest **5427 passed, 18 skipped**；`--windows-gui`：**5434 passed, 11 skipped**
  - 真实 DComp 窗口像素/截图验证：浮层层级、release 无残影、Dialog 遮罩透明度、ESC 关闭、resize、服务渲染；6 个示例真实窗口运行无崩溃
  - 发现并修复 Dialog 遮罩 alpha 双乘 255（独立 `修复：` 提交）；硬件交互残留项记录于 `MANUAL_VERIFICATION_WINDOWS.md` §4.3

## 0.8.0 (2026-10-25)

> **BREAKING RELEASE**：浮层模型重构（O0–O5）。升级步骤与旧→新对照见
> [docs/MIGRATION_0.8.md](docs/MIGRATION_0.8.md)。
>
> 删除的公开面：`ContentStack` / `ContentEntry` / `OverlayManager` /
> `window.content_stack` / `window.overlay_manager` / `hide_overlay` /
> `dispose_overlay` / `_OverlayComponentBase` / `_overlay_layer_name`。
> `Dialog` 改为单组件；`Message` / `Notification` 推荐用窗口服务；
> `window.children` 变为纯内容区视图（浮层用 `window.overlays`）。

- **浮层重构准备（O0）**：
  - `docs/adr/0004-overlay-order-authority.md` 定稿为「已采纳」：一棵声明树 + `OverlayHost` 组件 + `layer=` + `logical_parent` + 窗口级服务；`ContentStack` / `ContentEntry` / `OverlayManager` 公开面在 0.8 删除；ADR 0002 标注 superseded
  - 新增 `characterization` pytest marker 与 117 个行为基线用例（z 序、barrier 三态、焦点遮挡、外点关闭、owner 级联、placement、出栈复用/dispose、Message/Dialog 生命周期、视觉组脏区归因）；O5 迁移时改写而不是绕过
  - 新增浮层专项基准 `S11_overlay_toggle_50/100`（保留层轮换开关）与 `S12_message_burst_100`（消息突发）；刷新 `benchmarks/baseline.json`（2026-10-25，headless）；复现命令见 `TODO.md` O0.2
  - 新增 `tests/ui/overlay/test_public_api.py` 公开 API 契约（6 通过 + 21 严格 xfail）：`Overlay` / `OverlayHost` / `Overlay.of` / `Component.layer` / `OverlayHandle.to_front/to_back` / 窗口服务 / 旧公开面移除；实现完成后 XPASS 强制移除标记
  - 新增 `docs/GUIDE_overlay.md` 草稿（0.8 目标 API：layer= / Overlay / OverlayHost / 句柄 / 服务 / 生命周期 / 事件焦点），O6.2 定稿
  - 门禁：ruff 0 错误 / mypy 0 错误（195 文件）/ pytest 5274 passed, 18 skipped, 21 xfailed

- **声明父/宿主父分离（O1.1）**：
  - `Component` 新增只读 `logical_parent`（未采用时回退 `parent`）与 `logical_children`；采用只改宿主父，声明关系保留
  - 事件捕获/冒泡与 `context` 查找改沿 `logical_parent`：声明在页面里的浮层内部事件可冒泡回页面 handler，晚到子组件可读取声明处 Provider
  - 布局 / 绘制 / 命中 / 绝对坐标 / 悬停 ENTER-LEAVE 仍沿 `parent`；`logical_children` 只读、不驱动 layout/mount/unmount
  - `OverlayManager` 采用时记录声明者（已有声明 > 采用前父组件 > 显式 owner > Window），销毁/窗口关闭时解除
  - 门禁：ruff 0 错误 / mypy 0 错误（195 文件）/ pytest 5287 passed, 18 skipped, 21 xfailed；基准 52 指标 0 回归

- **浮层宿主组件化与有序命名层（O1.2）**：
  - 新增公开组件 `OverlayHost`（`src/tiny_gui/ui/overlay/host.py`）：内容根 `BaseLayer` + 有序命名层 `OverlayLayer`；`layers=` 可配置（默认 loading/modal/message/notification/popover/tooltip），`set_layer_order()` 直接调整 z 序
  - **z 序唯一来源改为宿主树**：层顺序 + 层内子节点顺序；布局/绘制/命中/`visual_layers()` 不再读 `ContentStack.entries`
  - 一个命名层可有多个浮层条目，每个条目独立 `placement`；一个层一个视觉组 token（空层不声明、隐藏保留条目不声明）
  - 0.7 兼容层名 `dropdown` / `fixed` / `sticky` / `fullscreen` 按 band 优先级惰性插入，Select / Menu / Picker / Fullscreen 行为保持；跨 band 的入栈先后不再改变 z 序（对齐 Ant Design zIndex）
  - 支持嵌套 `OverlayHost`（`OverlayHost.of` 沿 `logical_parent` 取最近宿主），内层浮层只在自身作用域命中/绘制
  - `Window` 只持有 `overlay_host`；`overlay_manager` / `content_stack` 降为只读过渡属性（O5.1 删除）；`OverlayManager` 仅为兼容别名
  - 门禁：ruff 0 错误 / mypy 0 错误（196 文件）/ pytest 5307 passed, 18 skipped, 19 xfailed；基准 52 指标 0 回归（S11 浮层开关 p95 -28%）

- **浮层 adopt / release / dispose 与惰性采用（O1.3）**：
  - `OverlayHost` 新增统一动词 `adopt()` / `release()` / `dispose()`（幂等、可重入）与 `OverlayHandle`（`close` / `dispose` / `to_front` / `to_back`）
  - 惰性采用：声明但未显示的浮层不再占层，`show()` / `open=True` 首次调用才 adopt；Modal / Fullscreen / Dialog 内 Modal 走惰性路径，Message / Notification 默认随挂载采用（保持 0.7 语义，服务化在 O3.2）
  - 所有权级联改沿 `logical_parent`：`ContentStack` 删除 `_owners` / `_host_added` / `_attaching` 与 `owner_of` / `dispose_owned_by` / `host_added`；`window.overlay_manager.dispose_owned_by` 由宿主实现
  - `Window.hide_overlay` / `dispose_overlay` / `overlays` 委托宿主；重复 show 保留既有声明者
  - 门禁：ruff 0 错误 / mypy 0 错误（197 文件）/ pytest 5320 passed, 18 skipped, 18 xfailed；基准 52 指标 0 回归

- **命中 / 焦点 / barrier / 事件路径（O1.4）**：
  - 焦点遮挡改按 z 序：内容组件看所有可见 barrier 层，浮层组件只看其上方层与同层更靠上的 barrier 条目；`ContentStack.is_blocked_by_opaque` 委托宿主（独立栈保留回退）
  - 新增 Tab / Shift+Tab 焦点遍历：内容逻辑树在前、浮层按层序；被 barrier 遮挡者不参与；`focus_trap` 层（modal / loading / fullscreen）内 Tab 不逃逸
  - `Modal` 面板内点击不再 `stop_propagation`：页面里声明的 Dialog 内部点击可冒泡到页面 handler 并可被其阻止；遮罩点击行为不变
  - 浮层出现/隐藏/重排后校正焦点与鼠标捕获（沿用 `refresh_overlay_interaction`）
  - 门禁：ruff 0 错误 / mypy 0 错误（197 文件）/ pytest 5335 passed, 18 skipped, 18 xfailed；基准 52 指标 0 回归

- **视觉组与脏区归因（O1.5）**：
  - 视觉组 = 命名层：顺序随层顺序（与入栈先后无关），同层多个浮层共享一个 token；空层/仅保留隐藏实例的层不声明，表面由渲染器回收
  - 脏区归因只认根宿主的命名层：嵌套宿主的层随外层 base 绘制并归因 `BASE_LAYER`（修复嵌套 host 局部重绘漏标）
  - headless 单层 / 分层 / DComp 协议不变；淡出收尾帧仍绘制一次清空表面
  - 门禁：ruff 0 错误 / mypy 0 错误（197 文件）/ pytest 5340 passed, 18 skipped, 18 xfailed；基准复测 0 回归

- **声明式 `layer=` / `Overlay`（O2.1）**：
  - `Component` 新增 `layer` 放置策略（未设置/显式 None/字符串）与 `default_layer`：`layer=None` 内联、`layer="modal"` 首次 open 才采用；`effective_layer` 统一出口
  - 新增 `Overlay(child=..., layer=..., placement=..., barrier=..., dismiss_on_outside_click=...)` 0×0 包装器：`Overlay.of()` 取最近 `OverlayHost`（嵌套 host）；context 保留；child/layer 变化重入；`layer=None` 内联透明
  - `Dialog(layer=None)` 内联渲染、`Dialog(layer="modal")` 浮层渲染；已采用浮层改 `layer=` 时重新采用到新命名层
  - `Modal(layer=None)` 可强制内联；`_overlay_layer_name` 保持 0.7 兼容（O5.2 删除）
  - 门禁：ruff 0 错误 / mypy 0 错误（198 文件）/ pytest 5364 passed, 18 skipped, 13 xfailed；基准 52 指标 0 回归

- **`OverlayHandle` 与命令式 API 收敛（O2.2）**：
  - 唯一 `OverlayHandle`（`component` / `is_open` / `close()` / `dispose()` / `to_front()` / `to_back()`），从 `tiny_gui.ui.overlay` 与 `tiny_gui.ui` 导出
  - `window.show_overlay(...)` 走宿主 adopt，删除 `index` 参数；嵌套 host 内声明的组件跨宿主采用抛 `ValueError`；已 dispose 实例抛 `RuntimeError`
  - **删除** `window.hide_overlay` / `window.dispose_overlay`（迁移到 `handle.close()` / `handle.dispose()` 或 `window.overlay_host.release/dispose`）
  - dispose 为实例终态：再次 show 明确报错，需创建新实例；层内顺序操作只影响所在命名层
  - 门禁：ruff 0 错误 / mypy 0 错误（198 文件）/ pytest 5376 passed, 18 skipped, 11 xfailed；基准 52 指标 0 回归

- **浮层生命周期语义定稿（O2.3）**：
  - `close()` = 隐藏 + release（层与实例保留、可再次 open、不重新 mount）；`dispose()` = 摘层 + unmount + 终态标记
  - 声明者卸载沿 `logical_parent` 级联销毁（含 release 保留实例与动画中实例）；窗口卸载一次性清理全部层内实例
  - 退出动画由组件负责：动画期间层仍声明并逐帧重绘；`dispose()` 立即停止动画并在下一帧清空表面（无幽灵表面）
  - 隐藏但未释放的层不参与布局 / 命中 / 视觉组
  - 新增 `tests/ui/overlay/test_lifecycle_semantics.py`（9 用例）；门禁：ruff 0 / mypy 0（198 文件）/ pytest 5385 passed, 18 skipped, 11 xfailed

- **命名层内多锚定面板放置（O2.4）**：
  - `OverlayLayer` 按层内每个条目独立 `placement` 布局：面板尺寸由内容 + 窗口约束决定、每次布局重算锚点（resize / scroll / DPI 跟随）
  - `match_anchor_width` / `flip` / `clamp` / `cross_axis_align` / `anchor_rect_provider` 保留；逐面板 `on_overlay_side_resolved`，单条目层保留 `layer.resolved_side`
  - 命中裁剪到各自面板矩形；外点关闭仍在目标解析前统一处理
  - 新增 `tests/ui/overlay/test_placement_host.py`（8 用例）；门禁：ruff 0 / mypy 0 / pytest 5393 passed, 18 skipped, 11 xfailed

- **窗口服务基础设施（O3.1）**：
  - 新增 `ui/services/`：`OverlayService`（per-window 基类，封装 adopt/release/dispose，owner 默认 Window）与 `WindowServices` 容器（懒创建、可注入、dispose 幂等、无模块级单例）
  - `Window` 新增私有 `_services`；`Window.unmount()` 先销毁服务再卸载组件树（覆盖 `close()` 路径）
  - 新增 `tests/ui/services/test_service_base.py`（9 用例）；门禁：ruff 0 / mypy 0（200 文件）/ pytest 5402 passed, 18 skipped, 11 xfailed

- **Message / Notification 服务（O3.2）**：
  - 新增 `window.message`（`show/success/warning/error/info/close`）与 `window.notification`（`notify(title, body=...)` / `add_item` / `close` / `clear` / `items`）服务：懒创建视图组件并采用到 `message` / `notification` 层，**不再需要把 Message/Notification 放进树**
  - 队列、`max_count`、`duration`、`closable`、手动关闭、位置与动画语义沿用组件（0.7 行为不变）；window 级跨页面
  - 窗口关闭/卸载先停全部自动关闭定时器再销毁视图（不触发用户 `on_close`）
  - 新增 `test_message_service.py`（12）/ `test_notification_service.py`（13）；门禁：ruff 0 / mypy 0（202 文件）/ pytest 5420 passed, 18 skipped, 9 xfailed

- **Loading 服务（O3.3）**：
  - 新增 `window.loading.show(text=None, *, blocking=None)` / `hide()`：引用计数（多次 show 需多次 hide），懒创建全窗遮罩视图（居中 Spinner + 可选标语）并采用到 `loading` 层
  - 默认**不阻塞键盘/焦点**（视觉提示、命中穿透）；`blocking=True` 时条目 barrier 拦截命中/焦点并自动校正焦点
  - `loading` band 默认在 `modal` 之下，可 `host.set_layer_order()` 调整；窗口关闭自动清理
  - 修正 barrier 判定以条目 barrier 为准（层默认值仅兜底）；新增 `test_loading_service.py`（9）；门禁：ruff 0 / mypy 0（203 文件）/ pytest 5430 passed, 18 skipped, 8 xfailed

- **Dialog 单组件化（O4.1）**：
  - `Dialog` 自身即 `modal` 层条目：遮罩由组件绘制、面板为内部子组件；删除控制器 + 内部 Modal 双生命周期（`_modal` / `_register_modal` 移除）
  - 新增声明式 `open=`（Signal 自动订阅）；`layer=None` 内联渲染（无遮罩、正常布局/命中）；无需 `add_child(dialog)` 即可 `show()`
  - ESC / 遮罩点击（`close_on_click_mask`）/ 面板内点击冒泡 / close-confirm-cancel 回调 / 主题重建保持；`on_close` 每次隐藏只触发一次
  - 命令式 `Dialog.info/success/warning/error/confirm/create` 改为惰性 adopt + 延迟 dispose
  - 新增 `test_dialog_declarative.py`（10）；迁移 `test_dialog*.py` / overlay 相关断言；门禁：ruff 0 / mypy 0（203 文件）/ pytest 5440 passed, 18 skipped, 8 xfailed

- **Dialog 服务（O3.4）**：
  - 新增 `window.dialog.confirm/info/alert`：创建单组件 Dialog（modal 层）并返回 `OverlayHandle`，结果走 `on_confirm` / `on_cancel` / `on_close` 回调（无 asyncio）
  - 与自定义 Dialog 共用同一 `modal` 层与 z 序；`owner` 默认 Window，可传页面（页面卸载即销毁）；关闭后延迟 dispose
  - 新增 `test_dialog_service.py`（11）；门禁：ruff 0 / mypy 0（204 文件）/ pytest 5453 passed, 18 skipped, 6 xfailed

- **Window 服务属性与清理（O3.5）**：
  - `window.message` / `notification` / `loading` / `dialog` 四个只读属性懒创建；窗口关闭后再访问抛明确 `RuntimeError`
  - `Window.close()` / `unmount()` 统一 dispose 服务与定时器、宿主层条目；多窗口互不影响
  - 文档新增「服务的作用域约定」：window 级跨页面、页面级用 `owner=`、可复用组件内禁止 `get_current_window().message`
  - 新增 `test_window_services.py`（7）；门禁：ruff 0 / mypy 0（204 文件）/ pytest 5460 passed, 18 skipped, 6 xfailed

- **Tooltip / Popover 组件化（O4.2）**：
  - 气泡打开/关闭改走 `OverlayHost.adopt/release/dispose`，删除手工 `content_stack.push/pop`
  - 新增声明式 `open` 属性（Tooltip/Popover）；悬停/点击触发、锚点跟随、翻转夹取、箭头方向、外点关闭保持
  - 新增 `test_tooltip_popover_declarative.py`（7）；门禁：ruff 0 / mypy 0（204 文件）/ pytest 5467 passed, 18 skipped, 6 xfailed

- **Select / Menu / Picker 迁移（O4.3）**：
  - 下拉/面板打开关闭改走 `OverlayHost.adopt/release/dispose`（`dropdown` 层），`src/` 已无 `content_stack.push/pop` 调用点
  - 生命周期绑定触发器：打开 adopt、关闭 release 保留层、触发器卸载 dispose；Menu 每级面板独立条目、z 序按打开顺序
  - 定位/键盘/过滤/焦点/滚动跟随/外点关闭不回退；新增 `test_dropdown_migration.py`（5）；门禁：ruff 0 / mypy 0（204 文件）/ pytest 5472 passed, 18 skipped, 6 xfailed

- **Portal 并入 Overlay（O4.4）**：
  - `Portal` 改为 `Overlay` 兼容子类：删除手工 `_push/_pop` 状态机与 `content_stack` 依赖，child/layer 变化重入、context 作用域复用 Overlay 实现
  - `Overlay` 内部释放不进入终态（包装器重挂载可复用 child），并校验 child 类型
  - 新增 `test_portal_overlay_equivalence.py`（7）；门禁：ruff 0 / mypy 0（204 文件）/ pytest 5479 passed, 18 skipped, 6 xfailed

- **BREAKING：删除旧浮层栈 / 管理器公开面（O5.1）**：
  - `tiny_gui.core` 不再导出 `ContentStack` / `ContentEntry`；`from tiny_gui.core import ContentStack` 会 `ImportError`
  - 删除 `Window.content_stack` / `Window.overlay_manager` 只读适配；保留 `window.overlays` / `show_overlay` / 四个窗口服务
  - 删除 `ui/overlay_host.py` 旧协议与 `ui/overlay/overlay_manager.py` 兼容别名；`tiny_gui.ui.OverlayHost` 现在是宿主组件，并新增导出 `Overlay` / `OverlayHandle` / `OverlayPlacement` / `OverlaySide`
  - 账本私有化为 `core/_overlay_ledger.py`（`_OverlayLedger` / `_OverlayLedgerEntry`，O5.3 删除）；宿主新增查询 API `entries` / `entry_count` / `contains` / `get_entry` / `get_render_list` / `move_to_front` / `move_to_back` / `clear`
  - 迁移：`show_overlay` 取代手工入栈，`host.release` 取代出栈，`host.dispose` 取代销毁；旧栈集成测试替换为 `test_host_window_integration.py`（12）
  - 门禁：ruff 0 / mypy 0（202 文件）/ pytest 5455 passed, 18 skipped, 2 xfailed；基准 52 指标 0 回归（P99 单轮尾噪复跑 3 次 0 回归）

- **移除旧浮层基类 / 类属性魔法（O5.2）**：
  - `_OverlayComponentBase` 由公开 `OverlayComponent` 取代（导出 `tiny_gui.ui.OverlayComponent`）：只保留 `show/hide/close/toggle/is_open` + 声明式 `open` + `default_layer`，不再负责排序/布局/命中
  - 删除 `_overlay_layer_name` 类属性与 `effective_layer` 覆盖：Modal / Fullscreen / Message / Notification 改用 `default_layer`；Drawer 与 Select/Picker/Menu/Tooltip/Popover 内部面板显式 `default_layer = None`
  - 删除 `_apply_overlay_visibility`，宿主统一调用 `_set_overlay_visible`（Message 重写以区分"新增消息"与"宿主显隐"）
  - 新增 `test_overlay_component.py`（9）；迁移测试浮层类；`test_public_api` 最后 2 个 xfail 转正（0 xfailed）
  - 门禁：ruff 0 / mypy 0（202 文件）/ pytest 5467 passed, 18 skipped, 0 xfailed；基准 52 指标 0 回归

- **死代码 / 测试 / 导出清理（O5.3）**：
  - 删除 `core/_overlay_ledger.py`，条目元数据内聚到 `ui/overlay/_records.py`（私有、不导出）；`OverlayHost` 公开查询 API 不变
  - 删除 `OverlayHost.compat_children()`；`Window.children` 改为**内容区子组件只读视图**（浮层使用 `window.overlays`）
  - 移除 `host.stack` 泄漏：handle / 基类 / Window 统一走 `host.contains` / `dispose` / `move_to_front/back`
  - 删除 2 个私有账本测试文件与 8 个账本缓存用例；新增 `test_host_records.py`（9）迁移同等语义
  - 门禁：ruff 0 / mypy 0（202 文件）/ pytest 5411 passed, 18 skipped, 0 xfailed；基准 52 指标 0 回归

- **修复：Dialog 遮罩透明度（O7.4 发现）**：
  - Dialog 单组件化时遮罩 alpha 计算误把已是 0–255 的 `bg_mask.a` 再乘 255，导致遮罩被钳制为不透明黑；改为 `int(mask.a * progress)`（与 Modal 一致）
  - 真实 DComp 窗口复测：遮罩角由 `(0,0,0)` 变为 `(115,22,22)`（红色被 45% 黑压暗）；新增 headless 回归 `test_mask_is_translucent_not_opaque_black`

- **破坏性发布与迁移指南（O5.4）**：
  - 版本号 `0.7.0` → **`0.8.0`**
  - 新增 `docs/MIGRATION_0.8.md`：完整破坏性变更清单、旧→新代码对照（浮层声明/命令式/查询、Portal、Dialog、服务、基类、Tooltip/Popover/Select/Menu/Picker）、迁移检查表与已知差异
  - README 更新版本与破坏性升级提示、OverlayHost 章节与文档索引
  - CHANGELOG 拆分为 `0.8.0 (2026-10-25)` 发布段与新的 `Unreleased`

- **virtual_table mypy 收敛（T5.2）**：
  - 新增 `_typing.py` 的 `VirtualTableHost(Protocol)`（仅 `TYPE_CHECKING`）：声明宿主常量、状态与全部跨 mixin 方法；10 个 mixin 的 200+ 成员改为 `self: "VirtualTableHost"`，替代会被 mypy 拒绝的具体宿主类标注
  - 补 `Optional` 可空状态、`TableColumn` 公开属性注解；修复 `_rebuild_key_index` 死分支、`line_parts` 容器类型等真实问题；新增 `# type: ignore` 为 0
  - `pyproject.toml` 删除 `tiny_gui.ui.display.virtual_table.*` 的 `ignore_errors`；mypy 195 文件 0 错误，virtual_table 220 用例通过

- **测试稳定性（T5.5）**：
  - `time.sleep` 实际调用从 46 处清零：后台任务改 `Thread.join`，取消/定时器/资源回主线程改 `threading.Event` + 显式 `process_events`
  - `tests/conftest.py` autouse fixture 统一重置 `_current_window`、system 单例及其进程资源、Direct2D 文本测量缓存
  - 全量 5257 passed / 18 skipped，约 24–26s；连续 10 次无随机失败

- **文档同步与 agents.md 收敛（T5.4）**：
  - `agents.md` 由 149.8KB / 2,648 行压缩到 66.1KB / 885 行（-56%）：只保留 §1–§23 不可协商规则、检查清单、陷阱速查、Enum / 响应式 / 测试原则 / 门禁 / 日志规范；示例与实现细节移入新增的 `docs/GUIDE_implementation_patterns.md`，各节保留锚点
  - `docs/GUIDE_rendering.md` 整篇重写为当前架构：D2D DC Render Target / DComp 分层表面、交互与动画两条入帧通道、`paint_single_layer` / `paint_layers`、脏区局部更新与隐藏层表面回收、设备丢失恢复与降级
  - 过时术语清零：`BitBlt` / `memory_dc` / `WindowManager.schedule_repaint` / `WindowManager` 坐标转换；同步修正 README、GUIDE_animation、GUIDE_event_priority、RENDERING_QUICK_REFERENCE、GUIDE_cursor
  - 所有改动文档加入「最后校验：2026-10-25（tiny_gui 0.7.0）」

- **真实 Windows 后端集成测试（T5.3）**：
  - 新增 `tests/platform/test_real_backend.py`（`windows_gui` 标记，opt-in）：真实窗口生命周期/重建、DComp 脏层局部重绘与浮层表面释放、`DXGI_ERROR_DEVICE_REMOVED` 注入后恢复、`WM_DPICHANGED` 事件与逻辑尺寸换算、显示器查询/迁移、关闭后 HWND 路由/渲染器资源/D2D 工厂引用计数
  - 新增 `--windows-gui` 与 `TINY_GUI_REAL_WINDOW_TESTS=1` 开关（默认跳过，CI 仍跑 headless）；`pyproject.toml` 注册 `windows_gui` marker
  - 新增 `docs/MANUAL_VERIFICATION_WINDOWS.md`：DComp 分层、驱动重置、逐显示器 DPI、多显示器、资源泄漏等手动验证清单
  - 测试全程同步驱动、零 `time.sleep`；本机真实后端 7 passed（连续 5 次稳定）

- **platform 非渲染层 mypy 收敛（T5.1）**：
  - **override 拆分**：`tiny_gui.platform.*` 不再整体 `ignore_errors`，仅保留 ctypes 的 `ignore_missing_imports`；D2D/DComp 渲染器实现保留显式 ignore 基线
  - **纳入检查**：headless 全部模块、Windows 的 coordinates / font_fallback / renderer_factory / system / threading_support / window / window_manager，以及 platform 根模块
  - **类型修复**：补 `Optional` / 容器 / `Callable` 注解，ctypes 返回值显式收窄，文件对话框返回类型明确为 `Optional[Union[str, List[str]]]`；未新增 `# type: ignore`
  - **门禁**：ruff 0 错误 / mypy 0 错误（194 文件）/ pytest 5257 passed, 11 skipped（2026-10-25 实测）

- **core 设施边角语义（T4.6）**：
  - **Store 子代理失效边界**：父容器替换/删除/列表结构性变化后旧子代理标记 `is_detached`；读取返回脱离快照，写入抛 `RuntimeError`；`reconcile` 原地更新保持代理有效；`unwrap` 为显式逃逸口
  - **Store 键名冲突**：文档明确同名键使用 `store[key]` 读取（属性读取优先命中代理方法）
  - **Selector 淘汰**：新增 `node_count` / `discard(key)` / `clear()`，支持流式 id 场景释放历史 key
  - **Scheduler 去重**：`add_transient_callback` 同一回调每帧最多执行一次（含等值 bound method）
  - **AnimationManager**：移除未参与调度的 `_target_fps` / `_frame_interval` / `set_target_fps()`；明确 `has_active_animations()` 与窗口最小化暂停无关
  - **门禁**：ruff 0 错误 / mypy 0 错误（194 文件）/ pytest 5257 passed, 11 skipped（2026-10-25 实测）

- **属性模型收敛（T4.5）**：
  - **统一识别通道**：`core/binding.py` 新增 `get_attr_setter()`（MRO 内识别 property 原始 setter 与 `ReactiveAttr._raw_setter`）；`_get_original_setter` 与 `Component.__init__` 的 kwargs 校验/赋值共用，删除两套分支
  - **Input.padding_x/padding_y**：getter 返回用户写入的原始值（未设置为 `None`），生效值统一走 `effective_padding_x/y`
  - **测试**：手写 property 与 `reactive_attr` 共用 kwargs 通道、识别函数、padding 读写一致
  - **门禁**：ruff 0 错误 / mypy 0 错误（194 文件）/ pytest 5245 passed, 11 skipped（2026-10-25 实测）

- **主题快照收口与值对象不可变（T4.4）**：
  - **值对象冻结**：`Color` / `Rect` / `Font` 构造后不可赋值/删除；`Rect` 边缘与 `Color._rgb` 改为构造期预计算（替代惰性写回）
  - **Card**：记录构建时主题实例；`on_mount` 补建主题快照（构造后/卸载期间切主题均生效）；主题监听改在 `on_unmount` 注销
  - **Chart**：`on_mount` 补算默认配色（非显式配色时），构造后切主题再挂载也能跟随
  - **overrides 语义**：明确“派生后最终覆盖、不重算派生 token”（方案 B）并补充文档与测试；改种子可触发一致重算
  - **门禁**：ruff 0 错误 / mypy 0 错误（194 文件）/ pytest 5242 passed, 11 skipped；性能基线无 >20% 回归（2026-10-25 实测）

- **渲染器拆分（T4.3）**：
  - **D2D**：`d2d_renderer.py`（3532 行）拆为 `d2d_com`（COM/结构体/vtable/扁平 API/工厂）、`d2d_path`、`d2d_image`（WIC/BMP/缓存 key）、`d2d_context`、`d2d_renderer_impl`；公开入口保留为 73 行兼容门面
  - **DComp**：`dcomp_renderer.py`（1129 行）拆为 `dcomp_com`、`dcomp_device`（进程级设备链）、`dcomp_layers`、`dcomp_renderer_impl`；公开入口保留为 74 行兼容门面
  - **兼容性**：门面 `__getattr__` 从子模块解析名字，`__setattr__` 将 monkeypatch 写入同步到所有同名子模块且不保留门面副本，私有状态补丁与内部更新读取一致；既有测试无需修改
  - **覆盖**：真实窗口生命周期冒烟与 headless/headless_layered/d2d conformance 全部通过；ruff 0 错误 / mypy 0 错误（194 文件）/ pytest 5225 passed, 11 skipped（2026-10-25 实测）

- **Input 状态机拆分（T4.2）**：
  - **`InputTextModel`**：文本/光标/选区状态与按簇编辑、词边界移动、选区扩展/折叠、选词/全选、逻辑与视觉行列映射、历史快照从组件移出；`cursor_pos` / `selection_start` / `selection_end` 成为模型代理 property
  - **`InputHistory`**：撤销/重做双栈与容量上限独立；`_undo` / `_redo` / `_record_history` 行为不变
  - **`InputImeController`**：IME 组合态、组合提交/取消、WM_CHAR 100ms 去重窗口与 IME 设置应用独立；候选窗口位置仍由 `Input` 计算
  - **兼容性**：`Window` 的通用 IME 清理路径通过 `_ime_composing` / `_ime_composition_text` / `_ime_end_time` 兼容 property 继续生效；输入/IME/撤销/选区测试全部通过
  - **门禁**：ruff 0 错误 / mypy 0 错误（185 文件）/ pytest 5225 passed, 11 skipped（2026-10-25 实测）

- **Window 职责拆分（T4.1）**：
  - **平台门面**：新增 `ui/window_platform.py` 的 `WindowPlatformFacade`，把位置/尺寸、透明度、标题栏、显示状态、全屏、任务栏、显示器、状态持久化、文件拖放、无边框拖拽、IME 控制与关闭处理器等转发方法从 `Window` 移出；`Window` 继承该门面，公开 API 不变
  - **事件路由**：新增 `ui/window_events.py` 的 `WindowEventRouter`（三阶段路由、鼠标目标解析、点击合成、键盘/字符/IME、浮层外点关闭、交互态校正、捕获/悬停清理）；`Window` 保留同名薄委托
  - **渲染管线**：新增 `ui/window_pipeline.py` 的 `WindowRenderPipeline`（视觉组脏区归因、repaint/layout 入口、帧绘制主流程、单层/分层绘制、帧循环挂起恢复）
  - **托盘**：新增 `ui/window_tray.py` 的 `WindowTrayController`（绑定状态与关闭隐藏流程）；`_tray_bound` / `_start_minimized` / `_hidden_to_tray` 保留为只读兼容属性
  - **规模与门禁**：`ui/window.py` 2620 → 1222 行；ruff 0 错误 / mypy 0 错误（182 文件）/ pytest 5225 passed, 11 skipped；性能基线（S1/S3/S9）无显著回归（2026-10-25 实测）

- **headless 一致性测试增强（T3.5）**：
  - **DPI 贯穿**：`HeadlessRunner.set_dpi_scale` 同步 window → renderer → context；`get_client_rect` 改为返回物理像素（与 D2D 口径一致），逻辑布局尺寸在 DPI 变化后保持稳定；`HeadlessGraphicsContext` 暴露 `dpi_scale` / `to_physical()`
  - **分层协议模拟**：新增 `HeadlessLayeredRenderer`（`supports_layers=True`），模拟视觉组 diff / 脏状态 / 提交计数，供一致性矩阵覆盖分层契约；不模拟表面合成、脏区局部更新与设备丢失
  - **conformance 矩阵**：后端扩展为 `headless` / `headless_layered` / `d2d`；新增绘制可观察断言、DPI 传播断言、帧统计断言（D2D 无 RT 上下文显式跳过并注明由真实窗口覆盖）
  - **真实统计**：`HeadlessRenderer.get_performance_stats` 返回实测 `frame_time_ms` / `fps` / 本帧 `draw_calls`（不再把刷新率当 fps）
  - **文档**：`docs/RENDERING_QUICK_REFERENCE.md` 与 headless 包文档补充覆盖边界（无像素输出 / 分层仅模拟 / DPI 不缩放记录坐标）
  - **测试**：质量门禁 ruff 0 错误 / mypy 0 错误（178 文件）/ pytest 5225 passed, 11 skipped（2026-10-25 实测）

- **COM / UI 线程亲和性守卫与全屏去阻塞（T3.4）**：
  - **新增 `platform/windows/threading_support.py`**：`assert_ui_thread`（仅 debug 构建）校验渲染器/窗口关键方法在 UI 线程调用；`acquire_com_apartment` / `release_com_apartment` 成为进程内唯一的 COM 初始化/反初始化入口（按线程引用计数，错误线程不会 CoUninitialize）
  - **COM 集中化**：窗口管理器（任务栏）、WIC 工厂（图像解码）、文件对话框移除各自直接 `CoInitializeEx` / `CoUninitialize`；窗口管理器 cleanup 在错误线程跳过 COM 操作并告警
  - **窗口销毁幂等**：`WindowsWindow.destroy()` 新增 `_destroyed` 守卫，重复调用不再向失效句柄发消息，销毁后清空 `_hwnd`
  - **全屏切换去阻塞**：`exit_fullscreen` 移除 `time.sleep(0.05)`，改为 `ShowWindow(SW_RESTORE)` 后直接 `SetWindowPos`（同步消息确认），不再冻结消息循环
  - **测试**：新增 `tests/platform/test_windows_thread_affinity.py`（6 用例：跨线程断言、COM 引用计数、全屏不 sleep、真实窗口重复 destroy 冒烟）；质量门禁 ruff 0 错误 / mypy 0 错误（178 文件）/ pytest 5199 passed, 6 skipped（2026-10-25 实测）

- **DComp 设备丢失恢复（T3.3）**：
  - **识别**：新增 DXGI 设备丢失 HRESULT 判定（DEVICE_REMOVED / HUNG / RESET / DRIVER_INTERNAL_ERROR）；窗口缩放导致的 `D2DERR_RECREATE_TARGET` 不误判为设备丢失
  - **恢复**：EndDraw / Commit 检测到设备丢失时释放设备链、全部层表面与位图缓存，丢弃进程级共享 bundle，下一帧重建 target / 根视觉 / 层表面并整窗重绘；恢复期间保留当前帧 paint 状态，保证 `EndPaint` 正常收尾
  - **有界降级**：10 秒内最多恢复 3 次，超过后 `supports_layers=False` 自动切换到 D2D 单层渲染，避免 GPU 持续失效时无限重建；D2D 单层路径同样识别设备丢失并丢弃 RT
  - **测试**：新增 `tests/platform/test_dcomp_device_lost.py`（6 用例，注入假 HRESULT / 假 bundle）；质量门禁 ruff 0 错误 / mypy 0 错误（177 文件）/ pytest 5192 passed, 6 skipped（2026-10-25 实测）

- **D2D 进程级工厂引用计数与所有权（T3.2）**：
  - **引用计数**：新增 `acquire_direct2d_factories()` / `release_direct2d_factories()`，D2D/DirectWrite 工厂由进程内全部渲染器共享，只有最后一个实例 `shutdown()` 时才真正释放；`initialize_direct2d()` 改为 ensure-only（不持有引用）
  - **渲染器生命周期**：`D2DRenderer.shutdown()` 幂等，先释放实例资源（RT / brush / 共享 stroke / text 缓存）再归还工厂引用；`DCompRenderer` 构造失败时归还父类已持有的引用，避免计数泄漏
  - **初始化回滚**：D2D 工厂创建成功但 DirectWrite 失败时释放已创建工厂（原实现会残留泄漏）
  - **测试**：新增 `tests/platform/test_d2d_factory_ownership.py`（6 用例：两实例独立销毁、幂等 shutdown、ensure-only 不改计数、无配对 release 安全忽略、最后一次 release 只销毁一次、DComp 构造失败归还引用）；质量门禁 ruff 0 错误 / mypy 0 错误（177 文件）/ pytest 5186 passed, 6 skipped（2026-10-25 实测）

- **渲染接口去 hwnd 化 ADR（T3.1）**：
  - **新增** `docs/adr/0003-renderer-interface.md`：明确本轮**不做**完整的 `RenderTargetHandle` / `WindowRenderContext` 抽象；`IRenderer` / `IRootHost` 的 `window_handle` 契约化为不透明渲染目标 token（Windows = `HWND`、headless = 合成整数），由第二个真实后端驱动抽象演进
  - **访问纪律**：UI 层不得新增对 `Window.hwnd` 的读取；`ui/core.py` 测量上下文与 `ui/window.py` 渲染器透传为受限逃逸口；接口层禁止出现 `HWND` / `ctypes` 类型
  - **迁移路径**：记录四阶段（契约+纪律 → token 类型化 → 可选每窗口门面 → 可选 `IWindow.handle` 降级）与触发条件；headless 维持"合成整数句柄 + 渲染器忽略"的现有表达
  - **文档**：`agents.md` §7 更新为「平台抽象边界保留 + 渲染目标句柄为不透明 token + 去 hwnd 化按 ADR 暂缓」

- **Picker / Tooltip / Popover 迁移为锚定浮层（T2.4）**：
  - **`_PickerOverlay`**：改为 `_OverlayComponentBase` + `OverlayPlacement(anchor=picker, BOTTOM, offset=(0, GAP), margin=4)`；删除 `_layout_panel()` / `_get_panel_position()` / 全屏 `hit_test` 与 root 尺寸写死，面板尺寸由内容（CalendarPanel / TimePanel / Row）与窗口约束决定；外点关闭经 `dismiss_on_outside_click` 钩子
  - **Tooltip**：0×0 绘制代理改为真实锚定气泡 `_TooltipBubble`，尺寸由内容测量 + 约束决定；箭头方向取布局解析后的实际方向（`on_overlay_side_resolved`），翻转后仍指向锚点；手动 `show(x, y)` 通过 `anchor_rect_provider` 支持点锚点
  - **Popover**：0×0 绘制代理改为 `_PopoverBubble`，标题/正文高度由内容测量；`position` 运行期变化重新入栈刷新放置；补上文档承诺的点击外部关闭（`dismiss_on_outside_click`）
  - **放置协议扩展**：`OverlayPlacement` 新增 `cross_axis_align`（start/center/end，气泡类用 center）、`anchor_rect_provider`（点锚点 / 自定义锚点矩形）与 `anchor_edge_point()`；`OverlayLayer` 记录并在布局时回调 `resolved_side`
  - **测试**：新增 `test_picker_anchored_overlay.py`（6 用例）、`test_tooltip_anchored_overlay.py`（9 用例）、`test_popover_anchored_overlay.py`（11 用例）与放置协议补充用例（交叉轴 / 点锚点 / 方向回调）；`test_window_layers.py` 的脏区断言迁移到“布局移动 → 整组重绘”语义

- **浮层死代码清理与回归测试（T2.5 / T2.6）**：
  - **删除死代码**：`ContentStack.hit_test()` / `ContentStack.find_component_at()` / `ContentStack.content_entries`（全仓无运行时调用）；`OverlayManager._detach_from_old_parent` 改走 `old_parent.detach_child(component)`
  - **`Component.detach_child()` 修复**：同步清空单子组件包装器（Opacity / Transform / ClipRect 等）的 `_child`，避免组件被提升为浮层后旧父组件继续绘制/布局已转移子树
  - **文档**：`docs/GUIDE_content_stack.md` 更新架构图与约束表，新增锚定浮层（OverlayPlacement）章节、外点关闭与命中裁剪说明
  - **回归测试**：新增 `tests/ui/overlay/test_overlay_regressions.py`（10 用例：resize 跟随/夹取、页面滚动跟随、DPI 变化逻辑坐标不变、多浮层 z 序/barrier/焦点、Select/Picker/Tooltip/Popover owner 级联销毁），全部 headless 且不依赖 `time.sleep`

- **Menu 迁移为锚定浮层（T2.4）**：
  - **每个级联面板一个浮层条目**：删除全屏 `_MenuPopupOverlay` / `_PopupPanel` / 手写 flip-clamp / `_get_popup_anchor_rect`，新增 `_MenuPanelOverlay`；根面板锚定菜单栏顶级项（BOTTOM，水平偏移 = 项在菜单栏内的 x），级联面板锚定父面板 hover 行（RIGHT，垂直偏移 = 行号 × 行高），复用 `OverlayPlacement` 共享定位/翻转/夹取
  - **保留控制器语义**：`_MenuPopupController` 继续负责面板入栈/出栈、hover 级联同步、移出后 250ms 延迟关闭；`Menu._overlay` 仍是调试/测试入口
  - **命中与外点**：面板经 `OverlayLayer` 裁剪到自身矩形，仅根面板声明 `dismiss_on_outside_click=True`；外点钩子优先处理菜单栏叶子选中/父项切换，其余区域关闭全部面板并消费事件（不穿透下层内容）
  - **滚轮收口修正**：窗口级滚轮监听从 `Window`（三阶段分发边界，自身 `on()` 不参与派发）改挂 `OverlayManager` 捕获阶段，弹出期间任意组件目标上的滚轮都会收起面板
  - **测试**：`test_menu.py` 水平模式改为 headless 真实事件驱动，新增锚定位置/内容尺寸、非全屏命中、resize 夹取、底部/右边缘翻转、级联 hover 锚定与收起、面板/级联点击、外点关闭不穿透、菜单栏叶子点击、父项切换回调、滚轮、窗口离开、延迟关闭触发/取消、滚动跟随、卸载级联销毁等用例；质量门禁 ruff 0 错误 / mypy 0 错误（177 文件）/ pytest 5146 passed, 6 skipped（2026-10-24 实测）

- **Select 迁移为锚定浮层样板（T2.3）**：
  - **`_SelectOverlay` 改为锚定面板**：继承 `_OverlayComponentBase`，声明 `OverlayPlacement(anchor=select, BOTTOM, offset=(0, GAP), match_anchor_width=True)` 与 `dismiss_on_outside_click=True`；面板参与正常 layout pass，宽度与触发器等宽、高度由内容 + 窗口约束决定
  - **删除手工布局**：移除 root 尺寸写死、`_layout_panel()`、全屏 `find_component_at()` / `hit_test() -> True` 与 `_get_dropdown_offset()`；窗口 resize / 页面滚动 / 边缘夹取由 `OverlayLayer` 每帧重算锚点
  - **视口自适应**：`SizedBox` 手工视口改为 `Column(MainAxisSize.MAX, STRETCH) + Expanded(ListView)`，面板被夹取变矮时列表视口自动收缩
  - **事件坐标**：hover / 滚轮 / 按下统一使用 `event.local_x/local_y`，新增父链局部坐标换算；外点关闭经 `_on_overlay_outside_press` 走完整 `_close_dropdown()`（过滤框 / 焦点 / tooltip 清理），点击触发器不再依赖全屏浮层命中
  - **保留行为**：过滤框跨面板复用、键盘导航与滚动入视口、hover 原地刷新、长文本 tooltip、焦点顺序不变
  - **测试**：`test_select.py` 迁移手工 `_layout_panel` 调用并新增 `TestSelectAnchoredOverlay`（7 用例：锚定位置/等宽、overlay 非全屏、resize 夹取、边缘翻转、页面滚动跟随、外点关闭不穿透、触发器关闭）；质量门禁 ruff 0 错误 / mypy 0 错误（177 文件）/ pytest 5136 passed, 6 skipped（2026-10-24 实测）

- **锚定浮层布局协议与基类（T2.2）**：
  - **新增 `OverlayPlacement` / `OverlaySide` / `resolve_overlay_position`**（`ui/overlay/placement.py`）：统一四方向放置、翻转（仅反向）、窗口内夹取（保留 margin）、`offset` 外扩/平移语义与 `match_anchor_width`；锚点矩形由父链偏移实时计算，窗口 resize / 内容滚动 / DPI 变化后下一帧重新解析
  - **面板参与正常布局**：`OverlayLayer` 按内容 + 窗口约束布局锚定面板，尺寸不再由 root 尺寸写死；非锚定浮层保持 `(0, 0)` loose 兼容语义；`OverlayManager` 以 `ContentEntry.placement` 为权威同步层派生引用
  - **命中裁剪**：`OverlayManager.find_component_at` 经 `OverlayLayer` 命中，锚定条目只覆盖面板实际矩形（组件自身不裁剪也无法扩大命中区），barrier 仍按条目全窗拦截，不再依赖全屏 `hit_test=True`
  - **点击外部关闭**：新增 `OverlayManager.handle_overlay_outside_press`，在 MOUSE_DOWN 目标解析前处理；面板内 / barrier 不触发，声明 `dismiss_on_outside_click` 的条目调用组件钩子并消费事件（清除 down 状态，不合成 CLICK）；`_OverlayComponentBase` 提供 `overlay_placement` / `overlay_dismiss_on_outside_click` 与默认钩子
  - **入口**：`ContentStack.push` / `Window.show_overlay` 新增 keyword-only `placement=` / `dismiss_on_outside_click=`（None = 保留既有）
  - **测试**：新增 `tests/ui/overlay/test_overlay_placement.py`（24 用例：几何解析、resize/flip/clamp、match width、锚点移动、命中裁剪、外点关闭、入口透传）；质量门禁 ruff 0 错误 / mypy 0 错误（177 文件）/ pytest 5129 passed, 6 skipped（2026-10-24 实测）

- **浮层职责与入口收敛 ADR（T2.1）**：
  - **新增** `docs/adr/0002-overlay-consolidation.md`：明确 `ContentStack`（纯模型 + 宿主协议）、`OverlayManager`（唯一宿主/布局/命中/销毁）、`OverlayLayer`（单条目视觉层）、`Portal`（声明式生命周期适配器）、`_OverlayComponentBase`（显隐语义 + 自注册）的职责边界
  - **唯一权威状态**：`ContentStack._entries` 决定 z 序 / barrier / owner；`_layers` 降为派生索引，`layer._children` 仅结构归属不参与排序
  - **入口分层**：业务优先 `Window.show_overlay/hide_overlay/dispose_overlay`；基类 `show/hide` 只切可见性；`ContentStack.push/pop/dispose` 为宿主协议；`Portal` 为声明式入口
  - **owner 级联唯一路径**：`Component.unmount` → `dispose_owned_by` → `ContentStack.dispose` → `_dispose_component`（`_layers.pop` 幂等门），并列出 `hit_test` / `find_component_at` / `content_entries` / `_detach_from_old_parent` 的删除条件与 T2.5 归属
  - **文档**：ADR 记录 T2.2–T2.6 迁移顺序、兼容策略与维护者确认；无运行时改动

- **响应式节点所有权闭环（T1.1）**：
  - **控制流子树 owner 化**：`For` / `Index` / `Show` / `Switch` / `Dynamic` / `Provider` / `Suspense` / `ErrorBoundary` 每次重建子树时创建 owner（挂到组件生命周期 owner 下），builder 内创建的 memo / effect / resource 随行/分支销毁；行/分支移除时立即释放，反复增删不再累积订阅与闭包
  - **remount 绑定重建**：`on_mount` 中创建的 memo 随组件卸载被清理后，再次 `mount()` 会用保存的 compute 函数重建 memo 并重新绑定，属性不再永久冻结；`create_memo` getter 的公开调用方式不变
  - **销毁后读取报错**：读取已随 owner 销毁的 memo 现在抛 `RuntimeError`（提示在有效 owner 作用域内重建），不再静默返回冻结值
  - **无主 resource 提示**：`create_resource()` 在无 owner 上下文创建时记录 warning，提示需显式 `controls.dispose()` 或放入 `create_root` / 组件生命周期
  - **测试**：新增 `tests/core/test_reactive_ownership.py`（8 用例：行移除释放 memo/effect、订阅数不随行数增长、Show 隐藏释放、unmount→remount 恢复、移除行 resource 丢弃后台结果、无 owner warning、销毁后读取抛错）；质量门禁 ruff 0 错误 / mypy 0 错误（176 文件）/ pytest 5060 passed, 6 skipped（2026-10-24 实测）

- **动态子树重建生命周期闭环（T1.2）**：
  - **运行期重建统一走挂载 API**：`Card` 切主题、`Alert` / `Breadcrumb` 重建、`Tabs` 标题重建、`Select` 触发器与下拉面板重建、`Tag.closable` 切换、VirtualTable 编辑器挂载/移除，全部改用 `add_child` / `remove_child` / `insert_child` / `replace_child` / `clear_children`；旧子树完整执行 `on_unmount`，新子树由父组件自动挂载（`create_effect` 正常注册、`request_layout` 不再被 mounted 守卫吞掉）
  - **新增 `Component.detach_child()`**：从子组件列表摘除但不卸载，用于跨子树转移仍存活的组件；Select 下拉面板重建时 filter input 以该方式保留，文本 / 焦点 / 属性绑定均不丢失
  - **测试**：新增 `tests/ui/_lifecycle_probe.py` 探针与 6 个测试文件（Card、Tag、Alert、Breadcrumb、Tabs、Select，共 8 用例），覆盖新子树挂载、旧子树卸载、filter input 绑定存活；质量门禁 ruff 0 错误 / mypy 0 错误（176 文件）/ pytest 5068 passed, 6 skipped（2026-10-24 实测）。基准 `S5` 偏差经 T1 前后提交对照确认为机器状态差异，非本改动回归

- **控制流子组件存储去重（T1.3）**：
  - **单一存储**：`Show` / `Switch` / `Dynamic` / `Provider` / `Suspense` / `ErrorBoundary` 删除 `_current_children` 并行列表，`For` / `Index` / `Visible` 删除返回 `_children` 的 `virtual_children` 覆写；布局、绘制、挂载/卸载、命中与窗口 resize 通知只遍历一次，`on_window_resize` 不再对子树重复调用
  - **生命周期修正**：`Visible.mount()` 接入基类挂载（修复 `_is_mounted` 永不置真）并只同步 `visible`，删除手工 mount/unmount 的二次卸载风险；`Provider` 子树在正确的 context 作用域内构建与挂载
  - **保留真实额外子组件**：`RouterView` / `_LoadingBase` 的 `virtual_children` 与 `Message.all_children` 语义不变
  - **测试**：新增 `tests/ui/control_flow/test_child_storage.py`（9 类控制流的 `all_children` 身份唯一 + resize 单次通知），12 个既有控制流测试迁移到 `.children`；质量门禁 ruff 0 错误 / mypy 0 错误（176 文件）/ pytest 5087 passed, 6 skipped（2026-10-24 实测）

- **卸载异常安全与定时器清理语义（T1.4）**：
  - **`unmount` 异常隔离**：子组件 `unmount` / 自身 `on_unmount` 抛出的异常记录日志后继续，不再中断整棵树卸载；`_is_mounted` 翻转、焦点释放与浮层级联销毁移入 `finally`，绑定订阅 / lifecycle owner / effect / 动画停止逐项独立捕获，保证清理段必达
  - **间隔定时器不再复活**：`clear_all_timers()` 与 `kill_timer()` 会把 interval holder 置空；已在事件循环排队的 wrapper 直接返回，既不执行回调也不再重新排期
  - **测试**：新增 `tests/ui/test_unmount_error_isolation.py`（4 用例）与 `tests/core/test_timer_manager.py` 3 个无 `sleep` 用例；质量门禁 ruff 0 错误 / mypy 0 错误（176 文件）/ pytest 5094 passed, 6 skipped（2026-10-24 实测）

- **生命周期回归测试套件（T1.5）**：
  - **可复用断言工具**：新增 `tests/ui/lifecycle/lifecycle_asserts.py`，提供 `LifecycleProbe` / `count_lifecycle` / `assert_subtree_mounted` / `assert_subtree_unmounted` / `assert_no_orphan_subscriptions`；T1.2 的临时探针 `tests/ui/_lifecycle_probe.py` 已删除，Card 重建测试迁移到共享工具
  - **场景覆盖（11 用例）**：挂载→卸载→重挂载（订阅回收、remount 同步最新值并继续响应）、运行期子树替换、`Show` 条件翻转、`Switch` 分支切换、`For` 列表增删与 100 行 × 10 轮 churn 无订阅增长、浮层 show→hide→dispose→re-show、窗口关闭统一卸载、unmount 异常隔离
  - **修复前验证**：在 T1.4 前提交 `2987b79` 上异常隔离用例失败（1 failed / 10 passed）；在 T1 前提交 `c5d33da` 上 5 failed / 6 passed；修复后全部通过
  - **质量门禁**：ruff 0 错误 / mypy 0 错误（176 文件）/ pytest 5105 passed, 6 skipped（2026-10-24 实测）

## v0.7.0 - 浮层宿主重构与主题配色一致性修复

- **主题配色一致性修复：选中/悬停语义统一 + 切主题失效收口**：
  - **选中面 token 统一（语义变更）**：`primary_bg` 由 HSV 浅色端 `primary[1]` 改为 `primary_light9`（EP 选中语义；原浅色端饱和度过高，白字/primary 文字对比度不足）；新增 `text_selection_bg`（半透明 primary，文本/单元格/区间选区专用）；删除零消费的 `primary_bg_hover`。Tree / Transfer / VirtualTable 行选中、Calendar 选中态随之自动对齐
  - **悬停/选中分层**：行选中优先于悬停（原实现悬停先绘制会盖住选中）；悬停统一 `fill_tertiary`，斑马纹降为 `fill_quaternary`（两者可区分）；Transfer 补 hover 底与选中 primary 文字；Calendar 面板 hover 改 `fill_tertiary`；VirtualTable 右键菜单 hover、列拖拽高亮、单元格选区分别改用 `fill_tertiary` / `text_selection_bg`
  - **主题切换失效修复**：Input 补 hover 边框（primary，与焦点一致）；Select / DatePicker 触发器（底色/边框/文字/图标）注册主题监听并在切换时重建；Breadcrumb 子 Text 快照、Chart 默认配色、Carousel 箭头颜色改为随主题动态解析/重建；`Shadow` 文档示例不再硬编码颜色
  - **清理**：Console / Timeline 的 `_TYPE_COLOR_MAP` 收敛为 `resolve_type_color`；VirtualTable 数据条/色阶默认色不再对主题 token 做 `from_hex` 往返
  - **测试**：新增 `primary_bg == primary_light9`、选中面文字对比度 ≥ 4.5、行背景状态优先级（选中 > 悬停 > 斑马纹）、Select / DatePicker / Breadcrumb / Chart 切主题回归；质量门禁 ruff 0 错误 / mypy 0 错误（176 文件）/ pytest 5012 passed, 6 skipped（2026-10-23 实测）

- **BREAKING：浮层宿主（OverlayHost / B 方案）——浮层回归窗口组件树，ContentStack 只记录顺序/barrier**：
  - **模型变更**：内容与浮层都是 `Window._children` 中的真实组件。`Window` 承担 OverlayHost 职责：`ContentStack` 不再保存内容条目、不做内容区镜像；浮层参与 `Window.layout()`、resize 通知、挂载/卸载与事件注册。`ContentEntry.is_content` / `add_content()` 已移除；`content_entries` 保留为恒空兼容属性；`layer_name="base"` 抛 `ValueError`
  - **新增公开 API**：新增 `ui/overlay_host.py`（`OverlayHost` 运行时协议 + `OverlayHandle`，`Window` 结构化实现）；`Window.show_overlay(component, layer="modal", barrier=None)` 返回句柄（`close()` 隐藏复用 / `dispose()` 销毁卸载）；`Window.hide_overlay()` / `Window.dispose_overlay()` / `Window.overlays`；`barrier` 为 `opaque` 的新名称（`opaque` 保留兼容别名）
  - **入栈即入树**：`ContentStack.push()` 通过宿主 `_attach_overlay_component()` 把尚无父组件的浮层 `add_child` 到 Window 并挂载；已由树拥有的浮层（Dialog 的 Modal）只记录层级（`ContentEntry.added=False`），不改父链。`pop()` 隐藏保留实例，`dispose()` 移除并卸载（组件所有者负责在 `on_unmount` 中 dispose）
  - **布局/resize 统一**：`Window.layout()` 遍历全部子组件，浮层自动参与布局；`_notify_resize()` 同样覆盖浮层；Select/Menu/Picker 等不再依赖“浮层不走 Window 布局”的手工布局兜底
  - **命中/归因**：`Window.find_component_at` 先逆序浮层栈（barrier 未命中即返回 None），再逆序内容区；`_layer_dirty_reports` 归因“最近浮层祖先”，无浮层祖先 → `BASE_LAYER`；树内后代浮层（Dialog→Modal）按绝对坐标绘制/命中
  - **生命周期修复**：删除“扫描栈内非树组件”的兜底路径；`Window.unmount()` 通过组件树统一卸载（含隐藏浮层）；Select/Popover/Tooltip/Menu/Picker 在 `on_unmount` 中 dispose 自建浮层，修复“先隐藏再关窗口”导致的浮层生命周期不闭合
  - **测试**：重写 `tests/core/test_overlay.py`（浮层栈元数据/顺序/命中/barrier）与 `tests/ui/test_window_content_stack.py`（29 用例：协议一致性 / 内容树 / 入栈即入树 / 布局 / 命中 / 归因 / 生命周期）；`tests/core/test_overlay_multi_panel.py` 去除 base 用法；全量 pytest 4978 passed, 6 skipped；ruff 0 错误 / mypy 0 错误（174 文件）
  - **文档**：重写 `docs/GUIDE_content_stack.md`（OverlayHost 模型/API/迁移表）；README、AGENTS §1/§7/§13/检查清单同步；浮层示例统一 `show_overlay`/`Portal`；新增可运行示例 `examples/feedback/demo_overlay_host.py`（自定义浮层 + `OverlayHandle` + barrier 差异 + Select 下拉共存）

- **平台层跨平台能力升级：惰性后端解析 + hints 集中化 + 候选链 + 能力声明 + 数据模型净化**：
  - **惰性后端解析（语义变更）**：`platform/__init__.py` 改为注册表（`_BACKEND_SPECS`）+ PEP 562 模块级 `__getattr__`，`import tiny_gui` 不再触发后端选择（非法 `TINY_GUI_BACKEND` 也不在导入期报错）；首次平台使用（别名访问 / `get_platform_backend()` / `get_system()` / 创建 Window）才解析。`ui/window.py` 的 `PlatformWindow` / `PlatformRenderer` 改为模块级惰性入口函数（测试 monkeypatch 契约不变）
  - **候选链与枚举**：`TINY_GUI_BACKEND` 支持逗号分隔候选链（从左到右尝试，平台不匹配/加载失败继续下一个；单候选强制模式保留原始异常）与 `auto`；新增 `list_platform_backends()`；非 Windows 默认无候选，首次解析报 `NotImplementedError`（提示 headless）
  - **hints 集中化**：新增 `platform/hints.py`（`TINY_GUI_BACKEND` / `TINY_GUI_RENDERER` 集中定义 + `set_hint` / `get_hint` / `get_choice` / `reset_hints`，程序化覆盖 > 环境变量）；`renderer_factory` 改用 hints 读取
  - **能力声明（对齐 SDL device_caps）**：新增 `platform/capabilities.py::BackendCapabilities`（冻结 dataclass，后端显式声明全部字段）+ windows/headless 的 `get_backend_capabilities()` + `platform.get_capabilities()`；`Window.bind_tray()` 接入托盘能力门（不可用返回 False + warning）；headless 任务栏能力如实声明为 False，一致性矩阵验证降级契约（操作返回 False）
  - **数据模型净化**：`MonitorInfo` 新增不透明 `id: int`（跨平台契约；`handle` 降级为平台逃逸口），`ISystem.get_monitor_info` / `IWindow.move_to_monitor` 参数改为 `monitor_id`；新增 `platform/keys.py`（`Key` 可移植逻辑键枚举 + `HotkeyModifiers` 修饰位掩码，数值与 Win32 对齐零转换），`HotkeySpec.vk` → `key`（保留只读 `vk` 兼容别名），`IHotkeys.register` 接受 `Key` / int
  - **测试**：后端选择子进程测试重写（惰性导入 / 候选链 / auto / 非法链）；新增 `test_hints.py` / `test_keys.py` / `conformance/test_capabilities_contract.py`（形状 / 冻结 / tray·taskbar 一致性 / 降级契约）；`tests/conftest.py` 非 Windows 平台默认 `TINY_GUI_BACKEND=headless`（Linux/macOS 可直接跑全量测试）；质量门禁 ruff 0 错误 / mypy 0 错误（171 文件）/ pytest 4960 passed, 6 skipped（2026-10-17 实测）
  - **文档**：README「平台支持现状」与 AGENTS.md §7 同步惰性解析 / 候选链 / 能力声明契约

- **窗口功能评审修复：KEY_UP 派发恢复 + 窗口事件语义收尾 + 断头链路补全 + 几何口径统一 + 清理收敛**：
  - **KEY_UP 事件修复**：`Window.handle_event` 补 `KEY_UP` 分支（与 `KEY_DOWN` 共用 `_dispatch_key_event`：聚焦组件优先，无焦点时树遍历）——此前 `KEY_UP` 被整体丢弃，`on_key_up` / `on(KEY_UP)` 永不触发；`EventDispatcher.dispatch_key_to_tree` 改按 `event.type` 查回调（原硬编码 `KEY_DOWN`）；`handle_keyboard_event` 收敛为共享实现（消除双轨语义）
  - **窗口事件语义收尾**：`WINDOW_RESIZE` 落地（标记重布局 + 重绘；逻辑尺寸与 `on_resize` 仍由 `_on_paint` 尺寸检测统一通知，不重复）；`WINDOW_MINIMIZE` 挂起帧循环（`_suspend_frame_loop`，停动画定时器）、`WINDOW_MAXIMIZE` / `WINDOW_RESTORE` 恢复（`_resume_frame_loop`，有活跃动画时重新调度）；删除永不存在的 `_on_window_state_change` 死钩子
  - **断头链路补全（IWindow → UI）**：新增包装 `get_monitor` / `move_to_monitor` / `save_state` / `restore_state` / `enable_file_drop` / `start_drag` / `set_drag_region` / `clear_drag_region`；`run()` 的附加后配置抽为 `_finalize_platform_setup()`（默认图标 / 标题栏 / 文件拖放自动启用 / 托盘宿主；嵌入式宿主可复用）——构造时提供 `on_drop_files` 即自动 `DragAcceptFiles`，拖放链路不再断头；新增无边框拖拽 + 文件拖放示例 `examples/platform/demo_frameless.py`
  - **几何口径统一（自定义缩放）**：`WindowsWindow.set_size` / `set_bounds` / `get_client_rect` 与 `Window.get_size` 统一按总缩放（系统 DPI × 自定义缩放）换算——修复 `scale_factor≠1` 时 `resize(w)` 被下一帧缩水为 `w/scale`、`get_size()` 与 `win.width` 互相矛盾
  - **清理收敛**：`close()` / `_on_destroy()` 共用 `_teardown_window_runtime()`（移除双份清理）；删除死字段 `Window.class_name`；`perf_stats` 事件计时改为 `try/finally` 包裹全部分支（此前只有「未处理落空」的事件被统计，正常处理的鼠标/键盘事件全部漏计）
  - **文档**：`GUIDE_event.md` 传播规则补充「Window 是传播边界」说明与 `KEY_DOWN` / `KEY_UP` 派发规则；示例 3 从失效的 `window.on(KEY_DOWN, capture=True)` 改为 `Shortcuts` 组件；修正过时导入路径；`demo_window.py` 的 `win.on(MOUSE_MOVE)` 死监听移到内容容器（真正生效）
  - **测试**：新增窗口事件语义测试（`tests/ui/test_window_events.py`）、KEY_UP 组件可达性、perf_stats 事件口径、几何换算单测、IWindow→UI 能力可达性守卫（反射 + 别名/白名单，防止再现断头链路）；质量门禁 ruff 0 错误 / mypy 0 错误（168 文件）/ pytest 4919 passed, 4 skipped（2026-10-16 实测）

- **BREAKING：窗口内容栈（Z 轴管理器）接管窗口全部内容（OverlayStack → ContentStack 全面改名）**：
  - **概念统一**：窗口全部内容注册为窗口内容栈（`core/content_stack.py`，`window.content_stack`）的条目，分两个分区——**内容区（base）**：基础内容经 `Window.add_child()` / `insert_child()` / `replace_child()` 自动注册（`layer_name="base"`，恒在浮层区之下、恒非 opaque；挂载时序由组件树管理）；**浮层区（overlay）**：浮层组件经 `_overlay_layer_name` 挂载自注册或 `push()` 直推（入栈即挂载）
  - **全面改名（BREAKING）**：`OverlayStack` → `ContentStack`、`OverlayEntry` → `ContentEntry`、`core/overlay.py` → `core/content_stack.py`、`window.overlay_stack` → `window.content_stack`、`docs/GUIDE_overlay.md` → `docs/GUIDE_content_stack.md`（浮层组件侧命名 `_overlay_layer_name` / `_OverlayComponentBase` 保持不变）
  - **分区不变量**：每个窗口子组件恰有一条条目（Window 的 add/insert/replace/remove/clear/swap 自动维护同步）；`insert` / `insert_above` / `insert_below` / `push` / `move_to_front` / `move_to_back` / `reorder` 按条目所属分区归一化位置（内容区恒在浮层区之下）；新增 `add_content` / `content_entries` / `overlay_entries` / `entry.is_content` API
  - **渲染不动**：视觉组集合不变（`[BASE_LAYER] + 浮层条目`），内容区条目全部绘制到 BASE_LAYER；`_paint_single_layer` / `_paint_layers` 按条目分区派生；`find_component_at` 收敛为内容栈单一路径（opaque 拦截语义不变，未注册子组件保留防御兜底）
  - **归因修正**：`Window._layer_dirty_reports` 改为「最内层条目 + 嵌套浮层保守全标」——内容区条目不因浮层子树被误标（Dialog→Modal 场景保住分层隔离收益）
  - **生命周期**：窗口卸载仅处理栈内非树（stack-only）浮层条目，树内组件（含 Modal 双注册）走组件树卸载路径；`close()` 清理整个内容栈
  - **测试**：新增 `tests/ui/test_window_content_stack.py`（23 用例：注册同步不变量 / 浮层路由 / 命中 / 归因 / 渲染分区 / 生命周期）+ `tests/core/test_overlay.py` 内容区用例（分区归一化 / 命中）；全仓库（src/tests/examples/docs）引用同步改名；质量门禁 ruff 0 错误 / mypy 0 错误 / pytest 4892 passed, 4 skipped

- **BREAKING：移除明确多余内容（调试 API + 废弃过渡组件 + AnimatedBuilder 桥）**：
  - 删除 `get_reactive_type()` 与 getter 的 `_reactive_type` 标记（框架内部只用 `is_reactive`；消费者仅 demo/测试），`core/__init__.py` 导出同步移除
  - 删除已废弃的 `FadeTransition` / `ScaleTransition` / `SlideTransition`（`ui/display/transition.py`），统一用 `AnimatedProps` + `Opacity`/`Transform` 组合；`ui/__init__.py` / `ui/display/__init__.py` 导出、测试与 `GUIDE_animation.md` §2.1 迁移节同步移除
  - 删除 `AnimatedBuilder`（`ui/display/animated_builder.py`，examples 零使用）：渲染回调读取动画值可直接实现 `Animatable` + controller listener（AGENTS §8.8 逐帧失效义务）
  - 文档同步：`AGENTS.md` §8.6/§8.8/§19/§18 与 `docs/GUIDE_animation.md` 的能力清单

- **新增 DirectComposition 分层合成渲染器（脏层/脏区局部重绘，平台层统一管理层机制）**：
  - **`DCompRenderer`**（`platform/windows/dcomp_renderer.py`，新）：每个视觉组独立 `IDCompositionSurface` + `IDCompositionVisual`，由 DWM 合成；干净组不参与 Python 绘制遍历与表面更新（浮层内动画/光标闪烁不再触发 base 层重绘）；设备链（D3D11 → IDXGIDevice → ID2D1Device → IDCompositionDesktopDevice）进程级共享并随 `shutdown_system()` 清理；Win8.1+，Win7/8.0 与探测失败由渲染器工厂回退 `D2DRenderer`（DC Render Target，行为不变）
  - **渲染器选择**：`TINY_GUI_RENDERER=auto|dcomp|d2d`（默认 auto 探测 + 失败回退；`dcomp` 强制且不可用时显式报错）
  - **分层协议**（`IRenderer` 可选扩展，默认单层回退，headless/D2D 零改动）：`mark_layer_dirty`（可附脏区提示）/ `mark_all_layers_dirty` / `begin_layered_frame` / `should_paint_layer` / `begin_paint_layer` / `end_paint_layer` / `end_layered_frame`；token 为不透明句柄（`BASE_LAYER` + 浮层组件对象）
  - **平台层统一管理**：层的表面生命周期、脏状态（帧首 bind 语义快照）、脏区并集合并、部分更新（`BeginDraw(updateRect)` + 抗锯齿外扩 + 钳制 + 覆盖阈值退化整组）、重绘调度、尺寸重建全部在渲染器内部；窗口层只做组件→视觉组归因与保守脏区提示（`Window._layer_dirty_reports`，绘制期变换祖先回退整组），组件层零感知
  - **关键实测**（已写入代码注释）：DComp 表面 RT 调用 `SetDpi` 会导致该表面后续更新静默失效（系统 DPI 改为并入上下文缩放，RT 保持 DIP==像素）；`updateRect` 版 RT 使用完整表面坐标系——绝对坐标正常绘制即可，updateRect 仅限定提交区域
  - **测试**：分层归因/脏区上报/协议回退单元测试 + `TINY_GUI_REAL_WINDOW_TESTS=1` opt-in 真实窗口分层与局部更新断言（含 `updateRect` 非空 spy）+ 渲染器选择子进程测试；质量门禁 ruff 0 错误 / mypy 0 错误（170 文件）/ pytest 4900 passed, 3 skipped

- **修复 DComp 分层渲染器窗口 resize 整窗闪烁（单帧单次提交不变量）**：
  - **根因**：`_check_size_change`（尺寸变化丢弃全部组表面）与 `_reconcile_layers`（视觉树结构变更）各自立即 Commit——拖动窗口的每个 WM_SIZE 步骤都会先把"空视觉树"提呈给合成器，随后布局 + 全量重绘期间合成器持续展示空白，帧末内容才回来（调整结束后无 WM_SIZE，故恢复正常）
  - **修复**：结构变更（`RemoveAllVisuals` / `AddVisual` / 表面重建）一律只入队，统一由 `end_layered_frame` 的帧末 Commit 与表面内容原子生效（已实测各操作同批顺序执行、HRESULT 全 S_OK）；DComp 改动在 Commit 前不影响显示，resize 期间合成器持续展示上一帧，帧末一次性切换。首帧 `_ensure_composition` 的 SetRoot 初始提交保留（建立 target/根视觉，无内容可闪）
  - **测试**：opt-in 真实窗口回归（设备 Commit 计数：resize 帧与浮层结构变化帧均恰为 1 次，无中间态提交；层尺寸/内容重建断言）；质量门禁 ruff 0 错误 / mypy 0 错误（170 文件）/ pytest 4911 passed, 4 skipped

- **代码清理：兼容垫片移除 + 旧式 Transition 废弃 + 共享样板上提基类（净减 ~390 行）**：
  - **兼容垫片移除**（均全仓库零引用）：删除 `get_platform()` / `shutdown_platform()` 别名（统一 `get_system()` / `shutdown_system()`）、`ConsoleLine.effective_color_hex` 废弃别名、虚拟表格 `column.py` 的 `Color/Font/Rect` 兼容导入；修正 `ui/window.py` 头注释（原声称的 `form_components` / `display_components` re-export 层早已不存在）
  - **`FadeTransition` / `ScaleTransition` / `SlideTransition` 废弃**：构造时发出 `DeprecationWarning`，新代码统一用 `AnimatedProps` 组合（fade = `AnimatedProps(opacity) + Opacity`，scale/slide = `AnimatedProps(scale_x/y | dx/dy) + Transform`）；`docs/GUIDE_animation.md` 新增 §2.1 迁移表；`demo_animation_declarative.py` Part 2 改写为组合式等价实现
  - **样板上提基类**：Loading 家族 `_LoadingBase`（Spinner/SimpleLoading/DotLoading 包装器协议、动画注册、命中拦截与布局合一；顺带修复 SimpleLoading/DotLoading 卸载时未注销动画）、Modal/Drawer `_AnimatedOverlayBase`（显示/隐藏动画与 visible 代理合一，`_anim_duration` 区分时长）、控制流 `_SingleChildControlFlow`（Show/Switch/Dynamic/Provider/Suspense/ErrorBoundary 单子组件透传布局）与 `layout_vertical_stack()`（Index/For 垂直堆叠布局）
  - **测试**：新增 Transition 弃用 `pytest.warns` 契约断言；质量门禁 ruff 0 错误 / mypy 0 错误（169 文件）/ pytest 4867 passed, 2 skipped

- **BREAKING：移除函数组件范式（`@component` / `Props` / `FunctionComponent`），收敛为纯类组件**：
  项目定位调整为极简单一范式框架；删除 `tiny_gui.ui.function_component` 模块与顶层
  `component` / `FunctionComponent` / `Props` 导出（`render()` / `Dynamic` 的工厂语义不变，
  接受任意返回 Component 的 callable）；组合与复用的标准方式收敛为子类化现有 widget；
  `use_context` 调用契约收敛为「类组件 `on_mount` 内 / 控制流 builder 内」；
  Provider/Suspense 探针测试改写为类组件 `on_mount` 形态（断言语义不变）；
  删除 `examples/core/demo_function_component.py` / `demo_composition.py`，
  `demo_context.py` / `demo_todo_app.py` / `demo_fetch_app.py` 改写为类组件；
  README / `docs/GUIDE_solid_style.md` / `docs/CHEATSHEET_solid.md` 同步更新；
  AGENTS.md 删除 §21（函数组件范式）与 §4「函数组件层边界」小节，§22–§24 重排为 §21–§23；
  TODO.md 已随任务完成移除

- **顶层 API 收敛为「常用且核心」**：`tiny_gui` 顶层新增 Solid 风格原语（`create_root` / `on_cleanup` / `batch` / `untrack` / `is_reactive` / `create_store` / `produce` / `reconcile` / `unwrap` / `create_resource`）、函数组件（`@component` / `Props` / `FunctionComponent`）、控制流组件（`Switch` / `Match` / `Index` / `Dynamic` / `Portal` / `Provider` / `Suspense` / `ErrorBoundary`）与 `render()` 一行启动；具体组件保持按层级从 `tiny_gui.ui` 导入（不做 widget 全量 re-export）。此前规划的 `tiny_gui.solid` 门面取消（未发布），顶层即唯一入口；控制流 `Switch` 在顶层，表单开关用 `tiny_gui.ui.Switch`

- **仓库清理：移除 `TODO.md`，`examples/solid/` 拆散并入 `examples/core/`**：TODO.md 的 M0–M6 里程碑已全部完成（无未勾选项），遗留项（virtual_table mixin 专项重构、质量门禁基线）由 AGENTS.md 承接；原 `examples/solid/` 的 4 个 Solid 风格 showcase（`demo_todo_app` / `demo_fetch_app` / `demo_composition` / `demo_context`）移入 `examples/core/`，README / `docs/GUIDE_solid_style.md` / 源码注释中的引用同步更新

- **渲染性能优化（视口剔除 + 字体分段缓存 + COM 变换镜像 + 主题派生值缓存）**：
  - **视口剔除（`paint_bounds` 契约）**：`Component.paint()` 跳过完全位于窗口可见区外的**叶子组件**（`Window._paint_clip_size` 声明可见区，64px 保守余量）；容器始终递归，子组件溢出场景由子节点各自判断；`Shadow`（阴影矩形）/ `Transform`（旋转缩放取外接圆）/ `Badge`（角标矩形）重写 `paint_bounds()`，绘制期变换组件（`Transform` / `SlideTransition` / `ScaleTransition`）置 `_allows_subtree_culling = False`；命中测试语义不变。新增 12 个测试（`tests/ui/test_paint_culling.py`）
  - **修复字体回退分段缓存 LRU 抖动**：`_split_text_by_font` 缓存容量 512 → 8192——单帧文本数超过容量时每帧轮转导致 100% 未命中（重复字形簇分割 + GDI 字形探测）
  - **D2D 变换镜像**：`D2DGraphicsContext` 在 Python 侧维护当前变换，`save/translate/restore` 从每组件 5 次 COM `GetTransform`/`SetTransform` 降至 ≤2 次且相同变换跳过
  - **Text 主题派生值按主题实例缓存**：`effective_color` / `_SIZE_CONFIG` 不再每次访问重建字典映射（identity 检查主题实例，主题切换自动失效，§6 动态语义不变）
  - **性能统计增强**：`PerfStats` 新增 P50/P95/P99 分位数（帧时间 + 布局时间，有界环形缓冲）；`Window.enable_perf_stats()` 公开方法（无头/嵌入式不经过 `run()` 也能启用）；新增 18 个测试
  - **新增 `benchmarks/` 性能基线工具**（Tier 1 无头 + Tier 2 真实窗口 + `compare` 回归对比，含基线 JSON 与 C 下沉触发条件文档）
  - **实测效果**（本机基线，Windows / CPython 3.8 32-bit）：无头 `S1_flat_1000` wall P95 19.79ms → 2.99ms（绘制调用 4004 → 252/帧）、`S10_text_cold_500` 5.61ms → 1.46ms；真实 Direct2D `e2e_flat_1000` avg 85.34ms → 7.53ms、`e2e_anim_100` 12.73ms → 6.24ms、`e2e_mixed` 54.72ms → 17.19ms
  - **文档**：AGENTS §18 补充「视口剔除与 paint_bounds 契约」；`benchmarks/README.md` 记录指标定义、基线与 C 下沉触发条件

- **System 抽象能力补齐（后端直接选择 + 抽象泄漏修复 + 一致性矩阵扩展）**：
  - **后端选择内联 `platform/__init__.py`**：导入时按系统直接选择（win32 默认 `windows`；`TINY_GUI_BACKEND=headless` 任意平台显式选择；`TINY_GUI_BACKEND=windows` 仅 win32 可用；非法值 `ValueError`），三个平台别名与进程清理钩子在选择分支内延迟导入，不再引入注册表/插件层
  - **BREAKING：`ISystemTheme` 新增抽象方法 `refresh_from_system()`**：平台层收到原生主题变化信号后经公共接口通知主题子系统重读（WindowsWindow 不再调用私有 `_on_setting_change`，`ImmersiveColorSet` 区域过滤留在平台实现），Headless 同步实现
  - **BREAKING：移除 `PlatformWindowManager` 死别名**（零消费者；`WindowManager` 是各后端内部助手，非公开抽象接口）
  - **修复 `shutdown_system()` 硬导入 `windows.window`**：进程级资源清理改由后端选择时确定的 `shutdown_platform_resources` 钩子直接调用（headless 为 no-op），平台包不再感知具体后端
  - **修复 `_LazyRenderer` 通用模块持有 Windows 专属实现**：迁移为 `platform/windows/renderer_factory.WindowsRendererFactory`
  - **修复 `HeadlessHotkeys.unregister` 未注册 ID 返回 True**（违反 `IHotkeys` 契约"未注册返回 False"，与 Windows 实现对齐）
  - **测试**：一致性矩阵扩展 `ISystem` / `IWindow` 双后端契约（`tests/platform/conformance/test_system_contract.py` / `test_window_contract.py`，Windows 真窗口行为测试经 `TINY_GUI_REAL_WINDOW_TESTS=1` opt-in）、新增后端选择子进程探针 / `refresh_from_system` 测试
  - **文档**：AGENTS §7、README「平台支持现状」、`docs/RENDERING_QUICK_REFERENCE.md`、`docs/GUIDE_rendering.md`（失效的 `PlatformWindowManager` 示例改为 `Window.get_refresh_rate()` / `ISystem.get_monitors()`）同步修正

- **渲染抽象能力补齐（契约修复 + 图像能力 + 后端可插拔）**：
  - **BREAKING：`IRenderer.create_context` 移除**（零消费方；D2D 无法脱离窗口提供真实上下文，独立上下文统一走 `create_measure_context`）
  - **BREAKING：`Path` 改为 ABC**；`draw_path` / `clip_path` 对异构后端的 Path 抛 `TypeError`（此前静默 no-op），`HeadlessGraphicsContext` 同步校验
  - **BREAKING：`IGraphicsContext.measure_text` 返回契约统一为 `(float, float)`**（原 `(int, int)` 标注与实现不符），Headless 同步返回 float
  - **`Font.underline` / `Font.strikeout` 真正生效**：D2D 通过 `IDWriteTextLayout::SetUnderline/SetStrikethrough` 落到 layout 并参与 layout 缓存 key；此前字段存在但渲染忽略
  - **图像能力补齐**：`draw_image` 由"仅未压缩 BMP + 每帧逐像素 Python 解析"升级为 **WIC 解码 PNG / JPEG / BMP / GIF / TIFF**（预乘 BGRA，系统组件、无第三方依赖）+ 渲染器级位图缓存（路径按 `(abspath, mtime, size)`、bytes 按内容指纹 + 身份记忆），RT 重建 / DPI / `cleanup` / `shutdown` 统一失效；WIC 不可用时回退内置 BMP 解析
  - **新增 `IRenderer.measure_image(image_data)`**（抽象方法）：布局阶段读取图像自然尺寸（D2D 走 WIC 仅读头并缓存；Headless 纯 Python 解析 PNG/JPEG/BMP/GIF 文件头）；`Image` 组件接入自然尺寸——无显式尺寸时使用自然尺寸并在约束内 clamp，显式 `width`/`height` 优先且保持宽高比，删除死字段 `_loaded`
  - **后端可插拔**：新增 `TINY_GUI_BACKEND` 环境变量（`windows` / `headless`）与 `get_platform_backend()`；Headless 成为可选运行后端（`Window` 可直接构造，配合 `HeadlessRunner` 驱动帧与事件），非 Windows 平台不再只有 `NotImplementedError` 一条路
  - **修复 D2D 主绘制路径未复用共享 TextLayout 缓存**（每帧重建文本 layout）的问题，同时补齐该路径缺失的 `text_layouts_cache`
  - **测试**：新增跨后端一致性矩阵 `tests/platform/conformance/`（同一组接口契约参数化跑 headless + D2D）、图像格式 / WIC / 缓存 key 测试、后端选择子进程测试、装饰线测试；全量 4594 通过
  - **文档**：重写 `docs/RENDERING_QUICK_REFERENCE.md`（能力矩阵 + 已知限制 + 后端选择），校准 `docs/GUIDE_rendering.md` 失效 API（`mark_layout_dirty` → `request_layout`）与调试/扩展方向，README「平台支持现状」补后端选择说明

- **新增 `TimePicker` / `DateTimePicker` 时间与日期时间选择器**：
  - `TimePicker`：可滚动时间列（时/分/秒/AM-PM），`format` 决定显示格式与面板列（`HH:mm:ss` / `HH:mm` / `hh:mm A`，兼容 strftime 原生格式），`hour_step` / `minute_step` / `second_step` 自定义候选步长；点击选项即时提交并触发 `on_change`，面板外点击 / Esc / 失焦关闭
  - `DateTimePicker`：日历 + 时间列组合面板，选日期 / 选时间均即时提交；`format` 同时控制显示与时间列组成
  - 共享内部组件：`_BasePicker`（触发器 / 浮层面板 / size 档位 / 统一的 format-value 解析管线）、`_TimePanel`（时间列）、`_CalendarPanel`（月历）
  - 主题新增 `time_column_width(_small/_large)` 三档 token
- **`DatePicker` 重构为复用 `CalendarPanel` + `_BasePicker`（行为不变）**：删除手绘面板与三份重复的面板几何 / 命中坐标计算（477 → 129 行）；新增 `format`（默认 `YYYY-MM-DD`）、`size` 三档、`height` / `font_size` 覆盖；保留 `effective_input_h` 与"选中即关闭、浏览年月跨开关保持"行为
- **选择器值管线收敛（纯内部）**：`DatePicker` / `TimePicker` / `DateTimePicker` 的 `placeholder` / `format` / `value` 统一下沉到 `_BasePicker`（子类只实现值类型钩子），消除三处近似重复，公共 API 与行为不变
- **测试与示例**：新增三个选择器共 80+ 用例（含面板绘制回归、点击提交、外点 / Esc 关闭、滚轮滚动重布局、响应式 value 绑定、format 热切换）；新增 `examples/form/demo_timepicker.py` / `demo_datetimepicker.py`；README 组件表与 `demo_complete.py` 同步；全量 4348 通过

- **BREAKING：`ComponentType.DANGER` 统一为 `ComponentType.ERROR`**：枚举值 `"danger"` → `"error"`，与主题 token（`error_*`）、`MessageType.ERROR`、`DialogType.ERROR` 统一词表；`Console.danger()` 同步改名 `Console.error()`；不保留 `"danger"` 字符串兼容（传入旧值抛 `ValueError`）；同步更新 src / tests / examples / docs

- **`Color` 支持单参数文本初始化 + 顶层导出**：`Color("#409EFF")` / `Color("rgb(64,158,255)")` / `Color("rgba(64,158,255,0.5)")` / `Color("#RGB"|"#RRGGBB"|"#RRGGBBAA")` 直接构造（等价 `Color.from_hex`），同时兼容 3/4 元组/列表与 `Color` 实例复制；数值形式 `Color(r, g, b[, a])` 保持不变，单个 int（有歧义）抛 `ValueError`；`Color` 加入 `tiny_gui` 顶层导出（`from tiny_gui import Color`）；新增 17 个测试
- **浮层生命周期契约：入栈即挂载 + 挂载传播，消除"浮层内组件不请求重绘"类 bug**：
  - `OverlayStack.insert()` / `push()` / `insert_above()` / `insert_below()` 对入栈组件幂等 `mount()`——浮层不在 Window 组件树中，此前 `_is_mounted=False` 导致浮层内组件的 `request_repaint()` / `request_layout()` 被守卫吞掉（Select 过滤框光标只有鼠标移动才闪、输入内容不实时刷新）；`pop()` / `remove()` 保持只出栈不卸载（浮层实例跨开关复用，`unmount` 为终态）
  - `Component.add_child()` / `insert_child()` / `replace_child()` 在父组件已挂载时自动挂载新子组件（与 `remove_child` 自动卸载对称），覆盖浮层内重建子树与运行期懒加载子组件（Select 选项面板/惰性 tooltip、Tabs 切页、SVG 懒加载等）
  - `Window.unmount()` / `Window._on_destroy()` 统一卸载栈内仍挂载的浮层组件，闭合生命周期
  - 清理 workaround：删除 `_SelectOverlay._rebuild()` 的显式 `panel.mount()`，改用 `add_child` 挂载传播；`Menu` / `Select` 的"宿主 request_repaint 桥接"保留（届时冗余但无害）
  - 新增 14 个测试（OverlayStack 生命周期契约、挂载传播、窗口卸载清理、Select 惰性 tooltip/浮层重绘回归），文档见 `docs/GUIDE_content_stack.md` 浮层生命周期章节
- **新增 `CheckboxGroup` 复选框组（对齐 `RadioGroup`）**：`value` 为选中值列表、`on_change` 返回列表、直接子 Checkbox 通过 `value` 标识选项并自动双向同步；支持组级样式级联（`size`/`box_size`/`font_size`/`color`，优先级：子自身 > 组 > size 档位）；`show_select_all=True` 时自动在首位插入托管"全选"复选框，自动同步选中/半选/未选三态并支持点击全选或清空，另暴露 `check_all`/`indeterminate`/`select_all_checkbox` 供手动控制；`Checkbox` 新增 `value` 参数（默认取 label），`size` 改为可空（None = 从组继承）；`examples/form/demo_checkbox.py` 新增组管理与全选联动演示，`examples/demo_complete.py` 表单页改用 CheckboxGroup；新增 44 个测试
- **修复 Menu mypy 基线错误**：`_auto_close_timer_id` 补 `Optional[int]` 注解（消除 unreachable）、`_ensure_popup_overlay()` 返回实例（消除 Optional 属性访问）
- **Dialog/Modal 新增命令式 API（Naive UI useDialog 风格）**：`Dialog.info/success/warning/error/confirm/create(...)` 类方法与 `show_modal(child=...)` 模块函数（`tiny_gui.ui.feedback` 及 `tiny_gui.ui` 导出），调用即自动完成"解析窗口（单窗口 O(1)）→ 创建实例 → `add_child` + `mount()`（内部 Modal 注册 Overlay 栈 modal 层）→ `show()`"，无需预先创建/挂载/持有组件；关闭后延迟 350ms（覆盖 Modal 0.25s 淡出动画）经 `timer_manager` → `event_loop` 投递主线程自动从窗口卸载销毁，销毁前重新 `show()` 会取消销毁；支持 `window=` 显式指定目标窗口、无窗口时抛 `RuntimeError`；新增 19 个测试（挂载注册/类型/回调/自动销毁/复用保护），`examples/feedback/demo_dialog.py` 扩展为声明式与命令式对照演示，文档见 `docs/GUIDE_content_stack.md` 命令式浮层章节
- **修复 Menu 悬停父项时级联子面板不显示**：浮层 overlay 组件未走 `mount()` 流程（`_is_mounted=False`），浮层内 hover 变化调用的 `self.request_repaint()` 被挂载守卫吞掉——级联面板数据已构建但窗口不重绘，视觉上"不出现"；现改为通过宿主 Menu 请求重绘（对齐 `_SelectOverlay` 先例），并补充走 `window.handle_event` 真实分发链路的端到端验证
- **Menu 水平模式重构：子菜单改为悬停浮层弹出（行为变更）**：`MenuMode.HORIZONTAL` 按主流 GUI 菜单栏交互重做——顶级项按内容宽度横排（CJK 全角文字估算），悬停含子菜单的项通过 OverlayStack（`dropdown` 层）弹出下拉面板；交互模型：悬停父项展开/切换面板，浮层内悬停级联展开子面板，移出所有面板与菜单栏区域延迟收起（250ms 防间隙闪烁），悬停叶子顶级项/鼠标离开窗口/滚轮滚动立即收起，点击面板内叶子项选中并收起
- **修复 Menu 浮层子菜单无法点击**：浮层组件此前未设置窗口尺寸（width/height=0），`contains_point` 恒 False 导致 `find_component_at` 返回 None，所有鼠标事件穿透到下层组件；现打开浮层时同步窗口尺寸
- **修复 Menu 激活项文字"隐形"**：激活背景由 `primary_bg` 改为 `primary_light9`（primary 混 90% 白，对齐 EP/AGENTS.md 选中项底规范）——`primary_bg` 是 HSV 色板浅色端（中饱和蓝），与 `primary` 文字对比度不足，激活项文字几乎不可见
- **Menu 新增 `show_icon` 参数**（默认 `True`）：控制是否显示菜单项图标，`False` 时不渲染图标且布局按纯文字计算——垂直/内联模式文字直接从缩进处开始（子项不再为对齐图标预留偏移），折叠状态回退为显示文字首字
- **ListView 滚动条改为 overlay 模式（行为变更）**：滚动条不再占用布局空间，改为贴视口右缘/底部覆盖绘制在内容之上（对齐 Flutter/macOS/Qt Quick 的主流做法）
  - 垂直模式：子组件可用宽度不再减去滚动条厚度（`fixed_size`），ListView 总宽度不变
  - 水平模式：子组件可用高度不再减去滚动条厚度，`total_height` 不再 `+8`
  - 命中测试：无可滚动内容（`max_scroll == 0`）时滚动条不参与命中，避免右侧/底部死区遮挡内容；可滚动时滚动条区域优先命中（拖拽/点按轨道不变）
  - 已知取舍：可滚动时内容最右/最下 8px 会被滚动条覆盖，需要避让时可自行给子组件留边距（同 Flutter `ListView` + `Scrollbar`）
- **测试**：新增 6 个 overlay 回归用例（宽度/高度不预留、右缘/底部贴边、死区命中、可滚动命中），全量 4073 通过

## v0.6.2 - 帧调度修复与定时任务统一

- **修复动画帧调度双通道自激循环（CPU 100% 卡顿）**：`Window._on_paint` 帧末的 `_pending_repaint` 不再在 `_frame_scheduled=True`（动画帧循环中）时立即 `invalidate_rect`——此前"16ms WM_TIMER + 帧末立即 invalidate"双通道使帧间隔坍缩为渲染耗时，无限动画（如 `repeat=0` 呼吸）时帧率失控导致 CPU 100%
- **定时任务统一走 `timer_manager`**（原借用动画帧循环，空闲持续 60fps 渲染）：
  - Carousel 自动轮播：帧循环每帧检查时间 → `set_interval` 定时切换
  - Input 光标闪烁：无限 `AnimationController.repeat` → `set_interval(350ms)` 切换可见性
  - Notification 自动关闭：帧循环轮询到期 → 每条消息一次性 `set_timer`
  - Scrollbar 自动隐藏：50ms 轮询 → 延迟一次性 timer + 淡出 interval（~0.4s）
- **浮层进出场动画（走动画系统）**：
  - Modal：淡入淡出（0.25s）
  - Drawer：按方向滑入/滑出 + 遮罩淡入淡出（0.3s）
  - Message：每条消息淡入 + 从上方滑入（0.3s）
  - Collapse：展开/收起内容区高度揭示动画（0.3s，ClipRect 裁剪 + 布局插值）
  - 无动画环境（未挂载/测试）时自动降级为直接跳变，行为向后兼容
- **测试**：新增 25 个用例（帧调度、timer 驱动、浮层动画、Collapse 进度），全量 3992 通过

## v0.6.1 - 统一隐式动画为 AnimatedProps

> ⚠️ **破坏性变更**：移除全部 7 个 `Animated*` 隐式动画组件（`AnimatedOpacity`、`AnimatedPositioned`、`AnimatedScale`、`AnimatedRotation`、`AnimatedContainer`、`AnimatedAlign`、`AnimatedPadding`），统一由新的 `AnimatedProps` 属性驱动动画组件替代。

- **新增 `AnimatedProps`**（`ui/display/animated_props.py`）：属性 kwargs 糖衣式隐式动画组件，包裹任意组件（效果组件或其他组件），逐帧把插值写入子组件属性
  - 构造 kwargs 为初始快照（不触发动画），`update(**targets)` 从当前插值动画到新目标
  - 支持数值（`Tween`）、Color/颜色字符串（`ColorTween`）、数值元组、`Alignment`（逐分量插值）
  - **触发时机**：`animate_on_mount` 挂载播放一次；`repeat`/`auto_reverse` 循环或往返呼吸（repeat 非 None 隐含挂载启动）；`keep_repeat_on_update` 控制 update 是否保留循环；`stop()` 停止推进
  - 失效由子组件 setter 自行处理（`request_repaint`/`request_layout`），组件自治
  - 命中测试零改动：子组件属性即当前动画值（单状态语义）
- **`ClipRect` 新增 `reveal` 属性**（0.0~1.0 水平揭示），render 与命中测试同步按揭示比例收窄，配合 `AnimatedProps` 实现揭示动画
- **Demo 更新**：`demo_animation_declarative.py`（Part 1/3）、`demo_tween_sequence.py`（Part 2）改为 `AnimatedProps` 写法；Part 3 合成层动画从手动 controller/tween/listener 接线（约 80 行）简化为纯属性更新（约 10 行）
- **示例整合**：动画示例按"声明式/显式"两条线整合——`demo_tween_sequence.py` 并入 `demo_animation_declarative.py`（Align/Padding/Rotation 隐式动画）与 `demo_animation_explicit.py`（TweenSequence 多段补间），删除该文件
- **迁移对照**：
  | 旧组件 | 新写法 |
  |:---|:---|
  | `AnimatedOpacity(opacity=...)` | `AnimatedProps(opacity=..., child=Opacity(...))` |
  | `AnimatedPositioned(left/top=...)` | `AnimatedProps(dx/dy=..., child=Transform(...))` |
  | `AnimatedScale(scale=...)` | `AnimatedProps(scale_x/scale_y=..., child=Transform(...))` |
  | `AnimatedRotation(turns=...)` | `AnimatedProps(rotation=turns*360, child=Transform(...))` |
  | `AnimatedContainer(width/height/color=...)` | `AnimatedProps(preferred_width/preferred_height/bg_color=..., child=Container(...))` |
  | `AnimatedAlign(alignment=...)` | `AnimatedProps(alignment=Alignment(x,y), child=Align(...))` |
  | `AnimatedPadding(padding=...)` | `AnimatedProps(padding=..., child=Padding(...))` |
- **文档**：AGENTS.md §5 移除 `_layout_flag` 例外条款、§8.6 重写为 AnimatedProps 范式；docs/GUIDE_animation.md 同步更新

## v0.6.0 - 响应式列表与渲染流程重构

> ⚠️ **破坏性变更**：Match/Show 改为仅支持 builder 模式（延迟创建）；窗口事件分发与渲染坐标体系调整，依赖旧内部 API 的代码需适配。

- **响应式列表**：`create_reactive_list` 已移除，统一使用 `create_signal(list)` 管理列表状态
  - ForEach 通过 Signal getter 响应数据变化，通过 setter 构造新列表触发更新
  - VirtualTable 数据修改统一走 Signal setter，自动增量刷新；整表替换用 `set_todos(new_list)`
  - 迁移：`todos.append(x)` → `set_todos(todos() + [x])`；`todos.remove(x)` → `set_todos([t for t in todos() if t is not x])`
- **响应式系统重构**：批处理、所有者树、安全性
- **Window 重构**：事件/平台/框架逻辑集中到 Window，重新设计事件分发、鼠标跟踪、点击合成与输入法路由；窗口句柄与渲染职责收敛
- **渲染流程重构**：组件全面改为局部坐标 (0,0) 渲染，引入宽度/高度与懒加载绝对位置缓存，支持效果组件叠加
- **效果组件**：新增 `effects/` 分类（Opacity、Transform、ClipRect、ClipPath、Shadow、Border、Background、Visible、Disabled），调整 Transform/ClipPath 构造函数
- **控制流组件**：Match/Show 改为 builder 模式（延迟创建）；ForEach 重构对齐 v-for 语义
- **多色渐变**：Container 支持多色渐变颜色列表
- **图表拆分**：Chart 拆分公共/渲染 mixin，调整测量 API
- **修复**：Text 多码点（emoji 序列）选择错误、调整窗口大小时 d2d 后端异常、虚拟表格多项问题、条件组件隐藏后仍参与布局、事件传播相关问题
- **其他**：`run_in_background` 默认使用单窗口 event_loop；全屏示例改为响应式

## v0.5.1 - 顶层导出白名单瘦身

> ⚠️ **破坏性变更**：顶层 `tiny_gui` 的导出从 256 个收缩为精选白名单（27 个），其余功能请从对应子模块导入。

- **顶层导出瘦身**：`src/tiny_gui/__init__.py` 不再聚合各子模块的全部 `__all__`，改为显式白名单
  - 保留：响应式 API（`create_signal`/`create_computed`/`create_effect`）、后台任务（`run_in_background`/`BackgroundTask`/`TaskPriority`）、路由（`Router`/`RouterView`）及常用组件（`Window`/`Component`/`Column`/`Row`/`Container`/`Stack`/`Center`/`Padding`/`SizedBox`/`Expanded`/`ListView`/`Text`/`Button`/`Input`/`Checkbox`/`Dialog`/`Message`/`Show`/`ForEach`）
  - 迁移：完整组件与枚举 → `tiny_gui.ui`；主题令牌 → `tiny_gui.theme`；事件/动画/Overlay/定时器等核心功能 → `tiny_gui.core`；平台抽象 → `tiny_gui.platform`
- **修复 demo_timer_api.py**：顶层不提供 `timer_manager` 全局单例，示例改为通过 `window.timer_manager` 访问
- **修复 demo_lifecycle.py / demo_virtual_table.py / 相关测试**：非白名单名字改用子模块导入
- **README 补充「导入约定」小节**：明确各导入入口与白名单规则；生命周期示例改用 `window.timer_manager`

## v0.4.2 - 颜色系统统一与规范补全

- **Color 类统一**：颜色转换逻辑统一到 `platform/rendering.Color`，`DesignTokens` 只定义颜色值不负责转换
  - `Color.from_hex` 增强：支持 `#RGB`/`#RRGGBB`/`#RRGGBBAA`/`rgb()`/`rgba()`/元组输入
  - 新增 `Color.to_rgb()`/`to_hex()`/`lighten()`/`darken()`/`with_alpha()` 方法
  - `ColorTokens.to_rgb`/`DesignTokens.hex_to_rgb`/`ColorAccessor.to_rgb`/`get_lighter_color`/`get_darker_color` 全部委托 `Color`
  - 消除 `ColorTween._parse_color`、`implicit_animations` 内联解析等重复实现
- **§17 effective_xxx 出口补全**：Button/Avatar/Progress/Tag 样式参数默认 `None`，补全 `effective_xxx` property（用户值优先于默认值），render/layout 统一读取 effective_xxx
- **§19 icon.py 布局修复**：Svg 子组件改用 `set_bounds_internal`（含居中偏移），不再手动设置 `offset_x/offset_y/x/y`
- **§6 硬编码颜色清理**：tag/alert 的 `_TYPE_COLOR_MAP` 改用 DesignTokens；新增 `ColorTokens.BLACK`/`RATE_COLOR` 令牌（modal/rate）
- **日志规范化**：9 处 `print + traceback` 改为 `logger`；5 处静默吞异常补充 `logger.warning`；删除未使用 import
- **测试清理**：删除使用过时 API 的 `test_feedback_components.py`（已被专门测试覆盖），移除 `pyproject.toml` 的 `--ignore`

## v0.4.1 - 组件增强与路由调整

- **路由系统**：倾向 Vue 风格，添加声明式使用方式及示例
- **SVG 组件**：独立出 `Svg` 组件，完善 SVG 解析（正确解析 Ghostscript Tiger）
- **快捷键**：支持键盘与鼠标配合（如 Ctrl+左键点击）
- **组件修复**：Carousel 白屏、Menu 子目录文字、Drawer 显示、Row 布局、GridView 等
- **DatePicker**：添加切换年功能
- **Tooltip/Chart**：Tooltip 支持独立使用，Chart 集成 Tooltip 显示

## v0.4.0 - 布局与交互完善

- **RadioGroup**：使用 RadioGroup 控制整个单选的互斥
- **滚动条**：调整默认滑块大小
- **Tag**：移除高度参数，统一使用设计令牌
- **文本光标**：宽度调整为 2，修复选择多行文本末尾时抖动
- **Column/Row**：补充布局测试，修复 Row 布局错误
- **示例完善**：各布局参数演示（Padding/SizedBox/Align/Checkbox 等）

## v0.3.0 - 帧调度重构

- **变更前**：`schedule_repaint` 使用 `PostMessage` 发送自定义消息，动画帧与用户事件在消息队列中竞争，导致界面卡死
- **变更后**：采用 Flutter VSync 驱动模型，使用 `SetTimer` + `WM_TIMER` 模拟 VSync
- **收益**：
  1. 动画不再阻塞用户交互（`WM_TIMER` 最低优先级）
  2. 帧率自动适配显示器刷新率（60Hz/120Hz/144Hz）
  3. One-shot 定时器防止帧堆积
  4. `_frame_scheduled` 标志防止重复调度

## v0.2.0 - 焦点管理重构

- **变更前**：使用全局单例 `FocusManager`，平台层直接操作焦点状态
- **变更后**：每个 `Window` 实例拥有独立的 `FocusManager`
- **收益**：
  1. 解耦了平台层与 UI 逻辑
  2. 为窗口级状态隔离奠定了基础
  3. 提高了单元测试的可执行性（可独立测试 Window 的焦点行为）

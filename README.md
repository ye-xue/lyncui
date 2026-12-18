# Tiny GUI

> 基于 Ant Design v6 风格的现代化 Python GUI 框架<br>
> **版本：** 0.22.2<br>
> **最后校验：** 2026-12-17（tiny_gui 0.22.2；Form / FormItem `label_width="auto"` 自动最宽标签；左侧标签模式按 antd control-input 语义统一主控件垂直对齐；全量输入组件演示重写）

![Tiny GUI 综合演示效果：能力全景首页](https://raw.githubusercontent.com/ye-xue/tiny_gui/main/docs/images/demo_complete.png)

> 上图来自 `examples/demo_complete.py` 的真实运行截图：自绘标题栏、能力地图、左侧导航、主题切换与实时日志浮层均可在同一窗口中交互体验。运行命令：`python examples/demo_complete.py`。

> 🚨 **0.8 / 0.9 / 0.10 / 0.11 / 0.12 / 0.14 / 0.16 / 0.17 / 0.20 / 0.22 是破坏性版本**：
> - **0.8**：旧浮层栈 / 管理器公开面已删除，Dialog 单组件化，`Message` / `Notification` 改为窗口服务。升级前请阅读 [MIGRATION_0.8.md](https://github.com/ye-xue/tiny_gui/blob/main/docs/MIGRATION_0.8.md)。
> - **0.9**：默认视觉切换到 Ant Design v6，主题 token 改为四层模型（Seed → Map → Alias → Component）。升级前请阅读 [MIGRATION_0.9.md](https://github.com/ye-xue/tiny_gui/blob/main/docs/MIGRATION_0.9.md)。
> - **0.10**：新增 `App` 多窗口运行时；`Window.close()` 不再停止进程循环；删除 `get_current_window()` / `set_current_window()`。升级前请阅读 [MIGRATION_0.10.md](https://github.com/ye-xue/tiny_gui/blob/main/docs/MIGRATION_0.10.md)。
> - **0.11**：公共接口向 Ant Design 语义收敛（`disabled`、`medium`、领域枚举、原生 `Event` 回调、稳定 key、`Table` / `Modal` / `ModalMask` / `Spin` / `Empty` 命名）。升级前请阅读 [MIGRATION_0.11.md](https://github.com/ye-xue/tiny_gui/blob/main/docs/MIGRATION_0.11.md)。
> - **0.12**：布局词汇向 Ant Design 收敛：`Row` / `Col` 改为 24 栅格，`Column` 删除（改用 `HBox` / `VBox`），新增 `gutter` / `span` / `offset` / 响应式断点。升级前请阅读 [MIGRATION_0.12.md](https://github.com/ye-xue/tiny_gui/blob/main/docs/MIGRATION_0.12.md)。
> - **0.13**：AntD 6 公共 API 收口：Dropdown / Form / Table / Tabs / Modal / Select / Radio / Card / Collapse / Button 的命名与结构对齐，补齐 Upload / Sider / Drawer / Progress / Notification 等常用能力。升级前请阅读 [MIGRATION_0.13.md](https://github.com/ye-xue/tiny_gui/blob/main/docs/MIGRATION_0.13.md)。
> - **0.14**：布局词汇恢复 Flutter 语义：删除 AntD 栅格 / 布局（`Row` / `Col` 24 栅格、`Flex`、`Space`、`Layout` / `Header` / `Sider` / `Content` / `Footer`），`HBox` / `VBox` 改回 `Row` / `Column`；Form 的 24 栅格改为 `label_width`。升级前请阅读 [MIGRATION_0.14.md](https://github.com/ye-xue/tiny_gui/blob/main/docs/MIGRATION_0.14.md)。
> - **0.16**：`DateTimePicker` 删除，并入 `DatePicker(show_time=True)`；DatePicker / TimePicker 面板视觉对齐 antd（276 宽月历、24×24 方块格子、time 列 56×28、footer、阴影、8px 圆角）；TimePicker 新增 `need_confirm` / `show_now`。升级前请阅读 [MIGRATION_0.16.md](https://github.com/ye-xue/tiny_gui/blob/main/docs/MIGRATION_0.16.md)。
> - **0.17**：移除顶层 `Match` 导出，控制流 `Switch` / `Match` 统一从 `tiny_gui.ui.control_flow` 成对导入（顶层 `Switch` 仍为表单开关）。升级前请阅读 [MIGRATION_0.17.md](https://github.com/ye-xue/tiny_gui/blob/main/docs/MIGRATION_0.17.md)。
> - **0.20**：`Menu.on_click` 由原生 `Event` 回调改为 antd `onClick` 的 `info` 字典载荷；组件动效默认开启（尊重系统 reduced-motion，可用 `set_motion_tier("off")` 关闭）。升级前请阅读 [MIGRATION_0.20.md](https://github.com/ye-xue/tiny_gui/blob/main/docs/MIGRATION_0.20.md)。
> - **0.22**：删除静态拖拽区 `Window.set_drag_region()` / `clear_drag_region()`（`WM_NCHITTEST` 返回 `HTCAPTION` 会吞掉盖在标题栏上的浮层事件），改用 `tiny_gui.ui.DragArea` 事件期拖拽；移除全部第三方品牌图标（71 个，含 17 个公开工厂函数），需要品牌标识改用 `Icon(svg=...)`。升级前请阅读 [MIGRATION_0.22.md](https://github.com/ye-xue/tiny_gui/blob/main/docs/MIGRATION_0.22.md)。

> 📦 **0.21 非破坏性升级**：ComponentToken 全量铺开（全部 metrics / 颜色 schema 可经 `components` 覆盖）、raw style 颜色接受主题 token 名、与 `ant.design/design.md` 对账后的默认内边距 / 圆角 / 缓动曲线调整。无需改代码，行为与默认外观变化见 [MIGRATION_0.21.md](https://github.com/ye-xue/tiny_gui/blob/main/docs/MIGRATION_0.21.md)。

> ⚠️ **平台支持：** 当前仅支持 **Windows 7+**（Windows 8.1+ 默认 DirectComposition 分层合成，Win7 回退 Direct2D 硬件加速）。平台抽象层（`ISystem` / `IWindow` / `IRenderer`）已就绪，但暂无 macOS / Linux 后端实现。详见 [平台支持现状](#-平台支持现状)。

## ✨ 核心特性

- 🎨 **Ant Design v6 设计** - 默认种子与 AntD v6 对齐，现代化 UI 风格
- 📐 **Flutter 风格布局** - 约束布局系统，逻辑像素自适应
- 🎯 **四层设计令牌** - Seed → Map → Alias → Component，支持组件级颜色/尺寸覆盖
- 🪟 **多窗口运行时（0.10+）** - `App` 独占事件循环，窗口只是注册项；组件归属由树解析
- ⚡ **SolidJS 风格响应式** - 函数式 API，细粒度更新，自动依赖追踪
- 🔧 **响应式组件** - 直接传入 Signal getter，自动订阅和更新
- 🌱 **生命周期管理** - before_mount/on_mount/on_unmount，资源自动清理
- 🚀 **声明式开发** - For、Show、Switch 等控制流组件
- 🎭 **主题切换** - 浅色/深色/自定义主题动态切换
- 🎬 **全局动效体系（0.20+）** - full / reduced / off 三档策略，尊重系统 reduced-motion，统一 motion token 与浮层 pose
- 🔌 **零耦合架构** - Window 不依赖具体组件，易于扩展
- 🖱️ **统一坐标系统** - 平台层统一将物理客户区坐标转换为逻辑像素（事件对象只暴露逻辑坐标）
- 📊 **浮层系统** - 内容之上按语义分层（modal / message / popover …），后显示的浮层在上（条目插入序 = z 序），`layer=` 放置、窗口服务开箱即用
- 🧭 **路由系统** - 页面导航、参数传递、路由守卫、历史记录
- 🔄 **后台任务** - Web Worker 风格，后台执行耗时操作，结果安全回主线程
- 🪟 **平台抽象层** - `ISystem` / `IWindow` / `IRenderer` 接口解耦，便于扩展其他平台

---

## 📑 目录

- [🚀 快速开始](#-快速开始)
- [📦 组件库](#-组件库)
- [🎨 主题系统](#-主题系统)
  - [设计令牌系统](#设计令牌系统)
  - [主题切换](#主题切换)
  - [组件领域枚举](#组件领域枚举-)
  - [组件尺寸枚举 (ComponentSize)](#组件尺寸枚举-componentsize-)
- [🎭 浮层与窗口服务](#-浮层与窗口服务)
  - [实时性能浮层](#实时性能浮层)
- [⚡ 响应式系统](#-响应式系统)
  - [SolidJS 风格 API](#solidjs-风格-api)
  - [响应式组件](#响应式组件)
- [🌱 生命周期](#-生命周期)
- [🧭 路由系统](#-路由系统)
- [📚 API 参考](#-api-参考)
- [📂 项目结构](#-项目结构)

---

## 🚀 快速开始

### 安装

> 前置要求：**Windows 7+**，Python 3.8+。无需第三方依赖（纯 ctypes 实现）。

```bash
git clone https://github.com/ye-xue/tiny_gui.git
cd tiny_gui
pip install -e .
```

### 运行示例

> 示例按模块分类存放在 `examples/<模块>/` 子目录下。下表为常用示例索引,完整列表见 `examples/` 目录。

```bash
# 响应式系统示例（推荐）⭐ 一个文件看懂全部响应式
python examples/core/demo_reactive.py

# createStore 细粒度 store 示例（推荐）⭐ Todo 应用 + produce/reconcile/unwrap
python examples/core/demo_store.py

# 生命周期示例（推荐）
python examples/core/demo_lifecycle.py

# 路由系统示例（推荐）⭐ 声明式路由表 + 命令式 add_route
python examples/core/demo_router.py

# 按钮组件演示
python examples/display/demo_button.py

# 文本组件演示（支持多行、对齐、省略）
python examples/display/demo_text.py

# 输入框组件演示（支持验证、错误提示）
python examples/form/demo_input.py

# 控制流组件演示（Show/Visible/Switch+Match/For/Index；Disabled 见 examples/effects/）
python examples/control_flow/demo_show.py
python examples/control_flow/demo_for.py
python examples/control_flow/demo_index.py
python examples/control_flow/demo_match.py

# 后台任务演示（run_in_background）⭐
python examples/core/demo_background.py

# 动画演示（推荐）⭐
python examples/core/demo_animation_declarative.py  # 声明式：AnimatedProps 隐式动画 + 过渡 + 合成层
python examples/core/demo_animation_explicit.py     # 显式：AnimationController + 动画组 + TweenSequence

# 多窗口（0.10+）：一个 App 管理多个顶层窗口
python examples/platform/demo_multi_window.py

# 综合示例（多组件集成）
python examples/demo_complete.py

# Solid 风格 showcase（推荐）⭐ Context
python examples/core/demo_context.py

# 主题定制（SeedTokens + overrides → register → set_theme）
python examples/core/demo_theme.py

# 列表滚动（ScrollController 程序化滚动 + 独立 Scrollbar 手动同步）
python examples/layouts/demo_list_view.py

# 页面滚动（ScrollView 单子滚动视口 / 水平滚动 / 双轴滚动）
python examples/layouts/demo_scroll_view.py

# 浮层高级 API（OverlayPlacement 锚定 / 外部点击关闭 / to_front·to_back）
python examples/feedback/demo_overlay_host.py
```

#### 示例目录索引

| 目录 | 内容 | 代表示例 |
|------|------|----------|
| `examples/core/` | 响应式、生命周期、主题定制、路由、动画、定时器、后台任务、快捷键、store、焦点系统、事件三阶段、Solid 风格 showcase 应用（Context） | `demo_reactive.py`, `demo_store.py`, `demo_theme.py`, `demo_context.py`, `demo_focus.py` |
| `examples/display/` | Button、Text、Tag、Badge、Avatar、Card、Table、Tree、Carousel、Svg、Empty 等 | `demo_button.py`, `demo_text.py`, `demo_svg.py`, `demo_empty_state.py` |
| `examples/form/` | Form、Input、Checkbox、Radio、Select、Slider、Switch、DatePicker（含 show_time）、TimePicker、Calendar、TimePanel、Rate、Transfer | `demo_form.py`, `demo_input.py`, `demo_select.py`, `demo_calendar.py` |
| `examples/layouts/` | Row、Column、Stack、Container、Padding、SizedBox、GridView、ListView、ScrollView、Wrap、Splitter 等 | `demo_row.py`, `demo_column.py`, `demo_stack.py`, `demo_responsive.py` |
| `examples/feedback/` | Modal、ModalMask、Message、Notification、Tooltip、Popover、Drawer、Spin、Alert | `demo_dialog.py`, `demo_message.py`, `demo_overlay_host.py`（嵌套宿主） |
| `examples/navigation/` | Menu、ContextMenu、Tabs、Breadcrumb、Steps、Pagination | `demo_menu.py`, `demo_context_menu.py`, `demo_tabs.py` |
| `examples/control_flow/` | Show、Visible（含 keep_alive 对比）、Switch+Match、For、Index、ErrorBoundary | `demo_show.py`, `demo_for.py`, `demo_error_boundary.py` |
| `examples/effects/` | Opacity、Transform、ClipRect、Shadow、Border、Background、Disabled | `demo_effects.py` |
| `examples/chart/` | Chart（折线/柱状/饼图等） | `demo_chart.py` |
| `examples/platform/` | 渲染、系统托盘/自启动、窗口特性（光标/DPI/刷新率/拖拽/文件拖放） | `demo_rendering.py`, `demo_system.py`, `demo_window.py` |

### Hello World

```python
from tiny_gui.ui import Window, Text, Button, Column

def on_click(event=None):
    print("按钮被点击！")

window = Window(
    title="Hello World",
    width=400,
    height=300,
    child=Column(
        children=[
            Text(text="欢迎使用 Tiny GUI！", font_size=18),
            Button(text="点击我", on_click=on_click, type="primary")
        ],
        spacing=20,
        padding=40
    )
)

window.run()
```

### 多窗口（0.10+）

多窗口使用 `App`：App 持有唯一的 `EventLoop` 与平台消息循环，窗口只是注册项。组件归属由组件树解析，关闭一个窗口不影响其他窗口。

```python
from tiny_gui import App, Button, Column, Text, create_memo, create_signal


def main():
    app = App()
    count, set_count = create_signal(0)

    def make_window(title):
        return app.create_window(
            title=title,
            width=360,
            height=220,
            child=Column(
                children=[
                    Text(text=create_memo(lambda: f"{title}：共享计数 {count()}")),
                    Button(text="+1", on_click=lambda e=None: set_count.update(lambda c: c + 1)),
                ]
            ),
        )

    make_window("窗口 A")
    make_window("窗口 B")
    app.run()


if __name__ == "__main__":
    main()
```

- `App.create_window(...)` 默认立即打开；`open=False` 用于先 `bind_tray` / 配置再手动 `open()`。
- `App.create_window(x=..., y=...)` 指定窗口初始屏幕位置；未指定时按 30px 步长自动级联，避免多窗口完全重叠。
- 一个进程只允许一个活动 `App`（未 shutdown）；构造第二个会抛 `RuntimeError`。前一个 `App` 退出后可创建新实例。
- 最后一个窗口关闭时默认退出；托盘/后台驻留应用设置 `App(quit_on_last_window_closed=False)`。运行中调用 `app.close_all()` 等同关闭所有窗口（同样遵循该策略）。
- 单窗口仍可用 `render()` / `Window.run()`（内部创建隐式 App，行为与 0.9 一致）。
- 应用级托盘：`app.bind_tray()` 管理单图标与多窗口菜单；`Window.bind_tray()` 在 App 内复用同一图标；`bind_tray(show=False)` 后用 `app.show_tray()` / `app.hide_tray()` 控制图标显示。
- 完整示例：[examples/platform/demo_multi_window.py](https://github.com/ye-xue/tiny_gui/blob/main/examples/platform/demo_multi_window.py)

### Solid 风格入口（推荐）

顶层 `tiny_gui` 导出常用且核心的 API：响应式原语 / store /
控制流组件 + 常用组件，以及 `render()` 一行启动；具体组件按层级从 `tiny_gui.ui` 导入。

```python
from tiny_gui import Button, Row, Text, create_memo, create_signal, render


class Counter(Row):
    """组合组件：子类化现有 widget（标准复用方式），构造器只执行一次"""

    def __init__(self, label="计数", initial=0, **kwargs):
        count, set_count = create_signal(initial)
        super().__init__(
            children=[
                Text(text=create_memo(lambda: f"{label}: {count()}")),
                Button(text="+1", on_click=lambda e=None: set_count.update(lambda c: c + 1)),
            ],
            **kwargs,
        )


if __name__ == "__main__":
    render(lambda: Counter(label="计数", initial=5), title="Counter", width=480, height=200)
```

- 教程：[docs/GUIDE_solid_style.md](https://github.com/ye-xue/tiny_gui/blob/main/docs/GUIDE_solid_style.md)
- 速查：[docs/CHEATSHEET_solid.md](https://github.com/ye-xue/tiny_gui/blob/main/docs/CHEATSHEET_solid.md)
- Showcase：[examples/core/demo_store.py](https://github.com/ye-xue/tiny_gui/blob/main/examples/core/demo_store.py) / [demo_context.py](https://github.com/ye-xue/tiny_gui/blob/main/examples/core/demo_context.py)

### 导入约定

顶层 `tiny_gui` 导出**常用且核心的 API**（Solid 风格原语 / store / 控制流 + 常用组件 + `render()`），完整组件库与其余功能请从对应子模块按层级导入：

| 入口 | 内容 | 示例 |
|------|------|------|
| `from tiny_gui import ...` | 常用且核心 API：响应式原语 / `create_store` / `create_selector` / `create_context`、控制流（`Show` / `For` / `Index` / `Provider` / `ErrorBoundary` / `ThemeScope`；`Switch` / `Match` 成对从 `tiny_gui.ui.control_flow` 导入）、`run_in_background` / `BackgroundTask` / `TaskPriority`、`Router`、`theme_manager` / `Theme` / `SeedTokens`，以及常用组件（`Window` / `Component` / `Row` / `Column` / `Container` / `Stack` / `Center` / `Padding` / `SizedBox` / `Expanded` / `ListView` / `ScrollView` / `Text` / `Button` / `Input` / `Checkbox` / `Switch`（表单） / `Modal` / `Message` / `Overlay` / `RouterView`）+ `render()` | `from tiny_gui import create_store, render` |
| `from tiny_gui.ui import ...` | **完整组件库与枚举**（Tag、Badge、Slider、Select、Tabs、Table、Tree 等；`ClipPath` / `Shadow` / `Border` / `Background` 从 `tiny_gui.ui.effects` 导入） | `from tiny_gui.ui import Select, ComponentSize` |
| `from tiny_gui.core import ...` | 核心功能（事件、动画、定时器、焦点管理、响应式等） | `from tiny_gui.core import Router, create_signal` |
| `from tiny_gui.theme import ...` | 主题令牌与主题管理 | `from tiny_gui.theme import Theme, SeedTokens, theme_manager` |
| `from tiny_gui.platform import ...` | 平台抽象接口（`ISystem` / `IWindow` / `IRenderer`） | `from tiny_gui.platform import ISystem` |

> 💡 组件内部的定时器/动画资源统一通过所属窗口访问：`window.timer_manager.set_timer(...)`，顶层不提供全局单例。

---

## 📦 组件库

### 展示组件 (display/)

| 组件 | 用途 | 示例 |
|------|------|------|
| Button | 按钮 | `Button(text="点击", type="primary")` |
| Text | 文本 | `Text(text="Hello", font_size=14)` |
| Tag | 标签（可选中 CheckableTag） | `Tag(text="标签", color="success", closable=True)`；`CheckableTag(text="选中", checked=True)` |
| Badge | 徽章（数字 / 红点 / status） | `Badge(count=5)`；`Badge(status="success", text="运行中")` |
| Avatar | 头像 | `Avatar(text="A", size="large")` 或显式数值 `size=40` |
| Divider | 分割线 | `Divider(title="标题")` |
| Empty | 空状态（图标 / 标题 / 描述 / 操作） | `Empty(description="暂无数据", details="...")` |
| Descriptions | 描述列表（items / bordered / 响应式列数 / span / 纵向） | `Descriptions(items=[DescriptionsItem("name", "姓名", "张三")])`；`Descriptions(bordered=True, column={"xs": 1, "md": 3}, layout="vertical")` |
| Statistic | 统计数值 / 倒计时（precision / 千分位 / 前后缀 / loading） | `Statistic(title="销售额", value=126560, prefix="¥", precision=2)`；`StatisticCountdown(deadline=timestamp, format="HH:mm:ss", on_finish=fn)` |
| Progress | 进度条（line / circle / dashboard / format） | `Progress(percent=50)`；`Progress(percent=100, status="success")`；`Progress(percent=75, type="dashboard", format=lambda p: f"{p:.0f} 分")` |
| Icon | 图标 | `Icon(text="🏠", size=24)` |
| Svg | SVG 图形 | `Svg(svg='<svg viewBox="0 0 24 24">...</svg>', color="#333")` |
| Image | 图片（预览 / 多图预览 / 加载失败回退） | `Image(src="logo.png", width=100)`；`Image(..., preview=True)`；`PreviewGroup(sources=[...])` |
| Upload | 文件上传（accept / before_upload / max_count / 文件列表 / 进度） | `Upload(accept=".png", before_upload=fn, max_count=5, max_size=5*1024*1024, on_change=func)`；`upload.file_list` / `upload.set_progress(file, 50)` |
| Card | 卡片（variant / cover / extra / actions / hoverable / loading） | `Card(title="标题", child=Text("内容"))`；`Card(variant="borderless")`；`Card(cover=..., extra=Button(...), actions=[...], hoverable=True, loading=True)` |
| Carousel | 轮播 | `Carousel(children=[...], autoplay=True)` |
| Collapse | 折叠面板（children / extra / show_arrow / expand_icon） | `Collapse(items=[CollapseItem(label="面板", key="p1", children=Column(...), extra=Button(...))], expand_icon=lambda expanded: Text("−" if expanded else "+"))` |
| Timeline | 时间线 | `Timeline(items=[TimelineItem(title="创建", timestamp="2026-08-01")])` |
| Tree | 树形控件（勾选联动 / 搜索 / 异步加载） | `Tree(tree_data=[TreeNode(title="节点", key="n1")])`；`Tree(..., checkable=True, show_search=True, load_data=fn)` |
| Table | 虚拟化表格（树形数据 / 展开行 / 行选择 / 行序号列 / 左右冻结 / 行样式 / size / 排序 / 编辑 / 自动换行） | `Table(columns=cols, data_source=todos)`（`row_key` 默认 `"key"`）；`Table(..., row_selection={"type": "checkbox", "check_strictly": False}, bordered=True)`；`Table(..., row_series_number={"title": "序号", "width": 60})`；`Table(..., auto_wrap_text=True)`；`Table(..., expandable=True, expand_render=fn, right_frozen_col_count=1, size="small")`；树形：`Table(data_source=tree, children_column_name="children", default_expand_all_rows=True, tree_expanded_row_keys=keys, on_tree_expand=fn, indent_size=15, tree_expand_on_row_click=False)` |

> 💡 表格数据调整统一走响应式数据源（`create_signal(list)` 的 setter）：
> `set_todos(todos() + [x])` 构造新列表后 `set_todos(...)` 触发更新；
> 整表替换用 `set_todos(new_list)` 或 `table.data_source = new_list`。与 For 数据源完全一致。

### 表单组件 (form/)

| 组件 | 用途 | 示例 |
|------|------|------|
| Form | 表单容器（值收集 / 校验 / 联动 / 提交 / Flutter 布局：label 默认在上，`label_width` 支持固定宽度与 `"auto"` 最宽标签自动宽度） | `Form(initial_values={...}, on_finish=func, children=[FormItem(name="user", label="用户名", rules=[{"required": True}], child=Input())])`；`Form(label_width=96)`；`Form(label_width="auto")` |
| FormItem | 表单项（label / rules / help / extra / validate_status / label_width；`label_width="auto"` 取本项或所属 auto 表单的最宽标签） | `FormItem(name="email", label="邮箱", rules=[{"type": "email"}], child=Input())`；`FormItem(..., label_width=80)`；`FormItem(..., label_width="auto")` |
| use_form | 表单实例（`reset_fields` / `validate_fields` / `set_fields_value`） | `form = use_form(); Form(form=form, ...)` |
| FormList | 动态字段列表（增删 / 移动 / 清空 / 列表级规则 / NamePath） | `FormList(name="users", builder=lambda fields, ops: Column(children=[FormItem(name=f.name_path + ("name",), child=Input()) for f in fields]), rules=[{"min": 1}])`；`FormItem(name=("users", 0, "name"), ...)` |
| Input | 文本输入（密码/多行/清除/字数/前缀后缀/附加区/撤销重做/校验态） | `Input(value="Hello", placeholder="请输入", allow_clear=True, max_length=20, show_count=True, status="error")`；`Input(addon_before="https://", addon_after=".com")` |
| InputNumber | 数字输入（步进器 / min / max / step / precision / formatter / parser） | `InputNumber(value=3, min=0, max=10, step=1)`；`InputNumber(formatter=lambda s: f"{float(s):,.2f}", parser=lambda s: s.replace(",", ""))` |
| Checkbox | 复选框（Group options 数组） | `Checkbox(text="选项", checked=True)`；`CheckboxGroup(options=[{"label": "A", "value": "a"}])` |
| CheckboxGroup | 复选框组 | `CheckboxGroup(value=["a"], children=[...], show_select_all=True)` |
| Radio | 单选框（Group options / 按钮式） | `Radio(text="选项", value="a")`；`RadioGroup(options=["A", "B"])`；`RadioButton(text="按钮", value="b")` |
| Slider | 滑块（区间双滑块 / 刻度） | `Slider(value=50, min=0, max=100, on_change=func)`；`Slider(range=True, value=(20, 80), marks={0: "0", 100: "100"})` |
| Switch | 开关（loading） | `Switch(checked=True)`；`Switch(checked=True, loading=True)`（表单开关；顶层 `tiny_gui.Switch` 与 `tiny_gui.ui.Switch` 一致） |
| Select | 下拉选择（单选 / multiple / tags / 分组 / 远程搜索 / 自定义选项 / 受控 open） | `Select(options=[{"label": "苹果", "value": "apple"}], on_change=func)`；`Select(mode="multiple", value=["a"], max_tag_count=3, allow_clear=True)`；`Select(show_search=True, on_search=func)`；`Select(open=signal, on_open_change=setter)` |
| Rate | 评分（半星 / 自定义图标字符或组件模板） | `Rate(value=3, count=5)`；`Rate(value=3, character=Icon(text="♥"))` |
| DatePicker | 日期 / 日期时间选择（show_time / date-month-year 视图 / disabled_date / allow_clear） | `DatePicker(value="2024-06-15", on_change=func)`；`DatePicker(show_time=True, value="2024-06-15 13:45:30")`；`DatePicker(disabled_date=lambda d: d.weekday() >= 5)` |
| RangePicker | 日期区间选择（双月历同面板 / presets / disabled_date / allow_clear） | `RangePicker(value=("2024-06-01", "2024-06-15"), presets=[{"label": "最近 7 天", "value": (...)}])` |
| TimePicker | 时间选择（面板选择 / 直接键入 / need_confirm / show_now） | `TimePicker(value="13:45:30", format="HH:mm:ss", on_change=func)`；`TimePicker(need_confirm=True)` |
| Calendar | 内联月历（date / month / year 视图，支持 min_date / max_date） | `Calendar(value=date(2024,6,15), on_change=func)` |
| TimePanel | 时间列面板（可独立使用） | `TimePanel(value=time(13,45), on_change=func)` |
| Transfer | 穿梭框 | `Transfer(data_source=[TransferItem(key="1", title="项")], target_keys=["1"])` |
| Segmented | 分段控制器（block / size / 图标 / 禁用项） | `Segmented(options=["日", "周", "月"], value="周", on_change=fn)`；`Segmented(options=[SegmentedOption(label="列表", value="list", icon=...)], block=True)` |
| Cascader | 级联选择（多选 / 搜索 / 懒加载 / change_on_select） | `Cascader(options=[{"value": "zj", "label": "浙江", "children": [...]}], on_change=fn)`；`Cascader(multiple=True, max_tag_count=2, show_search=True, load_data=fn)` |
| TreeSelect | 树选择（单选 / 多选 / 复选框级联 / 搜索 / 懒加载） | `TreeSelect(tree_data=[TreeNode(title="根", key="root", children=[...])], on_change=fn)`；`TreeSelect(multiple=True, max_tag_count=2, show_search=True)`；`TreeSelect(checkable=True)` |

### 布局组件 (layouts/)

| 组件 | 用途 | 示例 |
|------|------|------|
| Row | 水平布局（Flutter Row：spacing / main_axis_align / cross_axis_align / main_axis_size） | `Row(children=[...], spacing=10)` |
| Column | 垂直布局（Flutter Column：spacing / main_axis_align / cross_axis_align / main_axis_size） | `Column(children=[...], spacing=10)` |
| Container | 容器 | `Container(child=..., padding=10)` |
| Stack | 堆叠布局 | `Stack(children=[...])` |
| GridView | 网格布局 | `GridView(children=[...], columns=3)` |
| Wrap | 换行布局 | `Wrap(children=[...], spacing=10)` |
| ListView | 列表视图 | `ListView(children=[...])` |
| ScrollView | 单子滚动视口 | `ScrollView(child=page)` |
| Scrollbar | 滚动条 | `Scrollbar(orientation="vertical")` |
| Splitter | 可拖拽分割面板（折叠按钮支持常显 / 悬停 / 隐藏） | `Splitter(children=[SplitterPanel(child=..., default_size=200, collapsible=True, show_collapsible_icon="auto"), ...])` |
| Center | 居中（`Align(CENTER)` 便捷别名） | `Center(child=...)` |
| Align | 对齐 | `Align(child=..., alignment="center")` |
| Padding | 内边距 | `Padding(child=..., padding=20)` |
| SizedBox | 固定尺寸 | `SizedBox(width=100, height=50)` |
| Expanded | 扩展 | `Expanded(child=..., flex=1)` |
| Flexible | 弹性布局（紧/松 fit） | `Flexible(child=..., flex=2, fit="loose")` |
| Spacer | 弹性空白 | `Spacer(flex=1)`；`Spacer(min_size=8, flex=1)` |
| Positioned | Stack 内绝对定位 | `Stack(children=[Positioned(left=10, top=10, child=Badge(...))])` |
| LayoutBuilder | 按父约束构建子树（Flutter LayoutBuilder） | `LayoutBuilder(builder=lambda c: Row(...) if c.max_width >= 768 else Column(...))` |

> 0.14 起布局词汇为 Flutter 语义（`Row` / `Column` / `Wrap` / `Stack` / `Align` …）；AntD 栅格与布局（`Col` / `Flex` / `Space` / `Layout` 族）已删除，见 [MIGRATION_0.14.md](docs/MIGRATION_0.14.md)。

### 反馈组件 (feedback/)

| 组件 | 用途 | 示例 |
|------|------|------|
| Modal | 完整对话框（异步确认 / 自定义 footer / 按钮参数） | `Modal(title="确认", content="...")`；`Modal(on_ok=async_fn)` 异步确认（confirmLoading + 防重复点击）；命令式：`window.modal.info("内容", title="提示")` 返回 `OverlayHandle`（另有 success/warning/error/confirm/create） |
| Button | 按钮（loading / icon / block / href 链接） | `Button(text="提交", type="primary", loading=True)`；`Button(text="搜索", icon=Search(size=14))`；`Button(text="块级", block=True)`；`Button(text="官网", href="https://example.com")` |
| Message | 消息提示（loading / key 原地更新） | `window.message.success("成功")`；`window.message.loading("提交中", key="submit")` → `window.message.success("完成", key="submit")`（同一条目更新） |
| Notification | 通知（severity 方法 / open） | `window.notification.success("成功", "操作完成")`；`window.notification.open(title="标题", description="内容")`；底层：`Notification().add_item(NotificationItem(...))` |
| Tooltip | 文字提示（组件内容 / 多触发方式） | `Tooltip(title="提示", child=Button(text="悬停查看"))`；`Tooltip(component=Column(...), trigger=["hover", "click"], child=...)` |
| Popover | 气泡卡片（组件内容 / 多触发方式） | `Popover(title="标题", content="内容", child=Button(text="点击查看"))`；`Popover(content=Column(...), trigger=["hover", "focus"], child=Input(...))` |
| Popconfirm | 气泡确认框（确认 / 取消 / 异步 loading / 四方向） | `Popconfirm(title="确认删除？", ok_type="danger", child=Button(text="删除"), on_confirm=fn)`；`Popconfirm(..., description="不可恢复", trigger="hover")` |
| ModalMask | 裸模态遮罩（原生扩展） | `ModalMask(child=Text(text="内容"))`；命令式：`window.modal_mask.show(child=...)` 返回 `OverlayHandle`（关闭后自动销毁） |
| Drawer | 抽屉（size / closable / extra / footer） | `Drawer(title="标题", size="large", footer=Button(text="确定"), child=Text(text="内容"))`；命令式：`window.drawer.open(child=..., placement="right", size=520)` |
| Alert | 警告提示（banner / action） | `Alert(title="提示", description="内容", type="warning", banner=True, action=Button(...))` |
| Result | 结果页（success / error / info / warning / 403 / 404 / 500） | `Result(status="success", title="提交成功", extra=[Button(text="返回")])`；`Result(status="404", sub_title="页面不存在")` |
| Spin | 旋转加载 / 包裹内容（tip / delay） | `Spin(size=20)`；`Spin(tip="加载中...", delay=2.0)` |
| DotLoading | 三点加载指示器 | `DotLoading()`；`DotLoading(dot_count=5, size=24)` |
| SimpleLoading | 简洁旋转加载指示器 | `SimpleLoading()`；`SimpleLoading(size=24, color=...)` |
| Skeleton | 骨架屏（头像 / 标题 / 段落 / 脉冲动画 / 子组件） | `Skeleton()`；`Skeleton(avatar=True, active=True)`；`Skeleton(loading=loaded, child=content)`；`SkeletonButton(block=True)` / `SkeletonAvatar(size="large")` |
| SkeletonImage / SkeletonInput / SkeletonNode | 骨架屏占位块（图片 / 输入框 / 任意节点） | `SkeletonImage()`；`SkeletonInput(size="small")`；`SkeletonNode(height=48, width=200)` |
| Fullscreen | 全屏覆盖 | `Fullscreen(child=Text(text="内容"))`；命令式：`window.fullscreen.enter(child=...)` / `exit()` |
| Console | 控制台 | `Console().info("日志")` |

### 导航组件 (navigation/)

| 组件 | 用途 | 示例 |
|------|------|------|
| Tabs | 选项卡（line / card / editable-card / 竖向 / 附加内容 / icon） | `Tabs(items=[TabItem(key="t1", label="标签1", children=..., icon=Search(size=14), closable=True)], active_key="t1", type="card", tab_position="left", tab_bar_extra_content=Row(...), on_edit=lambda key, action: ...)` |
| Menu | 菜单（水平 / 纵向 / 内联 / 收起图标栏；浮层级联、长列表面板内滚动、水平栏 `…` 溢出折叠、弹层宽度上限 + 长标签省略、danger / disabled、单选 / 多选、hover \| click 触发、延迟、键盘导航） | `Menu(items=[MenuItem("home", "首页"), MenuItem("user", "用户管理", children=[MenuItem("list", "列表")]), MenuItem("delete", "删除", danger=True)], mode="horizontal", multiple=False, trigger_submenu_action="hover", on_select=lambda info: print(info["key"], info["key_path"]))` |
| Dropdown | 下拉菜单（click/hover 或多触发 / danger / disabled / divided / 受控 open） | `Dropdown(child=Button(text="操作"), menu=[MenuItem("edit", "编辑"), MenuItem("delete", "删除", danger=True)], trigger="click", on_select=func)`；`Dropdown(child=..., menu={...}, trigger=["click", "hover"])` |
| Breadcrumb | 面包屑 | `Breadcrumb(items=[BreadcrumbItem(title="首页", path="/")])` |
| Pagination | 分页 | `Pagination(total=100, page_size=10, current=1, on_change=lambda page, size: ...)` |
| Steps | 步骤条 | `Steps(items=[StepItem(title="第一步", content="说明")], current=0)` |

### 图表组件 (chart/)

| 组件 | 用途 | 示例 |
|------|------|------|
| Chart | 图表（折线/柱状/饼图等） | `Chart(type="line", data=[...], labels=[...])` |

### 效果组件 (effects/)

| 组件 | 用途 | 示例 |
|------|------|------|
| Opacity | 透明度 | `Opacity(opacity=0.5, child=...)` |
| Transform | 变换（位移/旋转/缩放） | `Transform(dx=10, rotation=45, child=...)` |
| ClipRect | 矩形裁剪 | `ClipRect(child=...)` |
| ClipPath | 路径裁剪 | `ClipPath(builder=func, child=...)` |
| Shadow | 阴影 | `Shadow(offset_x=2, offset_y=2, blur_radius=4, child=...)` |
| Border | 描边 | `Border(color=..., border_width=2, child=...)` |
| Background | 背景 | `Background(color=..., radius=8, child=...)` |
| Visible | 显隐（等价 `Show(keep_alive=True)`，隐藏保留状态） | `Visible(when=flag, child=...)` |
| Disabled | 禁用 | `Disabled(disabled=True, child=...)` |

> 💡 `ClipPath` / `Shadow` / `Border` / `Background` 不在 `tiny_gui.ui` 顶层导出，需从 `tiny_gui.ui.effects` 导入。

### 控制流组件

| 组件 | 用途 | 示例 |
|------|------|------|
| For | 循环渲染 | `For(each=todos, builder=lambda item: Text(text=item))` |
| Show | 条件渲染（支持 fallback / keyed） | `Show(when=flag, builder=lambda: Text(text="内容"), fallback=lambda: Text(text="占位"))` |
| Switch + Match | 多分支 | `Switch(cases=[Match(when=cond, builder=lambda: Text(text="A")), Match(when=None, builder=lambda: Text(text="else"))])` |
| ThemeScope | 子树主题（对标 antd `ConfigProvider` / Flutter `Theme`） | `ThemeScope(theme=my_theme, child=lambda: Page())` |

> 💡 配合 `create_signal(list)` 使用：`set_todos(todos() + [item])` 构造新列表触发更新。For 自动响应信号变化。
> 控制流 `Switch` 与 `Match` 从 `tiny_gui.ui.control_flow` 导入；顶层 `tiny_gui.Switch`
> 与 `tiny_gui.ui.Switch` 都是表单开关（0.11 起）。

### 浮层 / 系统组件

| 组件 | 用途 | 示例 |
|------|------|------|
| OverlayComponent | 自定义浮层组件基类（声明式显隐 + `default_layer`） | `class MyPanel(OverlayComponent): default_layer = "popover"` |
| Shortcuts | 快捷键绑定（拦截 KEY_DOWN / 鼠标事件，沿树查找 Actions） | `Shortcuts(shortcuts={Shortcut(key="ctrl+s"): "save"}, child=page)` |
| Actions | action 名称 → 回调映射（供 Shortcuts 执行） | `Actions(actions={"save": save}, child=page)` |

---

## 🎨 主题系统

### 设计令牌系统

Tiny GUI 采用**四层 token 模型**（[ADR 0006](https://github.com/ye-xue/tiny_gui/blob/main/docs/adr/0006-theme-token-layers.md)）：

```text
SeedTokens → Map（AntD map token）→ Alias（Theme 公开集合）→ Component（组件 schema）
```

`SeedTokens` 配置种子，`Theme` 同时暴露 Map token（`primary_bg` / `primary_hover` /
`primary_active` …）与 Alias token；组件通过 `_component_tokens.py` / `_metrics.py`
消费组件级颜色与尺寸，不在组件内拼 token 名。

> 应用代码可直接读取 Map token；**自定义组件实现**请只读 Alias + Component token（Map 只用于覆盖，不在组件内拼 token 名）。

```python
from tiny_gui.theme import theme_manager

theme = theme_manager.current_theme

# 颜色系统（Map / Alias token 均为 Color 实例）
theme.primary           # 主色（AntD colorPrimary）
theme.primary_bg        # 浅色选中面（AntD colorPrimaryBg）
theme.primary_hover     # 悬停（AntD colorPrimaryHover）
theme.primary_active    # 点击（AntD colorPrimaryActive）
theme.text              # 正文（AntD colorText）
theme.bg_container      # 容器背景

# 字体系统
theme.font_size_base    # 14px
theme.font_size_lg      # 16px
theme.line_height_base  # 22px（行高令牌：sm/base/lg/xl 与字号配对）

# 间距系统（4px 网格）
theme.spacing_xs        # 8px
theme.spacing_sm        # 12px

# 圆角系统
theme.border_radius_sm  # 小圆角
theme.border_radius     # 默认圆角

# 控件高度三档
theme.height_large      # 40px

# 代码/终端表面（代码块等显式使用，两个主题下均为深色）
theme.bg_code
# Console 默认底色改为跟随 bg_container（亮色白底 / 暗色深底），
# 边框 / 圆角默认 theme.border + 1px / theme.border_radius
```

> 组件专属尺寸（Tag 高度、Switch 宽高、Modal 宽度等）不再平铺在 `Theme` 上，
> 统一走 `ui/_metrics.py` 的 schema；用户通过 `SeedTokens(components=...)` 覆盖。

### 主题切换与组件级覆盖

```python
from tiny_gui.theme import SeedTokens, Theme, theme_manager

# 切换主题（按注册名切换，不做暗色智能切换）
theme_manager.set_theme('light')    # 浅色主题
theme_manager.set_theme('dark')     # 深色主题（AntD darkAlgorithm）

# 创建并注册自定义主题
theme_manager.register(Theme(SeedTokens(
    name='my_theme',
    color_primary='#FF5722',                 # 自定义种子（全部 map token 重算）
    overrides={'font_size_sm': 13},          # token 级最终覆盖
    components={                             # 组件级颜色 + 尺寸覆盖
        'Button': {'bg': '#FF5722', 'height': 40},
        'Tag': {'height': 24},
    },
)))
theme_manager.set_theme('my_theme')

# 紧凑主题（AntD compactAlgorithm 等价：字号 10/12/14/16，三档高度 21/28/35）
theme_manager.register(Theme(SeedTokens(name='light-compact', compact=True)))
theme_manager.register(Theme(SeedTokens(name='dark-compact', is_dark=True, compact=True)))
theme_manager.set_theme('light-compact')
```

优先级：**实例参数 > 组件覆盖 > size 档位 / 组件 schema 默认**。
`components` 的未知组件 / key / 类型会抛 `ValueError`。

组件级覆盖覆盖**全部公开组件**（Phase 3 起）：表单状态控件（Checkbox / Radio /
Switch / Slider / Rate / Progress / Segmented）、展示（Avatar / Badge / Collapse /
Divider / Carousel / Empty / Icon / Scrollbar / Skeleton）、导航与反馈
（Breadcrumb / Dropdown / Tooltip / Popover / Splitter）都有稳定的颜色与尺寸
token key；Picker 家族等以尺寸 / 字号 token 为主（颜色走 Input / Select 的
共享语义）。例如：

```python
SeedTokens(components={
    'Checkbox': {'checked_bg': '#722ed1', 'border_radius': 6},
    'Tooltip': {'bg': '#1f1f1f', 'text': '#ffffff', 'font_size': 13},
    'Collapse': {'header_bg': '#fafafa', 'header_bg_hover': '#f5f5f5'},
})
```

逐组件 key 表与 antd（6.6.8）对照见
[GUIDE_implementation_patterns.md §6.4.3 / §6.4.4](https://github.com/ye-xue/tiny_gui/blob/main/docs/GUIDE_implementation_patterns.md#643-phase-3剩余组件-token-与公开子集)。

> raw style 入口（`TableColumn.cell_style` / `Table.row_classes` /
> `RowSeriesNumber.style` / Descriptions 的 `label_style`）同样接受语义色名：
> `cell_style=lambda *_: {"color": "primary"}` 会跟随主题切换。

### 实例级颜色（ColorLike）

所有组件颜色参数统一接受 `Color` 或颜色字面量：`"#RGB"` / `"#RRGGBB"` /
`"#RRGGBBAA"` / `"rgb(...)"` / `"rgba(...)"` / RGB(A) 元组；赋值时归一化为
`Color`，非法值立即抛 `ValueError`，`effective_xxx` 恒返回 `Color`。语义色名
（`"primary"` / `"success"` 等）仍只在 Button / Tag / Text / Timeline 等
「语义色」参数上有效。

```python
Button("提交", color="#722ed1")            # 只影响该实例
Tag("自定义", color="rgb(114, 46, 209)")
Rate(color=Color.from_hex("#fa8c16"))     # 等价写法
Rate(color="#fa8c16")                     # P0 起同样可用
```

### 子树主题（ThemeScope）

`ThemeScope` 把固定主题作用到子树（对标 antd `ConfigProvider` / Flutter
`Theme`）：子树内挂载 / 布局 / 绘制 / 事件回调读到的
`theme_manager.current_theme` 都是作用域主题，全局主题与其它子树不受影响；
主题沿 `logical_parent` 继承，浮层子树同样生效。

```python
from tiny_gui.theme import SeedTokens, Theme
from tiny_gui.ui import ThemeScope

brand = Theme(SeedTokens(name="brand", color_primary="#722ed1"))
ThemeScope(theme=brand, child=lambda: Page())     # 只影响 Page 子树
# 也可以引用已注册主题名：ThemeScope(theme="brand", ...)
```

- 全局 `theme_manager.set_theme(...)` 不改变作用域主题；作用域内组件的主题变更
  通知会在作用域主题下重建（不会误用全局主题）。
- 运行期 `scope.theme = ...` 会重建子树；`ThemeScope(theme=...)` 的 `theme`
  必须是 `Theme` 或已注册主题名。
- 限制：`font_family` 是进程级默认族，不随子树主题切换。

### 组件领域枚举 ⭐

0.11 起组件按语义使用领域枚举，不再共用一个 `ComponentType`：

```python
from tiny_gui.ui import Button, Tag, Text, ButtonType, ButtonColor, TextType

Button(text="确认", type=ButtonType.PRIMARY)
Button(text="删除", color=ButtonColor.DANGER)
Button(text="取消", type="default")
Tag(text="成功", color="success")
Text(text="注意", type=TextType.WARNING)
```

常用枚举：`ButtonType` / `ButtonVariant` / `ButtonColor` / `ButtonShape`、
`TagVariant`、`TextType`、`AlertType`、`ProgressType`、`InputVariant`、
`ModalType`、`MessageType`、`NotificationType`、`ConsoleType`、`DividerOrientation` / `DividerVariant` / `DividerTitlePlacement`、
`DrawerPlacement`、`StepsOrientation`、`AvatarShape`、`NotificationPosition`、`SortOrder`。

### 组件尺寸枚举 (ComponentSize) ⭐

```python
from tiny_gui.ui import Button, ComponentSize

Button(text="小按钮", size=ComponentSize.SMALL)
Button(text="默认按钮", size=ComponentSize.MEDIUM)
Button(text="大按钮", size=ComponentSize.LARGE)
```

**可用值：** `SMALL` | `MEDIUM` | `LARGE`（`small` / `medium` / `large`）

> 💡 也支持传字符串（自动转换）：`type="primary"`、`size="small"`。
> 枚举字符串按小写、忽略 `_`/`-` 匹配（`"topRight"` / `"top_right"` 等价）。

---

## 🎭 浮层与窗口服务

窗口里只有两类东西：**内容**（`window.add_child(...)`）和**浮层**。浮层按语义分层
（`loading` / `modal` / `message` / `notification` / `popover` / `tooltip` / `fullscreen`），
天然绘制在内容之上，**z 序 = 条目插入序（后显示的在上）**；层名只提供默认
`barrier` / `focus_trap` 与布局约束。组件在哪里声明就属于哪里，`layer=` 不改变归属。

```python
# 内容
window.add_child(Column(children=[...]))

# 浮层：命令式放置，返回句柄
handle = window.show_overlay(panel, layer="modal", barrier=True)
handle.close()     # 隐藏，实例与层保留可再次 open
handle.dispose()   # 销毁并移除层（终态）

window.overlays    # 当前活动浮层组件（插入序，底 → 顶，只读）
```

`layer` 声明命名层并推断 `barrier`（事件穿透）默认值：

| layer | barrier | 说明 |
|:---|:---|:---|
| `loading` | 是（LoadingService 默认阻塞，`blocking=False` 放行） | 加载遮罩 |
| `modal` | True | 模态框 / Modal / ModalMask / Drawer |
| `fullscreen` | True | 全屏覆盖 / Fullscreen |
| `message` | False | 消息提示 |
| `notification` | False | 通知 |
| `popover` | False | 气泡卡片 / Select / Menu / Picker |
| `tooltip` | False | 文字提示 |

> `barrier` 可用 `barrier=` 覆盖层默认值；`layer="base"` 无意义（内容不是浮层）。
> 浮层参与窗口布局与 resize 通知，不需要业务代码手工布局。
> 层名不决定 z 序：后触发（adopt / show / 服务新增条目）的浮层在上；需要显式调整时用
> `handle.to_front()` / `handle.to_back()`（全局，跨层）。

**全局反馈（推荐服务）：**

```python
window.message.success("操作成功！")
window.message.warning("请注意！")
window.notification.open(title="构建完成", description="产物已写入 dist/")
window.loading.show("加载中"); window.loading.hide()
```

> `message` / `notification` 的 `duration` 单位为秒（`0` = 不自动关闭）；消息关闭用
> `window.message.destroy(id 或 MessageItem)`（无参数清空全部），`on_close` 在条目
> 真正移除后回调一次。

> 高级：需要作用域隔离（嵌套宿主）或自定义层集合时，可直接使用 `OverlayHost`
> 组件；普通应用无需关心——`Window` 已自带默认根宿主。详见
> [GUIDE_overlay.md](https://github.com/ye-xue/tiny_gui/blob/main/docs/GUIDE_overlay.md)。

### 实时性能浮层

`window.perf_overlay` 是 per-window 的实时性能 HUD：FPS 主数值 + 最近 5 秒
**FPS 波动图** + 帧间隔 / 绘制耗时 / 布局 / 事件 / 动画数 / 队列等指标，默认停靠在
右上角（可切四角）。

```python
window.perf_overlay.show()                 # 显示（首次懒创建）
window.perf_overlay.toggle()               # 显示 / 隐藏
window.perf_overlay.show(target_fps=120)   # 覆盖目标刷新率（默认读取显示器）
window.perf_overlay.view.corner = "bottomLeft"   # 四角停靠，随 resize 跟随
window.perf_overlay.hide()
window.enable_frame_metrics(True)          # 不显示浮层时手动开启轻量帧采样
```

| 指标 | 含义 |
|:---|:---|
| `FPS` | 最近 1 秒实际提交帧率（> 目标 90% 绿 / > 60% 黄 / 其余红） |
| `FRAME` | 最近 1 秒平均帧间隔（`1000 / FPS`） |
| `CPU` | 整帧耗时 P50（动画 + 布局 + 绘制，毫秒） |
| `LAYOUT` | 布局耗时 P50（仅统计发生布局的帧） |
| `DRAW` | 绘制耗时 P50（begin/clear + 组件绘制 + end，不含布局） |
| `EVENT` | 事件处理耗时 P50（最近 1 秒） |
| `EVT/s` | 最近 1 秒事件频率 |
| `ANIM` | 当前活跃动画数（不含已暂停项） |
| `LAYERS` | 当前视觉层数（内容层 + 活动浮层） |
| `P95` | 整帧耗时 P95（反映尖峰） |
| `JANK` | 最近 1 秒内超过目标帧间隔 1.5 倍的帧数 |
| `DROP` | 最近 1 秒估算丢帧数 |
| `QUEUE` | 事件循环待处理任务数 |

- 浮层可见期间由动画设施驱动**连续帧**，因此 FPS 是窗口真实可达到的提交帧率；
  分层渲染（DComp）下只重绘浮层视觉组，单层后端会整窗重绘（实时观测的固有成本）。
- 数据源是 `window.frame_metrics`：**默认关闭**；显示浮层、调用
  `window.enable_frame_metrics(True)` 或 `enable_perf_stats(True)` 后才开始记录
  （开启时约 3µs/帧、70KB/窗口）。`LAYOUT` / `DRAW` / `EVENT` 等分阶段计时只在
  浮层可见或 `enable_perf_stats=True` 时开启；全部关闭时每帧零额外采样，
  不产生额外渲染、事件计时或日志。
- 关闭按钮、四角停靠与 `on_close` 回调见
  [GUIDE_perf_overlay.md](https://github.com/ye-xue/tiny_gui/blob/main/docs/GUIDE_perf_overlay.md)。

---

## ⚡ 响应式系统

Tiny GUI 采用 **SolidJS 风格的响应式系统**，提供函数式 API、细粒度更新和自动依赖追踪。

### SolidJS 风格 API

#### create_signal - 创建响应式信号

```python
from tiny_gui import create_signal

# 创建信号（返回 getter, setter）
count, set_count = create_signal(0)
name, set_name = create_signal("Alice")

# 读取值（调用 getter）
print(count())  # 0
print(name())   # "Alice"

# 设置值（调用 setter）
set_count(10)
set_name("Bob")

# 使用 updater 函数
set_count.update(lambda c: c + 5)  # count() => 15
```

#### create_memo - 计算属性

```python
from tiny_gui import create_signal, create_memo

count, set_count = create_signal(5)

# ✅ 自动追踪依赖
double = create_memo(lambda: count() * 2)
message = create_memo(lambda: f"Count is {count()}")

print(double())    # 10
print(message())   # "Count is 5"

# 修改源信号，memo 自动更新
set_count(7)
print(double())    # 14
print(message())   # "Count is 7"
```

#### create_effect - 副作用管理

```python
from tiny_gui import create_signal, create_effect

count, set_count = create_signal(0)

# ✅ 自动追踪依赖的信号
# effect 会立即执行一次，并在依赖变化时重新执行
cleanup = create_effect(lambda: print(f"Count changed to: {count()}"))
# 输出: Count changed to: 0

set_count(1)  # 输出: Count changed to: 1
set_count(2)  # 输出: Count changed to: 2

# 清理 effect（停止监听）
cleanup()
set_count(3)  # 不会输出
```

#### create_signal - 响应式列表

```python
from tiny_gui import create_signal, For
from tiny_gui.ui import Text

todos, set_todos = create_signal([
    {"id": 1, "text": "学习", "done": False},
])

# ✅ 通过 setter 构造新列表触发更新
set_todos(todos() + [{"id": 2, "text": "编码", "done": False}])   # 追加
set_todos([t for t in todos() if t is not todo])                   # 移除
set_todos([t if t is not todo else {**todo, "done": True} for t in todos()])  # 单项更新
set_todos([])                                                      # 清空

# ✅ 直接绑定 For
For(each=todos, builder=lambda item: Text(text=item["text"]))
```

#### 链式计算属性

```python
from tiny_gui import create_signal, create_memo

count, set_count = create_signal(2)

# ✅ 链式 memo，自动追踪多层依赖
double = create_memo(lambda: count() * 2)
quadruple = create_memo(lambda: double() * 2)

print(quadruple())  # 8

set_count(3)
print(quadruple())  # 12 (3 * 2 * 2)
```

### 响应式 UI

Tiny GUI 的组件**直接支持响应式属性**，只需将 Signal getter 传给组件即可：

```python
from tiny_gui import create_signal
from tiny_gui.ui import Window, Column, Text, Button

count, set_count = create_signal(0)

window = Window(
    title="Counter",
    width=400,
    height=300,
    children=[
        Column(
            padding=20,
            children=[
                # ✅ 响应式文本 - 直接传入 Signal getter
                Text(text=count, font_size=24),
                
                # ✅ 普通按钮
                Button(
                    text="+1",
                    on_click=lambda e=None: set_count(count() + 1)
                )
            ]
        )
    ]
)

window.run()
```

#### 工作原理

1. **自动识别**：组件构造器直接对 property 赋值，框架在类定义时通过 `_wrap_property_setter` 包装所有 setter；赋值时自动检测是否为响应式值（Signal/Memo getter）
2. **细粒度订阅**：响应式值通过 `bind()` 创建独立订阅，数据变化时只更新对应属性；普通静态值直接走原始 setter
3. **自动重绘**：setter 内自动调用 `request_repaint()`，布局相关属性更新时自动调用 `request_layout()`
4. **运行时切换**：同一属性可在静态值与响应式值之间随时切换，旧绑定自动清理

**详细文档：**
- [响应式系统完整指南](https://github.com/ye-xue/tiny_gui/blob/main/docs/GUIDE_reactive.md)
- [响应式系统速查表](https://github.com/ye-xue/tiny_gui/blob/main/docs/CHEATSHEET_reactive.md)
- [响应式系统完整示例](https://github.com/ye-xue/tiny_gui/blob/main/examples/core/demo_reactive.py) ⭐

---

## 🌱 生命周期

Tiny GUI 提供三阶段生命周期管理：

```python
from tiny_gui.ui import Window, Column, Text

class TimerComponent(Text):
    def __init__(self, **kwargs):
        super().__init__(text="Timer: 0", **kwargs)
        self.counter = 0
        self._timer_id = None
    
    def before_mount(self):
        """挂载前：数据预加载、验证"""
        print("准备启动定时器...")
    
    def on_mount(self):
        """挂载后：启动定时器/建立连接"""
        window = self.get_root_window()
        if window is None:
            return

        def on_tick():
            self.counter += 1
            self.text = f"Timer: {self.counter}"
            self.request_repaint()
        
        self._timer_id = window.timer_manager.set_timer(on_tick, 1000)
    
    def on_unmount(self):
        """卸载前：清理资源"""
        if self._timer_id:
            window = self.get_root_window()
            if window is not None:
                window.timer_manager.kill_timer(self._timer_id)
            self._timer_id = None
```

**生命周期顺序：**

```
mount() 被调用
   ↓
before_mount() - 数据预加载、验证
   ↓
_is_mounted = True
   ↓
on_mount() - 启动定时器、建立连接
   ↓
组件运行中...
   ↓
cleanup() 被调用
   ↓
on_unmount() - 清理资源
   ↓
响应式订阅取消
```

**详细文档：**
- [生命周期管理完整指南](https://github.com/ye-xue/tiny_gui/blob/main/docs/GUIDE_lifecycle.md)
- [完整示例代码](https://github.com/ye-xue/tiny_gui/blob/main/examples/core/demo_lifecycle.py) ⭐

---

## 🧭 路由系统

Tiny GUI 提供完整的路由系统，支持多页面应用的导航管理。

### 基础用法

```python
from tiny_gui.core import Router
from tiny_gui.ui import RouterView, Window, Column, Text, Button

# 1. 创建路由器
router = Router()

# 2. 定义页面组件
class HomePage(Column):
    def __init__(self, **kwargs):
        super().__init__(
            children=[
                Text(text="首页", font_size=24),
                Button(text="去关于页", on_click=lambda e=None: self.get_router().push('/about'))
            ],
            spacing=20,
            padding=40
        )

class AboutPage(Column):
    def __init__(self, **kwargs):
        super().__init__(
            children=[
                Text(text="关于页面", font_size=24),
                Button(text="返回首页", on_click=lambda e=None: self.get_router().back())
            ],
            spacing=20,
            padding=40
        )

# 3. 注册路由
router.add_route('/', HomePage)
router.add_route('/about', AboutPage)

# 4. 创建路由视图
router_view = RouterView()

# 5. 设置导航回调
def on_navigate(route_record):
    router_view.update_route(route_record)

router.on_navigate(on_navigate)

# 6. 导航到初始页面
router.push('/')

# 7. 创建窗口并运行（router 注册在 Window 上，RouterView 自动获取）
window = Window(
    title="路由示例",
    width=800,
    height=600,
    child=router_view,
    router=router
)

window.run()
```

### 参数化路由

```python
# 注册带参数的路由
router.add_route('/user/:id', UserProfilePage)

# 导航时传递参数
router.push('/user/123')

# 在组件中获取参数
class UserProfilePage(Column):
    def __init__(self, id=None, **kwargs):
        self.user_id = id  # 从路由参数获取
        # ...
```

### 查询参数

```python
# 带查询参数导航
router.push('/search?q=python&page=2')

# 在组件中获取查询参数
current_route = router.get_current_route()
search_query = current_route.query.get('q', '')
page = current_route.query.get('page', '1')
```

### 路由守卫

```python
# 定义守卫函数
def auth_guard(route_record, from_route):
    """检查用户是否已登录"""
    if not is_user_logged_in():
        router.push('/login')
        return False  # 阻止导航
    return True  # 允许导航

# 注册带守卫的路由
router.add_route(
    '/dashboard',
    DashboardPage,
    before_enter=auth_guard  # 进入前守卫
)
```

### 命名路由

```python
# 注册命名路由
router.add_route('/user/:id', UserProfilePage, name='user_profile')

# 通过名称导航（推荐）
router.push_by_name('user_profile', params={'id': '123'})
```

### 导航方法

```python
# push - 推入新路由（添加到历史记录）
router.push('/home')

# replace - 替换当前路由（不添加到历史记录）
router.replace('/login')

# back - 返回上一页
router.back()

# 检查是否可以返回
if router.can_go_back():
    router.back()
```

**详细文档：**
- [路由系统完整指南](https://github.com/ye-xue/tiny_gui/blob/main/docs/GUIDE_router.md)
- [路由系统速查表](https://github.com/ye-xue/tiny_gui/blob/main/docs/CHEATSHEET_router.md)
- [完整示例代码（声明式路由表 + 命令式 API）](https://github.com/ye-xue/tiny_gui/blob/main/examples/core/demo_router.py) ⭐

---

## 📚 API 参考

### 核心类

#### Component（组件基类）

```python
class Component:
    # 布局
    def get_preferred_size(self) -> Tuple[float, float]: ...
    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]: ...
    
    # 渲染
    def render(self, context: IGraphicsContext): ...
    
    # 事件
    def handle_event(self, event: Event) -> bool: ...
    def on(self, event_type: EventType, callback: Callable): ...
    
    # 生命周期
    def before_mount(self): ...
    def on_mount(self): ...
    def on_unmount(self): ...
    
    # 请求更新
    def request_layout(self): ...      # 重新布局 + 重绘
    def request_repaint(self): ...     # 仅重绘
```

#### Window（窗口）

```python
window = Window(
    title="标题",
    width=800,
    height=600,
    child=Column(...)  # 或 children=[...]
)
window.run()  # 启动应用

# 关闭窗口并清理资源
window.close()  # 手动关闭窗口，清理所有相关资源
```

**Window.close() 方法功能：**
- 触发组件卸载生命周期 (`unmount`)
- 清理动画管理器、焦点管理器等内部资源
- 清理窗口级定时器（不停止进程事件循环；循环由 App 统一管理）
- 销毁窗口句柄
- 释放渲染器资源

**注意：** 未绑定托盘时，点击窗口标题栏的关闭按钮（X）会自动调用 `close()`；绑定托盘后该操作会隐藏到托盘，不触发窗口销毁。

#### BoxConstraints（布局约束）

```python
# 创建约束
constraints = BoxConstraints(
    min_width=0, max_width=800,
    min_height=0, max_height=600
)

# 便捷方法
BoxConstraints.tight(100, 50)   # 严格约束
BoxConstraints.loose(100, 50)   # 宽松约束
BoxConstraints.expand()          # 无限扩展
```

### 主题 API

```python
from tiny_gui import theme_manager, Theme, SeedTokens

# 读取当前主题 token（Color / int / float）
theme = theme_manager.current_theme
color = theme.primary
font_size = theme.font_size_base
spacing = theme.spacing_sm
radius = theme.border_radius

# 主题管理（按注册名切换，内置 light / dark）
theme_manager.set_theme('dark')
```

### 响应式 API

```python
from tiny_gui import create_signal, create_memo, create_effect

# 创建信号（返回 getter, setter）
count, set_count = create_signal(0)

# 读取值
current = count()

# 设置值
set_count(10)
set_count.update(lambda c: c + 5)  # updater 函数

# 计算属性（自动追踪依赖）
double = create_memo(lambda: count() * 2)

# 副作用（自动追踪依赖）
cleanup = create_effect(lambda: print(count()))

# 响应式 UI - 直接传入 Signal getter
window = Window(
    title="App",
    children=[
        Text(text=count)  # 自动订阅响应式属性
    ]
)
```

### 后台任务 API

```python
from tiny_gui import run_in_background, BackgroundTask, TaskPriority

# 基本用法：后台执行耗时操作，结果回主线程
run_in_background(
    fn=lambda: fetch_data_from_api(),
    on_complete=lambda data: update_ui(data)
)

# 带错误处理
run_in_background(
    fn=lambda: requests.get(url).json(),
    on_complete=lambda data: show_data(data),
    on_error=lambda e: show_error(str(e))
)

# 支持取消
def long_task(task):
    results = []
    for item in large_list:
        if task.is_cancelled():
            return None
        results.append(process(item))
    return results

task = run_in_background(
    fn=lambda t: long_task(t),
    on_complete=lambda r: update_ui(r),
    pass_task=True
)
task.cancel()  # 请求取消

# 多线程场景：指定事件循环
run_in_background(
    fn=fetch_data,
    on_complete=update_ui,
    event_loop=self.event_loop
)

# 指定优先级
run_in_background(
    fn=lambda: preload_data(),
    on_complete=lambda d: cache_data(d),
    priority=TaskPriority.LOW
)
```

---

## 📂 项目结构

```
tiny_gui/
├── src/tiny_gui/
│   ├── core/              # 核心模块
│   │   ├── reactive.py           # SolidJS 风格响应式系统 ⭐
│   │   ├── background.py          # 后台任务管理 ⭐
│   │   ├── router.py             # 路由系统
│   │   ├── timer_manager.py      # 定时器管理
│   │   └── graphics.py           # 图形值类型（Color / Rect / Font）
│   ├── platform/          # 平台适配层
│   │   ├── rendering.py        # IGraphicsContext / IRenderer / Path 接口
│   │   ├── system.py          # ISystem 接口
│   │   ├── window.py          # IWindow 接口
│   │   ├── windows/           # Windows 后端（DComp/D2D 渲染、消息循环、系统服务）
│   │   └── headless/          # Headless 后端（测试用，无窗口）
│   ├── theme/             # 主题系统（四层 token：Seed → Map → Alias → Component）
│   │   ├── theme.py       # SeedTokens / Theme（AntD map token + Alias）
│   │   ├── palette.py     # AntD 色板 / darkAlgorithm / 中性色板
│   │   └── manager.py     # 主题管理器（theme_manager）
│   └── ui/                # UI 组件
│       ├── core.py        # Component 基类 + BoxConstraints
│       ├── window/        # Window 子系统（窗口 / 事件分发 / 托盘 / 对话框）
│       ├── overlay/       # 浮层宿主 / 句柄 / 放置 / 条目记录
│       ├── services/      # 窗口级反馈服务（message / notification / dialog / modal / drawer / loading / fullscreen）
│       ├── _component_tokens.py # 组件颜色 resolver
│       ├── _metrics.py    # 组件尺寸 / 间距 schema
│       ├── display/       # 展示组件
│       ├── form/          # 表单组件
│       ├── layouts/       # 布局组件
│       ├── feedback/      # 反馈组件
│       ├── navigation/    # 导航组件
│       ├── effects/       # 效果包装器（Opacity / Transform / ClipRect 等）
│       ├── control_flow/  # 控制流（Show / Match / For）
│       ├── chart/         # 图表组件
│       └── router_view.py # 路由视图组件
├── examples/              # 示例代码（按模块分类）
│   ├── core/             # 响应式、生命周期、路由、动画、后台任务、快捷键
│   ├── display/          # Button、Text、Tag、Table、Tree、Carousel、Svg 等
│   ├── form/             # Input、Checkbox、Radio、Select、Slider、Switch 等
│   ├── layouts/          # Row、Column、Stack、Container、GridView、ListView 等
│   ├── feedback/         # Modal、ModalMask、Message、Notification、Tooltip、Drawer、Spin 等
│   ├── navigation/       # Menu、Tabs、Breadcrumb、Steps、Pagination
│   ├── control_flow/     # Show、Switch+Match、For、Index
│   ├── effects/          # Opacity、Transform、ClipRect、Shadow、Visible、Disabled 等
│   ├── chart/            # Chart（折线/柱状/饼图等）
│   ├── platform/         # 渲染、系统托盘/自启动、窗口特性（光标/DPI/刷新率）
│   └── demo_complete.py  # 综合示例（多组件集成）
├── docs/                  # 文档
│   ├── GUIDE_*.md         # 完整指南（详细教程）
│   ├── CHEATSHEET_*.md    # 速查表（快速参考）
│   ├── MIGRATION_0.8.md   # 0.7 → 0.8 迁移指南
│   ├── MIGRATION_0.9.md   # 0.8 → 0.9 主题迁移指南
│   ├── MIGRATION_0.10.md  # 0.9 → 0.10 App 多窗口迁移指南
│   ├── MIGRATION_0.11.md  # 0.10 → 0.11 Ant Design 语义迁移指南
│   ├── MIGRATION_0.12.md  # 0.11 → 0.12 布局词汇收敛（Row/Col 栅格）
│   ├── MIGRATION_0.13.md  # 0.12 → 0.13 AntD 6 公共 API 收口
│   ├── MIGRATION_0.14.md  # 0.13 → 0.14 布局词汇恢复 Flutter 语义
│   ├── MIGRATION_0.20.md  # 0.19 → 0.20 动效体系与 Menu 交互对齐
│   ├── MIGRATION_0.21.md  # 0.20 → 0.21 ComponentToken 全量铺开
│   ├── MIGRATION_0.22.md  # 0.21 → 0.22 拖拽区改为事件期（DragArea）
│   └── adr/README.md      # 架构决策记录索引
└── tests/                 # 单元测试
```

### 📚 文档导航

- 完整教程：`docs/GUIDE_*.md`（实时性能浮层见 [GUIDE_perf_overlay.md](https://github.com/ye-xue/tiny_gui/blob/main/docs/GUIDE_perf_overlay.md)）
- 设计规范：[视觉设计规范](https://github.com/ye-xue/tiny_gui/blob/main/docs/GUIDE_design.md)（所有组件：全局规则 + 自研组件逐项规范，antd 对应组件按 antd 官方组件级细节）
- 速查表：`docs/CHEATSHEET_*.md`
- 迁移指南：[MIGRATION_0.8.md](https://github.com/ye-xue/tiny_gui/blob/main/docs/MIGRATION_0.8.md) / [MIGRATION_0.9.md](https://github.com/ye-xue/tiny_gui/blob/main/docs/MIGRATION_0.9.md) / [MIGRATION_0.10.md](https://github.com/ye-xue/tiny_gui/blob/main/docs/MIGRATION_0.10.md) / [MIGRATION_0.11.md](https://github.com/ye-xue/tiny_gui/blob/main/docs/MIGRATION_0.11.md) / [MIGRATION_0.12.md](https://github.com/ye-xue/tiny_gui/blob/main/docs/MIGRATION_0.12.md) / [MIGRATION_0.13.md](https://github.com/ye-xue/tiny_gui/blob/main/docs/MIGRATION_0.13.md) / [MIGRATION_0.20.md](https://github.com/ye-xue/tiny_gui/blob/main/docs/MIGRATION_0.20.md) / [MIGRATION_0.21.md](https://github.com/ye-xue/tiny_gui/blob/main/docs/MIGRATION_0.21.md) / [MIGRATION_0.22.md](https://github.com/ye-xue/tiny_gui/blob/main/docs/MIGRATION_0.22.md)
- 架构决策：[docs/adr/](https://github.com/ye-xue/tiny_gui/blob/main/docs/adr/README.md)

---

## 🪟 平台支持现状

Tiny GUI 的平台层通过抽象接口解耦。生产后端当前仅有 Windows；同时提供**完整的 Headless 后端**（纯 Python 桩，测试/CI 可运行，不产生像素输出）：

| 平台 | 状态 | 渲染后端 | 说明 |
|------|------|----------|------|
| **Windows 7+** | ✅ 完整支持 | DComp 分层合成（Win8.1+，默认）/ D2D（Win7 回退） | 主开发与测试平台，所有功能可用 |
| **Headless（任意平台）** | ✅ 测试/CI 后端 | 纯 Python 桩（记录绘制调用） | `TINY_GUI_BACKEND=headless` 显式启用，配合 `HeadlessRunner` 驱动帧与事件 |
| **macOS** | ❌ 未实现 | — | 抽象层 `IRenderer` / `ISystem` / `IWindow` 已就绪，待实现 Core Graphics 后端 |
| **Linux** | ❌ 未实现 | — | 抽象层已就绪，待实现 Cairo / X11 后端 |

### 后端选择

后端解析是**惰性**的：`import tiny_gui` 不触发后端选择（纯逻辑模块始终可用），首次平台使用（访问三个别名 / `get_platform_backend()` / `get_system()` / `get_message_loop()` / 创建 `Window`）才按候选链解析：

```bash
# 默认：Windows 用 DComp（Win8.1+），失败或旧系统回退 D2D；非 Windows 平台首次平台使用抛 NotImplementedError（提示 headless）
python app.py

# Headless：测试/CI 环境驱动完整框架生命周期（无窗口、无像素输出）
TINY_GUI_BACKEND=headless python -m pytest
```

```python
from tiny_gui.platform import get_platform_backend, list_platform_backends

print(get_platform_backend())      # "windows" 或 "headless"
print(list_platform_backends())    # 当前平台可用后端，如 ["windows", "headless"]
```

选择规则：

- `TINY_GUI_BACKEND` 未设置或 `auto`：win32 默认候选 `windows`；其他平台无默认候选（首次解析报错并提示 headless）
- 显式值支持**逗号分隔候选链**（如 `windows,headless`），从左到右尝试直到成功（平台不匹配的候选跳过）
- 未知后端名立即 `ValueError`；环境变量应在首次平台使用前设置
- 也可在代码中程序化设置（优先于环境变量）：`tiny_gui.platform.hints.set_hint(hints.BACKEND, "headless")`

`get_capabilities()` 返回当前后端的能力声明（`BackendCapabilities`，见 `platform/capabilities.py`）：查询类/操作类 API 在能力为 `False` 时遵循降级契约（安全默认值 / 返回 False / no-op + 日志）。

Headless 后端下 `Window` 可正常构造，推荐用 `HeadlessRunner` 手动驱动帧与事件（见 `tests/conftest.py` 的 fixtures）。

### 渲染器选择（Windows）

Windows 后端提供 `DCompRenderer`（DirectComposition 分层合成，Win8.1+，默认）与 `D2DRenderer`（Direct2D DC 单层，Win7 兼容）。`TINY_GUI_RENDERER=auto|dcomp|d2d` 控制选择，默认 `auto`：探测 DComp 成功后使用分层合成，否则回退 D2D；须在创建 `Window` 前设置。分层模式按脏层局部重绘，D2D 模式整窗重绘，组件代码无差异。

```bash
# 强制使用 D2D 单层渲染（例如排查分层合成问题）
TINY_GUI_RENDERER=d2d python app.py
```

### 多窗口运行时

0.10 起由 `App` 持有唯一 `EventLoop` 与线程级平台消息循环；窗口只是注册项。组件归属由组件树解析（mount 缓存 + 父链），`active_window` 仅用于应用级命令。平台层通过 hwnd 路由表支持多 HWND，D2D 共享工厂按 renderer 引用计数、DComp 设备链进程级共享。

单窗口兼容入口 `render()` / `Window.run()` 保留，内部委托隐式 `App`。`get_current_window()` / `set_current_window()` 已删除，迁移见 [docs/MIGRATION_0.10.md](https://github.com/ye-xue/tiny_gui/blob/main/docs/MIGRATION_0.10.md)。

### 抽象层设计

平台无关代码位于 `core/`、`theme/`、`ui/`，通过以下接口与平台层交互：

- [`IRenderer`](https://github.com/ye-xue/tiny_gui/blob/main/src/tiny_gui/platform/rendering.py) - 渲染抽象（绘制矩形/文本/路径/图片等）
- [`ISystem`](https://github.com/ye-xue/tiny_gui/blob/main/src/tiny_gui/platform/system.py) - 进程级系统服务抽象（托盘/剪贴板/对话框/自启动/热键/主题）
- [`IWindow`](https://github.com/ye-xue/tiny_gui/blob/main/src/tiny_gui/platform/window.py) - 每窗口抽象（创建/输入/窗口状态）
- [`IMessageLoop`](https://github.com/ye-xue/tiny_gui/blob/main/src/tiny_gui/platform/message_loop.py) - 进程/主线程级消息循环（阻塞获取/唤醒/非阻塞排空）

新增平台后端只需实现这四个接口、提供能力声明（`get_backend_capabilities()`）并在 `platform/__init__.py` 的后端注册表（`_BACKEND_SPECS`）中登记（按需声明支持平台），无需改动 `ui/` 层组件代码。非 Windows 平台在**首次平台使用**时抛出 `NotImplementedError`（可用 `TINY_GUI_BACKEND=headless` 切换到 Headless 后端；`import tiny_gui` 本身不受平台限制）。

### 扩展路线

如需支持新平台，主要工作集中在 `platform/` 目录：

1. 实现 `IRenderer` 子类（对应平台的 2D 绘图 API）
2. 实现 `ISystem` 子类（对应平台的系统服务：托盘/剪贴板/对话框/自启动/热键/主题）
3. 实现 `IWindow` 子类（对应平台的每窗口方法）
4. 实现 `IMessageLoop` 子类（对应平台的进程/主线程消息循环）
5. 提供 `get_backend_capabilities()` 能力声明（`platform/capabilities.py`；未支持的能力按降级契约返回安全默认值）
6. 在 `platform/__init__.py` 的后端注册表（`_BACKEND_SPECS`）中登记新后端（惰性导入 + 候选链自动接入；内置后端见同文件的 windows / headless 载入分支）
7. 接入 `tests/platform/conformance/` 一致性矩阵（`IGraphicsContext` / `IRenderer` / `ISystem` / `IWindow` / `IMessageLoop` / 能力声明 双后端契约断言）

---

## 🎯 总结

Tiny GUI 采用现代化的架构设计：

1. **主题系统** - Ant Design v6 风格，四层设计令牌 + 组件级覆盖
2. **布局系统** - Flutter 风格约束布局，逻辑像素
3. **渲染系统** - 三层架构，自动 DPI 缩放
4. **事件系统** - 冒泡机制，逻辑像素坐标
5. **响应式系统** - SolidJS 风格函数式 API，细粒度更新 ⭐
6. **响应式组件** - 直接传入 Signal getter，自动订阅和更新 ⭐
7. **生命周期** - 三阶段管理，资源自动清理
8. **路由系统** - 页面导航、参数传递、路由守卫、历史记录
9. **后台任务** - Web Worker 风格后台执行，结果安全回主线程

**核心优势：**
- ✅ **模块化** - 清晰的目录结构，职责分离
- ✅ **可扩展** - 添加新组件无需修改 Window
- ✅ **易维护** - 零耦合架构，组件自治
- ✅ **高性能** - Flutter 风格单次遍历布局；DComp 分层合成按脏层局部重绘（D2D 单层回退）
- ✅ **类型安全** - 完整的类型提示，IDE 智能提示
- ✅ **现代 API** - SolidJS 风格响应式，简洁直观的组件用法

---

> 💡 **开发者？** 查看 [AGENTS.md](https://github.com/ye-xue/tiny_gui/blob/main/AGENTS.md) 了解架构原则、开发规范和贡献指南。

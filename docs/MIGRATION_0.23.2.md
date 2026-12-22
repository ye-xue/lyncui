# 迁移到 0.23.2：`Dropdown` 参数顺序、主题覆盖与默认布局变化

> 状态：**已发布**（`pyproject.toml` = 0.23.2）。
> 适用范围：0.23.1 → 0.23.2。完整能力、修复与其他变更见
> [CHANGELOG](../CHANGELOG.md#0232---2026-12-22)。
> 本版有破坏性 API / 行为变化：按位置传 `Dropdown` 参数、覆盖 `Dropdown.padding`、读取
> 旧主题解析键或依赖 `Dropdown` 默认行密度的代码需要核对。常规关键字调用且只依赖公开配置 /
> 回调的代码通常无需修改，可直接使用 `on_title_click` 和新滚动条。

## 0. 变更总览

| 变化 | 影响范围 | 处理入口 |
|:---|:---|:---|
| `Dropdown` 新参数 `on_title_click` 插在 `on_select` 与 `menu_width` 之间 | 以位置实参传入 `menu_width` / `disabled` 的调用 | §1 |
| `Dropdown` 改用 `menu` schema / `Menu` 同名色板；`padding` 覆盖不再接受，`border_radius` 输入映射为 `panel_border_radius`，解析结果的键集合改变 | 定制 `components["Dropdown"]`、读取解析后的 token / metrics 的代码与测试 | §2 |
| 根面板与级联面板共用 `MenuPanel`；默认行间距由 0 变为 4px，紧凑主题沿用 `menu` 行高与字号 | 依赖精确默认高度、外观快照或旧私有面板成员的代码与测试 | §3 |

## 1. `Dropdown`：新增回调后的位置参数

`0.23.1` 的构造器从 `on_select` 直接进入 `menu_width` / `disabled`；`0.23.2` 把
`on_title_click` 放在 `on_select` 之后：

```python
# 0.23.2 的参数顺序（前略）
Dropdown(
    child, menu, trigger, placement, open, on_open_change, on_select,
    on_title_click, menu_width, disabled, **kwargs,
)
```

原来只把 `child` / `menu` 或前几个参数按位置传入的调用不受影响；已经改用关键字传入
`menu_width=` / `disabled=` 的调用也不受影响。需要检查的是**旧版以第 8、9 个位置实参
传入 `menu_width` / `disabled` 的代码**——新版会重新绑定，而不是给出类型错误：

```python
# 0.23.1：第 8 个位置实参是宽度，第 9 个是禁用状态
# dropdown = Dropdown(btn, items, "click", "bottomLeft", None, None, on_select, 240, True)

# 0.23.2：全部用关键字，明确绑定且不受以后参数顺序影响
dropdown = Dropdown(
    btn,
    items,
    trigger="click",
    placement="bottomLeft",
    on_select=on_select,
    on_title_click=on_title_details,  # 新增；不关心可省略 / 置 None
    menu_width=240,
    disabled=True,
)
```

注意旧调用里紧跟 `on_select` 的 `240` 在新版会被当成 `on_title_click`，`True` 则成为
`menu_width`，且 `disabled` 回到默认 `False`。修正调用点后确认 `dropdown.menu_width == 240`、
`dropdown.disabled is True`，需要时再设置 `dropdown.on_title_click`；该 property 支持运行期
替换或清空。新增回调的 `info` 字典含 `key`、`item`、`key_path`、`event`、`domEvent`，
键盘展开时 `event` / `domEvent` 为 `None`；回调只在标题被点击或键盘展开时触发，鼠标悬停
不触发。详见 [事件指南](GUIDE_event.md)。

**其他入口不需要重排实参**：`ContextMenu(items, on_select, on_close, take_focus, on_title_click)`
把新参数追加在原位置参数之后；`window.context_menu.show(...)` 的选项本来就是仅关键字。

## 2. `Dropdown`：主题覆盖与解析结果

根面板现在消费共享菜单的色板和几何。`components["Dropdown"]` 仍是独立的公开覆盖入口，
不写入 `Menu` 的组件覆盖；默认主题下 `Dropdown` 的色板 / 几何默认值与 `Menu` 相同。
实际绘制面板时，未显式指定颜色或几何的项会保留 `Menu` 下已解析的覆盖，显式写在
`Dropdown` 下的项优先。注意：单独调用 `resolve_component_tokens("Dropdown")` 只根据
`Dropdown` 自己的默认值与覆盖解析，不带入仅在 `Menu` 下写的覆盖，因此不能拿它断言面板
在 `Menu` 有覆盖时的最终颜色；直接检查面板的实际渲染结果，或从你配置的对应组件读取。
对照如下：

| 0.23.1 的写法 / 读取 | 0.23.2 的行为 | 迁移 |
|:---|:---|:---|
| `{"Dropdown": {"panel_bg": "#..."}}` | 继续接受，仍是面板背景颜色；也可在 `Dropdown` 下使用 `Menu` 同名状态色，如 `item_hover_bg`、`item_selected_bg`、`item_color` | 无需改色值；面板中未在 `Dropdown` 下写的项继承 `Menu` 的覆盖，需要独立配色时显式写 `Dropdown` |
| `{"Dropdown": {"border_radius": 12}}` | 仍作为兼容输入接受并映射到 `panel_border_radius`；与规范键同时给出时以 `panel_border_radius` 为准 | 新代码写 `"panel_border_radius": 12` |
| `{"Dropdown": {"padding": 10}}` | **不再接受**；注册 / 解析主题时抛 `ValueError: Unknown token 'Dropdown.padding' ...` | 删除该键；用下面的菜单间距 / 行几何令牌表达新布局 |
| `resolve_component_tokens("Dropdown")["border_radius"]` 或 `["padding"]` | 解析结果中不再有这两个键；半径规范键为 `panel_border_radius`，也没有独立的 `padding`；独立解析不继承 `Menu` 下的覆盖 | 半径改读 `panel_border_radius`；间距改读实际菜单 schema 键；需要包含 `Menu` 覆盖时核对面板实际令牌或从 `Menu` 读取后再叠加用途明确的覆盖 |
| `dropdown_metrics()` 返回 `{"padding": ..., "border_radius": ...}` | 改为返回 `menu` schema 的几何字典，含 `item_height`、`item_pad_x`、`item_margin_y`、`hover_inset`、`font_size`、`panel_border_radius`、`item_border_radius` 等 | 更新几何查询与断言；以实际 `menu_metrics()` / `dropdown_metrics()` 键为准 |

旧 `Dropdown.padding` 是独立外层容器的均匀内边距，默认 4px；共享 `MenuPanel` 没有同义的
单一 `padding` 覆盖，逐像素复刻它也不在兼容承诺内。按目的改用下列令牌：

```python
from tiny_gui import SeedTokens, Theme

theme = Theme(SeedTokens(
    name="compact-dropdown-without-changing-menu",
    components={
        "Dropdown": {
            # 行高 / 上下行间留白：替代原先靠外层 padding 收紧菜单的做法
            "item_height": 32,
            "item_margin_y": 2,
            # 行内左右留白；不要继续写已移除的 "padding"
            "item_pad_x": 12,
            # 旧 borderRadius 的规范键；旧 panel_bg 仍有效
            "panel_bg": "#ffffff",
            "panel_border_radius": 10,
            "item_border_radius": 6,
            "item_hover_bg": "#f5f5f5",
        }
    },
))
```

这些键属于 `menu` schema，类型与校验规则不变（尺寸为有限非负数值、颜色为 `Color` 或
`#RRGGBB` 字符串）；上例只覆盖 `Dropdown`，若想让 `Menu` / `ContextMenu` 共用蓝本，改在
`Menu` 下配置再按需为 `Dropdown` 写差异值。`window.context_menu.show` 的 `on_title_click`
是新增能力，无需修改已有回调签名；它和 `Dropdown` 一样不会因鼠标悬停而调用标题回调。

## 3. `Dropdown`：默认几何、外观与内部结构

`0.23.1` 的 `Dropdown` 根面板是独立容器，内部嵌一套 `Menu` 绘制，滚动由外层 `ScrollView`
承担；`0.23.2` 的根面板与各级子菜单都是共享 `MenuPanel`，级联、延迟关闭和滚动由同一个
`MenuPanelController` 协调。正常使用只涉及公开 `Dropdown` 属性的应用不需要了解内部类；
精确外观 / 尺寸断言与触碰私有字段的代码需要核对下表。

| 默认几何（未自定义主题） | 0.23.1 | 0.23.2 |
|:---|:---|:---|
| 菜单项行高 | 40px | 40px |
| 相邻行间距 | 0px | 4px（`item_margin_y`） |
| 首 / 末行到面板边缘 | 旧容器内边距 4px | `item_margin_y` 4px |
| 行悬停背景左右内缩 | 旧内嵌 `Menu` 的绘制 | `hover_inset` 4px，圆角取 `item_border_radius` |
| 面板默认宽度 / 圆角 | `menu_width` 默认 160px / 8px | `menu_width` 默认 160px / `panel_border_radius` 默认 8px |
| 单 / 四 / 三十项的首选面板高度（无高度上限） | 48 / 168 / 1208px | 48 / 180 / 1324px |
| 紧凑主题关键值 | `dropdown` 的 `padding=2` | `menu` 的 `item_height=32`、`font_size=12`，`item_margin_y=4` |

新公式为 `首选高度 = 项高之和 + item_margin_y × (可见条目数 + 1)`（默认无分割线时为
`40n + 4(n + 1)`）；实际显示高度还会被窗口可用空间、锚点位置与父约束钳制，溢出后由面板
内真实 `Scrollbar` 滚动。不要再沿用旧版 `40n + 8` 的面板高度计算。颜色 / 字号 / 间距只经
主题令牌生效，直接读取解析后的新键即可；需要定制时优先用 §2 的 `components["Dropdown"]`，
不要写入旧私有容器或依赖某个内部子组件序号。

新面板上的非溢出内容不会显示或命中滚动条；溢出时默认滑块采用 `Scrollbar` 的 8px 宽与
`min_thumb_size` 20px，可拖动、点击轨道、滚轮或用键盘滚动。默认外观与旧 3px 指示条不同，
依赖其宽度 / 绘制次数的视觉回归应改为检查 `Scrollbar` token 与真实滑块行为。旧
`dropdown._panel.menu`、`dropdown._panel.scroll`、`dropdown._panel.container` 属于私有
实现字段，现在没有这层嵌套；测试请改用公开行为，或参考仓库内的
[共享面板回归](../tests/ui/navigation/test_dropdown_menu_panel_unification.py) 与
[滚动条回归](../tests/ui/navigation/test_menu_panel_scrollbar.py) 重写观察方式。

保留的行为：关键字构造 / 属性、`on_open_change` / 受控 `open`、`on_select`、单 / 多触发、
`placement`、`menu_width`、`disabled`，以及关闭重开复用根面板、由顶部重新打开、悬停移入
级联不误关、键盘移动 / 展开 / 收起与焦点归还。新标题回调是增项，不替代叶子项选择。

## 4. 其他变更的适用方式

- **新增标题回调**：现有 `Menu` 的 `on_title_click` 用法不变；`Dropdown` / `ContextMenu` 的
  新回调接收同形状 `info` 字典。只要点击业务记录、无需干预展开时可直接使用；它不会让点击
  标题触发 `on_select`，也不会关闭仍然打开的菜单。
- **滚动条**：使用 `Menu` 弹层、`ContextMenu` 或 `Dropdown` 长列表的应用自动得到拖动、
  轨道点击和主题随动，无需迁移业务代码；自定义 `components["Scrollbar"]` 或 `Menu` 的
  `panel_border_radius` 会同时影响面板内滚动条的尺寸 / 着色或避让位置。
- **测试入口**：Windows 下运行全仓 pytest 请使用普通本机终端、CI runner 或工具「完全权限」
  的非受限令牌，再原样执行命令；受限令牌或令牌查询失败会在入口被拒绝，这不是代码回归。
  不要改断言、不要用跳过 / `--deselect` / 关闭缓存充当基线。相关说明见
  [Windows 手动验证 §5](MANUAL_VERIFICATION_WINDOWS.md#5-全仓-pytest-基线必须使用完整权限)。

## 5. 升级验收

1. 检查 `Dropdown` 构造调用：第 8、9 个位置实参改为关键字，确认宽度、禁用状态与
   新回调没有错绑；`ContextMenu` / `window.context_menu.show` 的关键字调用直接运行。
2. 检查 `SeedTokens(components={"Dropdown": ...})` 与读取 `resolve_component_tokens` /
   `dropdown_metrics()` 的代码：删除 `padding`，半径规范键迁移为 `panel_border_radius`；
   确认旧 `panel_bg` / `border_radius` 覆盖仍生效，且只写 `Dropdown` 不改变 `Menu`。
3. 目视检查本轮涉及的 `Dropdown` 菜单与截图层级；更新依赖旧高度公式、行间距或 3px 指示条
   的视觉 / 交互断言，保留关闭、焦点、键盘和受控 `open` 回归。
4. 回归入口：[标题回调](../tests/ui/navigation/test_dropdown.py)、
   [ContextMenu 标题回调](../tests/ui/navigation/test_context_menu.py)、
   [共享 `MenuPanel` 统一](../tests/ui/navigation/test_dropdown_menu_panel_unification.py)、
   [菜单滚动条](../tests/ui/navigation/test_menu_panel_scrollbar.py)、
   [完整权限测试门禁](../tests/test_baseline_permissions.py)。完整变更见
   [CHANGELOG](../CHANGELOG.md#0232---2026-12-22)。

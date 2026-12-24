# 迁移到 0.25.0：组件令牌与图标默认尺寸

> 适用 `0.24.0 → 0.25.0` 的组件令牌改动。`0.24.0 → 0.25.0` 有默认外观和主题覆盖行为变化，无已移除的公开 API；内置图标工厂省略 `size` 的调用方需按需显式固定尺寸。
> 背景与完整条目见 [CHANGELOG](../CHANGELOG.md#0250---2026-12-25)。

## 1. Built-in Icon 工厂：省略 size 不再固定为 16

`tiny_gui.ui.display.icons` 的内置工厂（如 `Search()`）和 `create_icon(name)` 的默认 `size` 从固定值改为 `None`：不指定时跟随当前主题的 Icon 默认。默认主题为 `theme.font_size_base + 2` = 16；compact 主题下为 14。`Icon(size=16)` 或 `Search(size=16)` 是显式固定值，切换主题后仍保持 16；`size=0` 仍是合法显式零尺寸，不会被当作未指定。

- 需要旧“未指定也固定 16”的代码：显式传入 `size=16`。
- 需要在主题切换／compact 下自动缩放：保持省略 `size`，不要缓存旧实际尺寸到自身代码里。
- 行为影响的只为“未指定但实际显式 16”的调用；默认主题外观不变。

## 2. Button.only_icon_size 与 loading-only

无文字且存在 `icon` 或 `loading` 的按钮为 icon-only。`Button.only_icon_size > 0` 时应用到内置 `Icon` 继承尺寸以及默认 loading Spin 槽；显式 `Icon.size` 优先（包含 0）。`Button.only_icon_size = 0` 恢复 Icon 主题默认（默认 16／compact 14）；旧注释写的“0 = 继承字号”不再适用。

- 仅带 loading 的按钮使用 `only_icon_size`；带文字的按钮其 loading 槽仍使用 `loading_icon_size`，不要用 `only_icon_size` 推断 loading 与文字间距。
- 非内置 `Icon` 的自定义组件仅消费其公开 `size`，不保证跟随 `onlyIconSize`。需要此行为时传内置 `Icon`/工厂实例或显式设置尺寸。
- 默认 neutral solid、各颜色角色 solid（含新增 success/warning/info 文字角色）、disabled 语义与 `link_hover_bg` 显式透明见 CHANGELOG；需要旧行为的项目应显式覆盖对应角色 token，而不是依赖未覆盖默认。

## 3. InputNumber / DatePicker 状态底色和仍共享的几何

`InputNumber` / `DatePicker` 内部的输入框委托给 `Input` 组件，但现在二者拥有独立的宿主 `hover_bg` / `active_bg` 覆盖字段（默认均与 `bg_container` 派生默认相同）；独立覆盖只影响宿主控件，不再被 `components["Input"]` 的同名覆盖污染。仍为 `partial`/`missing` 的是其它共享几何/颜色语义：边框 hover/focus、字号/纵向 padding、addon 等，它们通过内部 Input 的路径或没有独立入口，未将这些间接项算作全量对齐。InputNumber 的 `addonBg` 当前没有可观察入口，parity 为 missing。Tag 的 `solid_text_color` 现为独立角色，默认 `text_light_solid`；显式 `None` 恢复该默认。Image 预览计数和操作件均使用 `PreviewGroup.preview_operation_color`（原 `preview_text` 兼容字段仍保留）。

## 4. antd 6.6.8 兼容声明与活跃基线

官方声明里带 `@deprecated` 的成员仍可能被 antd 运行时兼容迁移（如 Popover `width/minWidth` → `titleMinWidth`），但不列入本仓活跃基线。要对照全部声明请查看官方锁定 tarball 的 `es/` 类型，不要把 69 / 585 活跃字段读作本仓已经支持全部组件 token。维护命令与离线校验边界见 [GUIDE_implementation_patterns §6.4.4](GUIDE_implementation_patterns.md#644-antd-组件-token-parity锁定-668)。

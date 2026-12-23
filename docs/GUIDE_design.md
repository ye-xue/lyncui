# 视觉设计规范（Ant Design v6）

> 参照基准：**Ant Design 6.7.2**（2026-11-30 npm `latest`）
> 版本：v1.3（2026-12-06：与 `https://ant.design/design.md` 逐条对账并消除冲突——
> `easing_default` 对齐 `motionEaseInOut`(0.645)；Input/Select 控件圆角 4 → 6；Alert 圆角
> 4 → 8；Button/Input/Select/Tag/Card/Modal/Table 内边距与 Tag 字号按 antd ComponentToken
> 对齐；补对比度口径与 `padding_v`/`padding_h` 拆分）
> ｜ 性质：**设计规范**。所有组件的视觉设计与评审必须遵守；
> antd 对应组件的组件级细节以 antd 官方为准；存量差距按 P0–P2 排期，默认外观变化需视觉确认。
> 与 [`AGENTS.md`](../AGENTS.md) / [ADR 0006](adr/0006-theme-token-layers.md) 冲突时，以后者为准；
> **生效顺序**：ADR 0006（令牌架构）> AGENTS.md §6（令牌契约与禁则）> 本规范（视觉细则）。
> 本规范是全部组件**视觉设计规则**的唯一来源；令牌架构 / API 契约见 ADR 0006 与 AGENTS §6。

本规范适用于 tiny_gui **所有组件**：

- **antd 对应组件**（Button / Table / Modal / Menu / Select / Tabs / Form 等）：组件解剖、API、
  交互细节以 antd 官方为准；全局令牌、字阶、网格、圆角、阴影、动效、状态、空/加载/错误、
  暗色/紧凑与验收，一律遵守本规范。
- **自研组件**（Chart / Console / PerformanceOverlay / Loading / Effects / Layouts 等）：
  没有 antd 对应物，除全局规则外，再按 §4 的逐组件规范执行。
- **视觉原语 / 基础设施**：按 §0 分类；前者服从 §2/§3，后者不进视觉评审。

缺少统一规范时，所有组件（不只是自研组件）都容易出现五类漂移：

1. 硬编码视觉值（`10px` / `#xxx` / 一次性字号），主题切换后不跟随；
2. 只做默认态，hover / focus / pressed / disabled / loading / empty 缺设计；
3. 圆角、阴影、间距不在 4px 网格与角色体系内，和 antd 组件并排像「另一个库」；
4. 语义色滥用（分类数据用 `error` 红、装饰性多色），削弱状态表达；
5. 动效过多或没有 reduced-motion 降级，企业界面显得吵。

本规范把 antd v6 最新的全局设计文件（`DESIGN.md` + `docs/spec/*`）压缩成**可执行规则**，
并为自研组件补齐组件级规范。它不是第二套设计语言：**所有组件都必须说 antd 的母语**。

**使用方式**

- 写/改任何组件：先读 §1 价值观 → §2 全局规则 → §3 通用契约 → §5 检查清单；
- 自研组件另读 §4 对应条目；antd 对应组件的组件级细节查 antd 文档；
- 评审/验收：§6 反模式 → §7 差距清单 → §8 验收矩阵；
- 设计决策有分歧：用 §1 的裁决顺序与 §6 对齐，不要临时发明视觉。

> **TL;DR**：① 所有组件分「antd 对应组件 / 自研视觉组件 / 视觉原语 / 基础设施」，
> 前两类必须遵守本规范；② 全局只借 antd 的 14/22 字阶、400/600 字重、4px 网格、
> 6/8/4 圆角、平面优先、0.1/0.2/0.3 动效；③ 每个组件必须回答 hover / focus /
> disabled / empty；④ 当前最大缺口是 Chart 空态、自研组件 focus/disabled、Console 空态、
> PerfOverlay 阴影/热区；⑤ 本规范是所有组件设计/评审的最低要求，存量差距按 P0–P2 排期，
> 默认视觉改动需产品确认。

**规范用语**：**必须** = 组件不合规即返工；**应该** = 偏离需在 review 记录理由；
**可以** = 可选增强。§7 的 P0–P2 是存量差距优先级，不是规范等级。

---

## 0. 口径：组件分类与规范适用方式

本规范覆盖所有组件，区别只在「组件级细节从哪来」：

| 类别 | 组件 | 规范来源 |
|:---|:---|:---|
| **antd 对应组件** | Button / Table / Modal / Menu / Select / Tabs / Form / Card / Tag 等 | 组件级解剖/API/交互细节以 antd 官方为准；本规范 §2/§3/§5/§8 的全局规则、状态契约、验收同样必须遵守 |
| **自研视觉组件** | `Chart`、`Console`、`PerformanceOverlay`、`Spin`、`DotLoading`、`SimpleLoading`、`ModalMask`、`Fullscreen`、`Svg`、`Icon` | 本规范 §4 逐组件规范 + §2/§3 |
| **视觉原语** | `AnimatedProps`、`Effects`（Opacity / Transform / ClipRect / ClipPath / Shadow / Border / Background / Visible / Disabled）、`Layouts`（Row / Column / Container / Stack / Positioned / GridView / ListView / ScrollView / Scrollbar / Wrap / Center / Align / Padding / SizedBox / Expanded / Flexible / Spacer）、Control Flow（For / Show / Switch / Match / Index / Provider / ErrorBoundary） | 无独立视觉规格，只服从 §2 全局规则 + §3 通用契约 |
| **基础设施** | `OverlayComponent`、`Overlay` / `OverlayHost`、`Shortcuts` / `Actions`、`RouterView`、`MediaQuery` / `LayoutBuilder`、`Command` / `CommandSet`、`InputHistory` | 不进视觉评审；只要求不破坏令牌、动效与可访问性规则 |

> antd 对应组件的完整清单与组件级规格见 [antd 组件总览](https://ant.design/components/overview)；
> 本规范不复制，只负责它们同样必须遵守的全局规则、状态契约与验收。
>
> 判定捷径：打开 antd 组件总览，能一一对应的是「antd 对应组件」，组件级细节查 antd；
> 找不到对应物的是「自研组件」，按 §4。两者都**不豁免本规范**：颜色、字阶、网格、圆角、
> 阴影、动效、状态、极端态、暗色/紧凑、验收一律适用。

### 0.1 最近邻原型映射（自研组件先找「抄谁」）

| 自研组件 | 最近邻 antd 原型 / 规范 | 借用要点 |
|:---|:---|:---|
| Chart | 可视化 + 数据展示 | 准确/有效/清晰/美、图表类型选择、标题/轴/图例/提示、空态 |
| Console | 字体（代码/终端）+ 数据展示 + 反馈 | 12/20 等宽排版、行距、滚动、选择复制、空态 |
| PerformanceOverlay | 浮层阴影 + 数据展示 + Tooltip 层 | `bg_elevated`、次级阴影、紧凑数据、不抢焦点 |
| Spin / SimpleLoading / DotLoading | 反馈（加载）+ Spin | 2s 阈值、`primary`、保持尺寸、`off` 静态（`reduced` 仍转） |
| ModalMask | Modal 的 mask + 浮层层级 | `bg_mask` 0.45、居中、fade 0.3s、点击策略 |
| Fullscreen | 表面 + 浮层层级（antd 无对应） | `bg_layout`、ESC/可见退出、fade 0.2s |
| Icon / Svg | 图标规范 | 24 网格、单色继承、12/14/16/20/24、光学对齐 |
| Effects | 全局令牌 + 阴影规范 | 布局透明、边框/阴影二选一、阴影成组 |
| Layouts | 布局规范 + 数据展示 | 4px 网格、8px 节奏、表面/圆角/滚动条 |
| Control Flow | 过渡 | Adding / Receding / Normal、0.2s、默认不动画 |

---

## 1. 设计价值观 → 四个评审问题

antd 的四个价值观不是口号，可以直接转成所有组件的评审问题：

| 价值观 | 含义 | 组件评审问题 |
|:---|:---|:---|
| **自然** | 遵循既有习惯，不制造惊讶 | 用户是否需要重新学习？是否沿用平台/antd 的交互习惯？动效是否连续、可解释？ |
| **确定性** | 用户始终知道当前状态与操作结果 | 每个状态是否可见？操作后是否有即时反馈？同一语义是否同色同形？ |
| **意义感** | 视觉强调只留给行动与信息 | 这个颜色/阴影/动效传达了什么？删掉它是否损失信息？一屏是否只有一个主操作？ |
| **生长性** | 从表单到密集表格都能扩展 | 空状态是否给出下一步？是否适配暗色、紧凑、窄宽与大数据量？能否被组合复用？ |

**裁决顺序**：确定性 > 自然 > 意义感 > 生长性。两条方案冲突时，选「用户更确定、状态更可读」的那条。

---

## 2. antd v6 全局规则（所有组件必须遵守）

### 2.1 色彩

**规则**

- 一套系统只有**一个主色**（默认 `#1677FF`）承担主操作、链接、焦点、选中；一屏最多一个
  `primary` 实心按钮。
- 功能色（`success` / `warning` / `error` / `info`）只表达状态与意图，不做装饰；
  `error` 红只用于危险/破坏性操作与错误。
- 预设 12 色（blue / purple / cyan / green / magenta / red / orange / yellow / volcano /
  geekblue / gold / lime）留给标签、图表分类与可视化，不用于主操作。
- 中性文本用透明度实现：一级 `0.88`、二级 `0.65`、三级 `0.45`、禁用/占位 `0.25`；
  正文与背景对比度目标 **7:1（AAA）**，大字号/禁用态可放宽。
- **对比度口径（与 antd 对齐）**：7:1 / 4.5:1 约束**正文与次级信息文本**。默认主色
  `#1677FF` 上的白字、以及浅色选中底上的主色文字，与 antd 官方默认值同源，**低于
  WCAG AA 4.5:1**（antd `DESIGN.md` 明确承认并要求通过 `colorPrimary` 调深解决）。
  因此主色文本 / 主色实心按钮按 antd 基准验收，**不按 7:1 判不合格**；有严格
  WCAG 目标的产品通过种子调深 `color_primary` 解决，不要逐组件改色。
- 暗色不手写反色，走 `darkAlgorithm` 等价派生；表面用三层：页面 `bg_layout`、
  内容 `bg_container`、浮层 `bg_elevated`。

**本仓入口**

| antd v6 参考 | tiny_gui 入口 | 备注 |
|:---|:---|:---|
| `colorPrimary` `#1677FF` | `theme.primary` | 种子 `SeedTokens.color_primary` |
| `colorSuccess` / `Warning` / `Error` / `Info` | `theme.success` / `warning` / `error` / `info` | 组件用 resolver，不拼 token 名 |
| `colorText` / `Secondary` / `Tertiary` / `Disabled` | `theme.text` / `text_secondary` / `text_tertiary` / `text_disabled` | 正文用 `text`，说明用 `text_secondary` |
| `colorFill` / `Secondary` / `Tertiary` | `theme.fill` / `fill_secondary` / `fill_tertiary` | hover 底色、轨道、弱分隔 |
| `colorBgLayout` / `Container` / `Elevated` | `theme.bg_layout` / `bg_container` / `bg_elevated` | 三层表面，禁止硬编码 `#FFF` / `#FAFAFA` |
| `colorBgSpotlight` / `colorBgMask` | `theme.bg_spotlight` / `bg_mask` | Tooltip 反色面 / 遮罩 `0.45` |
| `colorBorder` / `Secondary` / `Disabled` | `theme.border` / `border_secondary` / `border_disabled` | 分割线优先 `border_secondary` |

**本仓落地**

- `Chart`：多系列颜色默认取语义色是**权宜**（`chart.py:303-317`）。语义色当分类色会暗示
  「红色系列 = 出错」，建议长期补一套分类色板；短期至少把 `error` 红留给阈值/告警系列，
  普通系列优先 `primary` / `info` / 相邻色板档。图例色块与数据点必须同源。
- `Console`：日志级别色（`ConsoleType`）只用于级别，不给普通文本上色；时间戳/元信息用
  `text_tertiary`，正文用 `text`。
- `PerformanceOverlay`：FPS 数字按阈值取 `success` / `warning` / `error` 是允许的语义用法，
  但**颜色不能是唯一通道**——旁边保留 `FPS` 标签与数值。
- Loading：只用 `primary`，不按业务状态换色；遮罩用 `bg_mask` 带 alpha。
- Effects / Layouts：默认不预设颜色（`Background` / `Border` 默认无填充），由调用方传
  Alias/Component token；不要在效果器里发明默认色。

### 2.2 排版

**规则**

- 主字体 **14px / 22px 行高**；字阶统一为 **6 档 token**（10/12/14/16/18/24，常用 5-6 档），
  **单个组件最多使用 3 档**；禁止 11px 之类一次性字号。
- 产品 UI 只出现 **400 / 600** 两档字重：正文、控件、菜单、Tab 用 400；标题、表头、
  强调数字用 600。700 只保留给用户显式 `bold=True` 的文本（如 Console 日志行）。
- 数字纵向对比用等宽数字（tabular-nums）；代码/终端用等宽字体 + `12/20` 或 `14/22`
  （antd 参考 13/20；本仓无 13 档，禁止一次性字号）。
- 正文对比度 7:1；次级信息用 `text_secondary`，三级辅助信息用 `text_tertiary`。

**本仓入口与差异**

| antd v6 | tiny_gui | 差异 |
|:---|:---|:---|
| `fontSizeSM` 12 / `fontSize` 14 / `fontSizeLG` 16 | `font_size_sm` 12 / `font_size_base` 14 / `font_size_lg` 16 | 一致 |
| `fontSizeXL` 20 | `font_size_xl` **18** | **无 20 档**；需要 20 时用 18 或 24，不新增一次性字号 |
| Heading 24 / 30 / 38 | `font_size_xxl` 24 | 缺 30/38 展示档；产品内最大用 24 |
| — | `font_size_xs` **10** | 本仓扩展档，仅密集 HUD / 角标；低于 antd 最小 12，普通正文禁用 |
| `lineHeightSM` 20 / 22 / LG 24 | `line_height_sm` 20 / `base` 22 / `lg` 24 | 一致 |
| `fontSizeHeading3` 24 / 32 | `font_size_xxl` 24 / `line_height_xxl` 32 | 一致 |
| Code 13/20 | 无独立 code 字号；Console 默认 `font_size_sm` 12 | 13 是一次性字号，禁止；用 12/20 或 14/22 |
| 系统字体栈 | `theme.font_family`（默认系统字体栈，与 antd 同源） | 平台差异，不手写 family |

**组件级字号（按 antd ComponentToken 取值，勿凭观感另设）**

| 组件 | antd token 与值 | 本仓入口 |
|:---|:---|:---|
| Tag | `fontSize = fontSizeSM` → 12（不随 size 档变化） | `tag_metrics()["font_size"]` = `font_size_sm` |
| Table 表头 / 正文 / 表尾 | `cellFontSize = fontSize` → 14，表头 600 | `header_font_size` / `cell_font_size` / `summary_font_size` |
| Card 标题 | `headerFontSize = fontSizeLG` → 16 | `card_metrics()["header_font_size"]` = `font_size_lg` |
| Modal 标题 / 正文 | `titleFontSize = fontSizeHeading5` 16 / `fontSize` 14 | `title_font_size` / `content_font_size` |
| Button | `contentFontSize = fontSize` 14 | `control_metrics(component="Button")["font_size"]` |

**本仓落地**

- `Chart`：标题 `14/600`（已由 700 改为 600）、副标题/图例/坐标轴 `12/400 text_secondary`
  （轴标签 2026-12-06 P2 已由 10 收口到 12）。
- `Console`：`12/20` 已落地（`console_metrics()["line_height"]` = `line_height_sm`，
  compact 18），行距 2；代码/终端语义显式用等宽 family，日志正文不要混用 5 种字号。
- `PerformanceOverlay`：FPS 大数字 `24/600`（`xxl`），指标标签 / 值 `12`（`sm`）；
  `10` 只保留给 HUD 次级微信息（目标 Hz / FPS 后缀），不要复制 10px 到常规界面。
- `Icon`：图标尺寸跟字号/控件高度绑定（正文 14 → 图标 16；小号 12 → 14；独立图标 24），
  不按视觉喜好随手给 13/17/19。
- `Timeline` 时间戳、`Table` 编辑校验 / 图片占位、`Spin.tip` 均为 `12`（P2 收口，
  不再使用 `font_size_xs`）；`Progress` 环形信息字号按圆环尺寸派生后夹到字阶（≤24）。
- **等宽数字**：`Font(tabular=True)`（DWrite `tnum`，测量与绘制同源）。Chart 轴 /
  数值标签、Table 正文、Console 行、PerfOverlay FPS / 指标值已接入（2026-12-06 P2）；
  新组件展示可对比数字时同样传 `tabular=True`。

### 2.3 间距与布局

**规则**

- 所有**布局间距**落在 **4px 网格**；纵向优先 **8px 节奏**（8 / 16 / 24），12 是紧凑半步。
- 布局模度：4 / 8 / 12 / 16 / 24 / 32；**布局**不要出现 10 / 11 / 13 / 15 / 18 / 20 这类魔数。
  （控件内的文字内边距是例外，由 antd ComponentToken 决定，见下方「组件内边距」。）
- 设计画板 1440；适配 1366 / 1440 / 1920；左右布局固定侧栏、内容区缩放。
- 页面按「重要等级、操作频率、关联程度」编排；亲密性：越相关越靠近。

**本仓入口**

| antd v6（运行时） | tiny_gui | 说明 |
|:---|:---|:---|
| `paddingXXS` 4 | `spacing_xxs` 4 | 图标与文字、紧凑内 gap |
| `paddingXS` 8 | `spacing_xs` 8 | 控件内边距、按钮组 gap |
| `paddingSM` 12 | `spacing_sm` 12 | 紧凑面板 padding |
| `padding` 16 | `spacing_md` 16 | 卡片/表单项间距 |
| `paddingLG` 24 | `spacing_lg` 24 | 区块留白 |
| `paddingXL` 32 | `spacing_xl` 32 | 页面级留白 |

> 注意：`DESIGN.md` 的 YAML 把 4 命名为 `xs`、8 命名为 `sm`，与运行时 token 名不同；
> 写代码以运行时 `paddingXXS/XS/SM/...` 与 `theme.spacing_*` 为准。
>
> **例外：组件内边距由 antd ComponentToken 决定，不套 4px 网格硬约束**。antd 的
> 15 / 11 / 7 来自 `paddingContentHorizontal(16) - lineWidth(1)` 一类公式，是与 antd
> 并排一致的必要值；4px 网格约束的是**布局间距**（面板、区块、栅格 gutter），
> 不是控件内的文字内边距。

**组件内边距（antd ComponentToken 取值）**

| 组件 | antd 来源 | 本仓 token |
|:---|:---|:---|
| Button | `paddingInline = paddingContentHorizontal(16) - lineWidth` → 15；SM 7；LG 15 | `_COMPONENT_CONTROL_PADDING_X["Button"]` |
| Input / Select 触发器 | `paddingInline = paddingSM(12) - lineWidth` → 11；SM 7；LG 15 | `_COMPONENT_CONTROL_PADDING_X["Input" / "Select"]` |
| Input 垂直 | `paddingBlock` = (controlHeight - fontSize×lineHeight)/2 - lineWidth → 4 | `control_padding_vertical` |
| Tag | `paddingInline = tagPaddingHorizontal(8) - lineWidth` → 7 | `_TAG_PADDING_X` |
| Card | `bodyPadding` / `headerPadding` = `paddingLG` → 24 | `card_metrics()["padding" / "header_padding"]` |
| Modal | `contentPadding = paddingMD / paddingContentHorizontalLG` → 20 竖 / 24 横 | `padding_v` / `padding_h` |
| Table | `cellPaddingInline` → 16（三档行高只改密度） | `cell_padding_x` / `header_padding_x` / `summary_padding_x` |

**本仓落地**

- 组件内 padding / gap 一律走 `*_metrics()`（Console 8/4、PerfOverlay 12、Chart 4/5/6/16…），
  新增 key 先进 `ui/_metrics.py`，不在 render 里写字面量。
- 图表轴标签 gap（5/6/7）属于光学微调，可保留；但面板级 padding、卡片/浮层间距必须是
  4 的倍数，不能把光学值扩散到布局。
- `GridView` 默认 `spacing=12` / `run_spacing=12`（compact 8），已回到 4px 网格。
- `PerformanceOverlay` 面板 `padding=12`（compact 宽 200 / header 16 / row 14 / chart 36），
  为 HUD 密度档，不再使用 10。
- 栅格：`GridView` 一行最多 4 张卡片；`Wrap` 行间距默认跟随主轴间距（未显式
  `run_spacing` 时 `run_spacing == spacing`）；`ListView` 行高按
  `32/40/48` 三档，与 Table 行高同源。
- `Notification`：padding / 让位 / 关闭件内缩全部落 4px 网格（12 / 24 / 16），
  compact 档 8 / 16 / 12；`Steps` 标题 / 竖向 gap 为 4 / 8，`Alert` compact padding
  4 / 8（2026-12-06 P2）。

### 2.4 形状、表面与层级

**规则**

- 圆角按角色：**控件 6 / 表面 8 / 小件 4 / 胶囊 9999**；相邻元素不混用大圆角。
- **平面优先**：在流内容用边框与色差建立层级；只有真正浮起的表面才加阴影。
- 阴影由高度决定：0 层无阴影；1 层 hover/卡片；2 层下拉/浮层；3 层对话框。
- 阴影有方向：向下（常规）、向上（底部栏）、向左/右（抽屉/固定列），不随便给偏移。
- 三层表面：`bg_layout`（页面）→ `bg_container`（卡片/表格/表单）→ `bg_elevated`（浮层，
  与 container 同色，靠阴影区分）。

**本仓入口**

| antd v6 | tiny_gui（近似对应） | 典型用途 |
|:---|:---|:---|
| `borderRadiusSM` 4 | `border_radius_sm` 4 | Tag、Tooltip、小控件 |
| `borderRadiusXS` 2 | `border_radius_xs` 2 | 进度条、内嵌小块 |
| `borderRadius` 6 | `border_radius` 6 | Button / Input / Select 等控件（含 Picker / Cascader 触发器） |
| `borderRadiusLG` 8 | `border_radius_lg` 8 | Card / Modal / Drawer / Notification / Alert 等表面 |
| `borderRadius` + 10 | `border_radius_xl` 16 | 大浮层/特殊块 |
| 胶囊 | `border_radius_full` 9999 | 头像、Badge、圆点 |
| `boxShadowTertiary` | `shadow_light_*` | 卡片 hover、轻抬升 |
| `boxShadow` / `boxShadowSecondary` | `shadow_medium_*` / `shadow_secondary_*` | Popover / Message / Notification / Modal |
| 更高层级 | `shadow_heavy_*` | 保留，非必要不用 |

> 圆角按**角色**取档：控件 6（Button / Input / Select / 触发器）、表面 8（Card /
> Modal / Drawer / Notification / **Alert**）、小件 4（Tag / Tooltip / Popover）。
> `Alert` 在 antd 侧同样用 `borderRadiusLG`，不要因为「它在流内」而降成小件档。

> 本仓阴影是 antd 三层阴影的**单层近似**（`shadow_secondary_color + offset + blur`），
> 组合使用时应取同一档位的 color / offset / blur，不要跨档拼装。

> **`blur` 按 CSS `box-shadow` 语义解释**：模糊半径 `r` 以阴影边缘为中心做高斯过渡，
> 向表面外侧实际只外扩 `r / 2`（`BLUR_SPREAD_RATIO`，`ui/feedback/_shadow.py`）。
> 早期实现按全量 `r` 外扩，单侧光晕是 CSS 的两倍，在小表面（Tooltip / Popconfirm）上
> 相对足迹被放大到气泡面积的 3.3 倍；2026-12-07 起统一折算，`paint_bounds` 与绘制同源。
> 大表面受影响小（Modal 520×320 仅 1.19→1.10），小表面观感回归正常（Tooltip 3.36→2.15）。

**本仓落地**

- `Console` / `Chart` 在流内容：用 `border` / `border_secondary` + `bg_container`，**不加阴影**。
- `Table` 作为表内容器：默认绘制 `Table` 组件 token `bg`（`bg_container`）的 8 圆角表面
  （`surface_border_radius`），`bordered=True` 外框同圆角；显式 `background_color` /
  `border_radius` 覆盖（2026-12-06 P2）。
- `PerformanceOverlay` / `Message` / `Notification`：`bg_elevated` + `shadow_secondary_*`
  （PerfOverlay 已如此，`perf_overlay.py:497-506`）。
- `ModalMask`：遮罩 `bg_mask` `0.45`；内容面板用 `bg_elevated` + `border_radius_lg` +
  次级阴影，由面板组件负责，遮罩自身不画阴影。
- `Effects.Shadow` 当前默认「`shadow_medium_color` + `shadow_light_blur` / `light_offset_y`」
  （`effects/shadow.py:69-92`）跨档拼装；建议按 `light` / `medium` / `secondary` 成组取
  （P2，需视觉确认）。
- `Background` / `Border` 默认无颜色（`effects/background.py:39-42`、`border.py:37-39`），
  这是正确的「无观点原语」；调用方传 `bg_container` / `border` / `primary` 等 token。

### 2.5 动效

**规则**

- 动效只为三件事：**解释状态变化、描述层级、确认操作结果**；不做无意义修饰。
- 时长三档：`0.1s` 状态反馈、`0.2s` 组件内部过渡、`0.3s` 表面级变化。
- 曲线用命名 easing，不随手写 `cubic-bezier`；入场用 enter，离场用 leave。
- 尊重 reduced-motion：系统减少动态或 `set_motion_tier("off")` 时直接落终值，不注册动画、
  不出帧。
- 高频操作（hover、输入、滚动）不做大幅动画；大列表不做整表布局动画。

**本仓入口**

| antd v6 | tiny_gui | 说明 |
|:---|:---|:---|
| `motionDurationFast` 0.1 | `duration_fast` | hover / focus / press |
| `motionDurationMid` 0.2 | `duration_base` | 组件内部过渡、浮层 fade |
| `motionDurationSlow` 0.3 | `duration_slow` | 表面级变化（Modal / Drawer） |
| `motionEaseInOut` `cubic-bezier(0.645, 0.045, 0.355, 1)` | `easing_default` | 默认曲线，**必须与 antd 同值** |
| `motionEaseOutCirc` / `motionEaseInOutCirc` | `Curves.ease_out_circ` / `ease_in_out_circ` | 浮层 zoom / 退场 |
| `motionEaseOutQuint` / `motionEaseInQuint` | `Curves.ease_out_quint` / `ease_in_quint` | slide-up / slide-down |
| — | `easing_enter` / `easing_leave` | Material 语义的出入场曲线（`(0,0,.2,1)` / `(.4,0,1,1)`），仅用于本仓自建过渡；antd 弹层优先取上表命名曲线 |
| reduced motion | `should_animate()` / `motion_duration()` / `MotionValue` | 统一出口，不逐组件开关 |

> `easing_default` 是 `motionEaseInOut` 的**同值副本**，不是 Flutter 的 fastOutSlowIn
> （`(0.4, 0, 0.2, 1)`）。改动前会与 antd 并排出现「本仓过渡更急」的观感差异；
> 需要 fastOutSlowIn 时显式用 `Curves.fast_out_slow_in`，不要动 token。

**本仓落地**

- Loading 三件套：循环动画合法，但必须通过 `_LoadingBase` 的暂停/降级协议；`motion=off`
  时静态显示（不注册动画、不占帧）。
- `Fullscreen` fade 0.2s（`duration_base`）；`ModalMask` 是表面级浮层，fade 0.3s
  （`duration_slow`）；`Show(transition=True)` 0.2s 淡出（`control_flow/show.py:103`）。
  `Show` 默认立即卸载，不要给它偷偷加动画。
- `PerfOverlay` 100ms 采样是**数据刷新**，不是动效，不要为它加过渡。
- 图表数据变化当前无动画；若新增，限 0.3s 内、只做绘制期插值，且 reduced/off 直接终值。

### 2.6 图标

**规则**（antd 图标规范浓缩）

- 系统图标按 24×24 网格设计（antd 1024 画板 / 64 出血位的 UI 等价）；线条与圆角落在
  8 的倍数上，常用三角角度约 76°，保持同一套图标的形式、韵律、平衡与辨识度。
- 图标默认单色，颜色继承文字（`text` / `text_secondary`）；状态色只在表达状态时用。
- 图标与文字基线/视觉重心对齐，不靠 `offset_y` 手调；同一区域图标尺寸统一。
- Emoji 只作装饰或兜底，不承担关键状态（无法染色、跨平台字形差异大）。

**本仓落地**

- `Icon` 默认 `size=16`、颜色 `text`（`icon.py:47`、`:62`）；建议尺寸档固定为
  `12 / 14 / 16 / 20 / 24`，默认 16。
- 可点击 `Icon` 当前只改光标、不改视觉（`icon.py:104-126`）；建议补 hover/active 色
  + 命中区 ≥24×24（P2）。
- `Svg` 默认色 `text`，路径自带 fill/stroke 优先（`svg.py:55`、`:219-229`）；图标库
  统一 `fill="currentColor"` 等价写法，避免每个图标写死颜色。
- **Button icon-only**（对齐 antd `.ant-btn-icon-only`）：`text` 为空且设置了 `icon` 或
  `loading` 时，按钮为 `effective_height` 方形（SM/MD/LG = 24/32/40），忽略 `padding_x`
  与 text 变体的紧凑文字高度；有文字时仍按原普通 / 文字按钮尺寸布局。
- **组件内关闭件**（不缩成文字按钮）：Modal 32×32、Drawer 24×24、Notification 22×22，
  圆角 `border_radius_sm`(4)；常态透明，hover `fill_secondary`(6% = `colorBgTextHover`)、
  active `fill`(15% = `colorBgTextActive`)，图标色 `text_tertiary → text`。Alert（12px）
  与 Tag（10px）关闭件为行内图标：无 hover 底，仅图标色变化。
- **统一实现 `CloseButton`**（`ui/display/close_button.py`，公开导出）承载关闭图标、
  ≥24×24 命中外扩、统一焦点环、Enter / Space 键盘激活与 `disabled` 语义；Alert /
  Message / Modal / Drawer / Notification / Fullscreen / PerformanceOverlay / 图片预览 /
  Tag / Tabs 均已迁移。盒式关闭件用 `box_size` 保留 32/24/22 盒与 hover / active 底，
  行内关闭件保持无底色、仅图标色变化。

### 2.7 暗色与紧凑

**规则**

- 暗色模式不是反色：保持信息层级一致，降低强对比，表面按 `bg_layout → bg_container →
  bg_elevated` 抬升；文本用透明度而非新灰色。
- 紧凑模式是**换档**：字号、行高、控件高度、组件 padding 一起缩，不是只压高度。
- 任何自研组件必须在 light / dark / compact 三套下走一遍，不出现「亮色正常、暗色瞎」或
  「compact 下文字溢出」。

**本仓入口**

- 暗色：`SeedTokens(is_dark=True)` → 中性色板 / 主色 / 阴影全部重派生；组件只读
  `theme.*`，主题切换自动跟随（`theme.py:232-314`）。
- 紧凑：`SeedTokens(compact=True)` → `font_size_base 12`、`font_size_sm 10`、
  `height_default 28`（`GUIDE_implementation_patterns.md` §6.7）。
- 自研组件硬编码尺寸不会随 compact 收缩；尺寸必须来自 `theme.height_*` / `font_size_*` /
  `_metrics.py`。

---

## 3. 通用设计契约（所有组件必须满足）

### 3.1 解剖：一个组件至少要有五部分

| 部分 | 内容 | 反例 |
|:---|:---|:---|
| **容器** | 背景/边框/圆角/阴影，决定它在页面中的层级 | Chart 透明背景却加阴影 |
| **内容** | 主信息（图、日志、FPS 数字）+ 次级信息（单位、时间、说明） | FPS 只给数字不给单位 |
| **可操作件** | 关闭、展开、重置、复制等；有 hover/pressed/focus 态 | 关闭图标 12px 无热区 |
| **反馈** | loading / empty / error / 成功 / 进度 | 图表空数据画空白坐标轴 |
| **溢出** | 长文本、窄宽、过多系列、滚动 | 图例换行重叠、日志横向溢出 |

### 3.2 状态矩阵

| 状态 | 视觉线索 | 本仓 token | 备注 |
|:---|:---|:---|:---|
| **default** | 正常文本/边框/表面 | `text` / `border` / `bg_container` | 不用纯黑纯白 |
| **hover** | 底色或文字色变化；可点击件光标变手 | 控制项 `fill_tertiary`（antd `controlItemBgHover`）；其他可点击件 `fill_secondary`（antd `colorBgTextHover`）/ `primary_hover` / `text_hover` | 高频交互 0.1s 内；不做位移动画 |
| **focus-visible** | 1px `primary` 边框 + 2px 10% primary 外环（等价 Input `activeShadow`） | `primary` / `primary` + alpha | **不得无替代地去掉焦点**；键盘可见、鼠标点击可不显示 |
| **pressed / active** | 加深或下沉 1px；不改变布局 | `primary_active` / `fill` | 不做缩放抖动 |
| **selected** | `primary_bg` 底 + `primary` 文字/边框 | `primary_bg` / `primary` | 与 hover 可叠加，但不能互相覆盖到不可辨 |
| **disabled** | `text_disabled` / `border_disabled`，禁交互 | `text_disabled` / `border_disabled` | **不覆盖语义色**（选中/填充仍可辨） |
| **loading** | `primary` 指示器 + `text_secondary` 文案；锁交互但保持尺寸 | `primary` / `text_secondary` | 超过 2s 才需要；长任务给取消 |
| **empty** | 图形/说明 + 推荐操作 | `text_tertiary` / `Empty` | 说明「为什么空」与「下一步」 |
| **error** | `error` 文本/边框 + 原因 + 处理建议 | `error` / `error_bg` | 不只靠红色；重要失败用 Modal |
| **read-only** | 正常文字、无 hover 反馈 | `text` / `bg_container` | 与 disabled 区分 |

> 控制项 = 表格行、菜单项、下拉/级联/树选择选项、Tabs 项等「可被选中的列表项」；
> 普通可点击件（文本按钮、链接、关闭/清空等）用 `fill_secondary`。该分型对齐 antd v6
> `controlItemBgHover` / `colorBgTextHover`（2026-12-03 确认）。
>
> 组件优先补齐 **hover / focus / disabled / empty** 四个高频缺口；selected/loading
> 按组件语义决定是否存在。
>
> 2026-12-06 P2：Pagination 激活项边框与文字同为 `primary`；Tabs / Menu / Alert /
> Steps / Pagination / Breadcrumb / Notification 的焦点环统一带 1px `primary` 边框
> （与 Button / Tag / Table / Input / Console 的双通道一致）。

### 3.3 尺寸与密度

- 可点击件最小命中 **24×24**（视觉 12/16 + 外扩 slack）；表单控件高度走
  `height_small/default/large` = 24/32/40。
- 同一组件只提供 2-3 档尺寸；非控件组件（Chart / Console / PerfOverlay）不硬套控件三档，
  但要有明确的最小尺寸与内容优先的缩放策略。
- 行高与内容密度：正文 22；日志/代码 20；密集 HUD 16-18；表格 32/40/48。
- compact 下尺寸随 token 缩，不出现「字号缩了、padding 没缩」。

### 3.4 空 / 加载 / 错误 / 长文本

- **空状态**：明确（说明原因）+ 邀请（下一步）。新用户空状态给引导；完成/清空给说明；
  无数据给「暂无数据 + 操作」。空状态不是一句 `暂无数据` 就结束。默认图形统一用
  `Empty` 的共享矢量插画（`ui/_empty_state.py`：`EMPTY_GRAPHIC` / `draw_empty_graphic`，
  主题可染色、跨平台一致）；自绘面板（Table / Transfer 等）走 `draw_empty_state`，
  不得再各画一套 Emoji 或几何。
- **加载**：超过 2s 才显示；用 `Spin` / `Skeleton` 而非空白；长任务给取消/进度；
  加载指示器保持内容尺寸，避免布局跳动。
- **错误**：说明发生了什么、为什么、下一步；可重试；重要失败用 Modal，不用一闪而过的
  Message。
- **长文本**：优先换行；不可换行时省略 + Tooltip；窄宽下隐藏次要信息，保留主信息；
  不能画空白块或让文字压住图标。

### 3.5 文案与数字

- 标签用用户语言，不用内部术语；敏感信息说明「为什么需要」。
- 数字统一千分位/精度/单位；时间统一格式；空单元格用 `-`。
- 同一屏同级指标统一字号、颜色、单位位置；不要用字号大小制造虚假层级。

### 3.6 响应式与布局

- 按 `breakpoint_sm 768 / md 992 / lg 1200` 设计；1366 宽下不出现横向滚动。
- 内容优先：先测内容再分配空间，禁止用可用宽度均分代替测量。
- 图表/画布类：给定最小尺寸 + 宽高比；窄宽隐藏图例/减少刻度，不压缩到不可读。
- 浮层类：优先四角停靠/锚点定位，不遮挡主内容；窗口 resize 时跟随。

### 3.7 动效与 reduced-motion

- 用 `motion_duration()` / `motion_curve()` / `should_animate()`，不在组件里写 `time.time()`
  或自建 easing。
- 连续动画（loading）只改绘制期属性，每帧 `request_repaint()`；显隐/让位不做
  `request_layout()`（ADR 0008）。
- reduced：装饰动效直接落终值、零帧循环，**但状态反馈循环（loading / Progress
  indeterminate / Skeleton）继续播放**——停转会让用户分不清"加载中"与"卡死"；
  `off` 档才连它们一并停止（静态帧、零注册）。不要只把时长设 0 却仍注册动画。

### 3.8 可访问性与命中

- 焦点顺序 = 视觉顺序；键盘可达；ESC 关闭浮层；Enter/Space 激活。
- 颜色不是唯一信息通道：状态同时给文字/图标/形状。
- 对比度：正文 7:1；次级信息 ≥4.5:1；禁用态可放宽但不影响理解。
- 命中区与视觉分离：视觉 12/16，命中 ≥24；负坐标先守卫再换算（AGENTS §18）。

### 3.9 三主题验收

任何组件交付前至少检查：

| 维度 | 检查 |
|:---|:---|
| light / dark / compact | 颜色、边框、阴影、文字不消失、不溢出 |
| 宽度 1366 / 1440 / 1920 | 不横向滚动；图例/标签可读 |
| 空 / 加载 / 错误 / 长文本 | 四态都有设计 |
| 键盘 / 鼠标 | 焦点可见、Tab 顺序合理、命中足够 |
| reduced-motion | 装饰动效零帧循环、终值正确；状态指示器在 `off` 下静态 |

---

## 4. 自研组件逐组件规范

> antd 对应组件（Button / Table / Modal / Menu / Select / Tabs / Form 等）的组件级规范
> 以 antd 官方为准；本节只覆盖没有 antd 对应物的自研组件。两类组件都受 §2/§3/§5/§8 约束。
>
> 每节结构：**角色 / 最近邻原型 → 设计规则 → 现状锚点 → 建议**。
> 「现状锚点」只记录与设计相关的实现事实，完整行为见组件 docstring 与对应 GUIDE。

### 4.1 Chart

**角色 / 原型**：数据可视化，最近邻是 antd「可视化」规范 + 数据展示规范。
核心不是「像某个 antd 组件」，而是可视化的四原则：**准确、有效、清晰、美**。

**设计规则**

- **准确**：柱状图零基线；不截断 y 轴制造虚假差异；分类轴顺序稳定；不遗漏负值/空值。
- **有效**：一图一个结论；系列 ≤ 6；优先直接标注，图例只做补充；去掉无信息装饰。
- **清晰**：标题说结论、副标题说口径/单位；轴标签不重叠；图例可读；Tooltip 带单位。
- **美**：留白足够；颜色克制；网格线弱于数据；不使用渐变/阴影堆装饰。
- **类型**：时间趋势 → 折线/面积；分类对比 → 柱状；分布 → 散点；占比 → 饼/环；
  流程 → 漏斗。类型错了，再美也不准确。
- **交互**：先概览、再聚焦、按需详情；hover 给 Tooltip；不做无意义的入场动画。
- **极端态**：无数据 → Empty/说明；加载 → Skeleton/Spin；错误 → Alert/Result + 重试；
  系列过多 → 折叠/滚动图例；窄宽 → 隐藏图例、减少刻度。

**现状锚点**

- 标题 `14/600`、副标题 `12/400 text_secondary`、图例 `12`、轴 `12 text_secondary`
  （轴标签 2026-12-06 P2 已由 10 收口到 12，`axis_font_size = font_size_sm`）；
  网格 `border_secondary`（`_metrics.py` chart 表的 `title_font_weight` 等）。
- 默认系列色 = `primary/success/warning/error/info` + 各自 `palette[5]`。
- 画布默认 400×250；饼/环/雷达 280×280；设计最小可读尺寸 280×200（`Chart.MIN_WIDTH` /
  `MIN_HEIGHT`）。可用空间更小时按响应式规则降级：窄 / 矮画布隐藏图例、图例总宽溢出时
  逐项省略 `…`、轴标签按可用宽高抽稀、`show_values` 数值标签碰撞抽稀（2026-12-06 P1-2）。
- 背景默认透明；设置背景色时圆角取 `chart_metrics()["background_radius"]` = `border_radius_lg` 8
  （2026-12-02 已按「表面」角色统一）。
- **空 / 加载 / 错误三态已接入**（`chart.py`，2026-12-01，F-CHART-01）：`empty` / `show_empty` /
  `loading` / `error` / `on_retry`；状态视图是图表子组件（保留 title/subtitle、跳过
  plot/legend、阻断 hover），视觉统一走 `ui/_empty_state.py`，优先级 loading > error > empty。
- 悬停取主题 `X_hover` / `palette[5]` 档位（`_hover_tint`），不再按 RGB `+30` 提亮；
  圆环/环形图中心与数据点描边用「挖空表面」色：显式 `surface_color` > `background_color`
  > 主题 `bg_layout`。放在 Card / Modal 等 `bg_container` / `bg_elevated` 表面上时
  由调用方显式传 `surface_color`，避免固定 token 产生色块（2026-12-06 P2）。
- `disabled` 已接入悬停 / 命中闸门（关闭 tooltip / hover 高亮，保留静态图）；Chart 已有
  compact 度量表（`_metrics.py` chart 表 compact 分支）。

**建议**

| 优先级 | 建议 | 说明 |
|:---|:---|:---|
| P0 ✅ | 补空/加载/错误三态 | **已落地（2026-12-01）**：空态用 `Empty` + 「暂无数据」；加载用 Spin；错误用 Alert + 重试 |
| P1 ✅ | 标题 700 → 600 | **已修复**：`title_font_weight` = `font_weight_strong`（600） |
| P1 | 分类色与语义色分离 | 至少 `error` 红只给阈值/告警；普通系列用非状态色；图例说明颜色不代表状态 |
| P1 ✅ | 响应式尺寸 | **已修复（2026-12-06 P1-2）**：最小 280×200；窄宽隐藏图例、图例溢出逐项省略；轴标签按可用宽高抽稀，`show_values` 碰撞抽稀 |
| P1 ✅ | 悬停走色板 | **已修复**：`_hover_tint` 取 `X_hover` / `palette[5]`，暗色不过曝 |
| P2 ✅ | 背景圆角 4 → 8 | **已修复**：`background_radius` = `border_radius_lg` |
| P2 ✅ | 数值标签默认关闭 | `show_values=False` 正确；多系列时开启会互相遮挡，**已补碰撞抽稀**（绘制期跳过相交标签） |
| P2 ✅ | 暗色表面跟随 | **已修复（2026-12-02 用户确认）**：圆环中心/描边改为所在表面 token（`bg_container` / `bg_elevated`） |
| P2 ✅ | disabled 行为 | **已修复**：disabled 时关闭 tooltip/悬停高亮，保留静态图 |
| P2 ✅ | 轴字号 10 → 12 | **已修复（2026-12-06 P2）**：`axis_font_size = font_size_sm`，轴标签 / `paint_bounds` 同步 |
| P2 ✅ | 挖空表面显式 token | **已修复（2026-12-06 P2）**：新增 `surface_color`（优先级 > `background_color` > `bg_layout`） |

### 4.2 Console

**角色 / 原型**：日志/终端输出，最近邻是 antd「字体（代码/终端）」+ 数据展示 + 反馈。
它不是 Input，也不是 Table：读为主、写为辅、可选中复制、可滚动。

**设计规则**

- **表面**：页面内日志跟随 `bg_container`（亮色白底、暗色深底）；终端语义显式用
  `bg_code`（两个主题下都是深色）。二者只能选一个，不要一半白一半黑。
- **排版**：`12/20` 起步；代码/终端用等宽；时间戳 `text_tertiary`；级别色只标级别。
- **可读性**：行距 ≥ 2；长行换行；单行过长不横向滚动；行号/时间列可选但要对齐。
- **交互**：可选中复制；滚动条 overlay/thumb-only；用户上滚暂停自动滚动，回到底部恢复；
  提供「跳到最新」提示（有则更好）。
- **反馈**：复制成功给轻提示；空日志给「暂无日志 + 说明」；清空/暂停有明确状态。
- **极端态**：10 万行不卡（虚拟化已有）；超长行截断/换行；暗色下前景对比足够。

**现状锚点**

- 默认表面 `bg_container`、边框 `border`、圆角 `border_radius_lg` 8、字号 `font_size_sm` 12、
  行间距 2、padding 8/4、滚动条 thumb-only（`console.py`、`_metrics.py` console 表）；
  滚动条视觉 8、命中区外扩到 24（`_SCROLLBAR_HIT_MIN_SIZE`，2026-12-06 P2）。
- 级别色走 `resolve_type_color`，默认 `text`；用户显式 `bold` 用 700（`console.py`）。
- 有文本选择 + `text_selection_bg`；有自动滚动暂停/恢复；空日志居中显示统一空态
  「暂无日志 + 日志输出会显示在这里」（`draw_empty_state`，2026-12-06 P1-1）。
- 已注册焦点并绘制统一焦点环（2px 10% 外环 + 1px primary 边框）；`disabled` 下选择 /
  复制 / 滚轮停止，保留只读展示。

**建议**

| 优先级 | 建议 | 说明 |
|:---|:---|:---|
| P1 ✅ | 补空态 | **已修复（2026-12-06 P1-1）**：「暂无日志」+「日志输出会显示在这里」；无日志时不再留纯空白面板，有日志时零额外绘制 |
| P1 ✅ | 行高校齐 20 | **已修复**：`line_height_sm` 20 |
| P1 ✅ | 焦点提示 | **已修复**：统一焦点环（2px 10% 外环 + 1px primary 边框） |
| P2 ✅ | disabled 闸门 | **已修复**：鼠标选择 / 键盘复制在 disabled 下停止，保留只读展示 |
| P2 ✅ | padding 6 → 8 | **已修复**：水平内边距 8（4px 网格） |
| P2 ✅ | 滚动条命中 ≥24 | **已修复（2026-12-06 P2）**：视觉 8 不变，命中带 24；disabled 时放行 |
| P2 | 等宽字体开关 | 代码/终端语义提供 mono family；普通日志保持系统字体 |
| P2 | bold 700 → 600 | 与 antd 强调字重一致；用户显式 bold 可保留 700 |
| P2 | 复制反馈 | 复制成功用 Message（轻量、不打断） |
| P2 | 表面角色统一 | 作为「代码块」用 6 或 8 需二选一；若按表面角色应 `border_radius_lg` 8（需视觉确认） |

### 4.3 PerformanceOverlay

**角色 / 原型**：开发者 HUD，最近邻是 antd「浮层阴影」+ 数据展示 + Tooltip 层。
它是工具，不是产品内容：要小、要稳、要不抢焦点。

**设计规则**

- **表面**：`bg_elevated` + 次级阴影 + `border_radius_lg`；不遮挡主内容，四角停靠留 8。
- **排版**：FPS 大数字 `24/600`；指标标签 `12/400 text_tertiary`；数值右对齐、等宽数字。
- **颜色**：FPS 按阈值 success/warning/error，但必须同时有数值/标签；无样本显示 `--`。
- **密度**：一行两列、行高 16、gap 2；信息完整但不拥挤；不要加第三条指标列。
- **交互**：整个面板拦截点击，只有关闭按钮有动作；关闭视觉 12 时热区至少 24；
  不抢焦点、不阻断内容交互（tooltip 层无 barrier）。
- **动效**：100ms 采样是数据刷新，不加过渡；隐藏即停帧；不做入场动画。
- **极端态**：无样本、UI 线程冻结、目标帧率未知都要有可读输出。

**现状锚点**

- 232 宽、padding 12、header 18、行高 16、corner margin 8、关闭视觉 12（compact 10）、
  面板圆角 8（`_metrics.py` perf_overlay 表、`perf_overlay.py`）。
- `bg_elevated` + 次级阴影成组（color / offset 6 / blur 16 同档）。
- 字体 `sm/xs/xxl`，weight 600/400；指标标签 / 值 `12`（`font_size_sm`），
  `10` 只用于目标 Hz / FPS 后缀等 HUD 微信息（2026-12-06 P2）。
- 关闭视觉 12 + slack 外扩到 24 命中；无样本时 FPS 与 FRAME/CPU/P95/JANK/DROP
  明细统一显示 `--`（2026-12-06 P2）。
- compact 同步缩 width / padding / header / chart / row / **close_size**（10）。

**建议**

| 优先级 | 建议 | 说明 |
|:---|:---|:---|
| P1 | 关闭命中 ≥24 | 视觉可保持 12，slack 加到 6 或视觉 16 |
| P1 | 阈值色 + 文本双通道 | FPS 数字旁保留 `FPS` 与目标值，避免只靠颜色 |
| P1 | 阴影走主题档位 | offset/blur 用 `shadow_secondary_offset_y/blur`（6/16），不要 metrics 4/16 |
| P2 ✅ | padding 10 → 12 | **已修复**：面板 padding 12（4px 网格），宽度 232 |
| P2 ✅ | 紧凑 HUD 档 | **已修复（2026-12-06 P2）**：compact 同步缩 row / header / close_size |
| P2 ✅ | 关闭 hover | 当前 hover `text_secondary`、pressed 更深，提示可点击 |
| P2 ✅ | 表面圆角 6 → 8 | **已修复**：面板 `border_radius_lg`（表面角色） |
| P2 ✅ | 指标标签 / 值 12 | **已修复（2026-12-06 P2）**：`font_size_sm`；10 仅 HUD 微信息 |
| P2 ✅ | 无样本明细 `--` | **已修复（2026-12-06 P2）**：ms / jank / drop 均不显示 0.0 |

### 4.4 Loading（Spin / SimpleLoading / DotLoading）

**角色 / 原型**：反馈中的「加载状态」，最近邻是 antd `Spin` + 反馈规范。
三者是同一语义的不同表现，不是三种品牌动画。

**设计规则**

- **时机**：操作 >2s 才显示；短操作不要闪一下；`delay` 用于避免闪烁。
- **尺寸**：16 / 20 / 24 三档；独立加载器默认 24（`height_small`）；包裹内容时居中。
- **颜色**：只用 `primary`；遮罩用 `bg_mask`（`0.45`），加载遮罩可更轻，但不要超过
  antd 遮罩强度；不按业务状态换色。
- **文案**：`tip` 用 `12/400 text_secondary`，与指示器垂直居中；文案不换行溢出。
- **行为**：加载中锁交互、保持原尺寸；长任务提供取消/进度；完成后立即移除占位。
- **动效**：连续循环合法；`reduced` 仍旋转（状态反馈）、`off` 静态显示；隐藏时暂停（`_LoadingBase` 协议）。

**现状锚点**

- 颜色默认 `primary`、尺寸默认 `height_small` 24；遮罩颜色 `bg_mask`，
  默认不覆盖其 0.45 alpha（`_loading_base.py`、`loading.py`）。
- `Spin` 旋转 360°/s；`SimpleLoading` 呼吸 1.5Hz；`DotLoading` 1.0Hz（`loading.py`、
  `simple_loading.py`）。
- `delay` 默认 0；`_LoadingBase` 已接 `should_animate_status()` 与暂停协议。
- `Spin.tip` 12/400 + `line_height_sm` 20（2026-12-06 P2）；全窗 LoadingService
  spinner 24（compact 20，落在 16/20/24 档内）。

**建议**

| 优先级 | 建议 | 说明 |
|:---|:---|:---|
| P1 | 明示 2s 阈值 | 文档/示例建议 `delay=2.0` 用于页面级加载；按钮内加载可立即显示 |
| P1 | `off` 档静态验收 | 确认三件套在 `motion=off` 下不注册动画、不占帧（`reduced` 仍旋转） |
| P2 ✅ | tip 排版 | **已修复（2026-12-06 P2）**：12/400 + `line_height_sm` 20 |
| P2 ✅ | 尺寸档规范化 | **已修复（2026-12-06 P2）**：组件 16/20/24；服务 spinner 24（compact 20） |

### 4.5 ModalMask

**角色 / 原型**：裸模态遮罩，最近邻是 antd `Modal` 的 mask + 浮层层级。
它只负责「阻断 + 变暗 + 居中内容」，不负责对话框语义。

**设计规则**

- 遮罩 `bg_mask` `0.45`；不叠加第二层遮罩；若 child 是面板，用 `bg_elevated` + 8 圆角
  + 次级阴影，由面板组件负责。
- 点击遮罩关闭与否是产品决策：破坏性/表单场景默认**不关**（防误触丢数据）；只读提示可关。
- ESC 关闭、焦点陷阱、滚动锁定由浮层/面板层负责；遮罩本身只消费点击。
- fade `0.3s`（表面级）；关闭时先播完再卸载；不因动画重新布局。
- 内容居中且不超过窗口安全边距；窄窗口下内容可滚动。

**现状锚点**

- `bg_mask` 0.45（`theme.py:289`）；`mask_closable=False`（`modal.py:50`）；点击遮罩消费事件；
  内容居中；fade 0.3s（表面级 `duration_slow`，由 `_AnimatedOverlayBase` 驱动，
  `modal.py:191-224`）。
- 无 ESC/焦点逻辑（属于面板/浮层职责）；无自身阴影（由 child 负责）。
- 这是本组里遮罩 alpha / fade 时长全部对齐 antd v6 的组件。

**建议**

| 优先级 | 建议 | 说明 |
|:---|:---|:---|
| P2 | 明确 ESC/焦点归属 | 在文档中写清：ModalMask 不抢焦点，面板需自行 trap/ESC |
| P2 | 遮罩点击策略文档化 | 默认 False 是安全选择；业务可显式 `mask_closable=True` |
| P2 ✅ | 内容安全边距 | **已修复（2026-12-06 P2）**：`layout_centered_panel` 预留 `spacing_lg` 24，窄窗不贴边 |

### 4.6 Fullscreen

**角色 / 原型**：全屏内容层，antd 无对应物；按「表面级浮层 + 布局」规则处理。
它没有遮罩，本质是「把内容提升到 bg_layout 表面并铺满」。

**设计规则**

- 背景 `bg_layout`；内容全屏铺满；无遮罩；不叠加第二个 Fullscreen。
- 必须始终有退出路径：ESC + 可见的关闭/退出按钮或提示；退出后恢复窗口状态。
- fade 0.2s；内容不因动画重排；焦点进入全屏内容，退出后归还。
- 内容按约束适配；视频/画布保持宽高比；文本类限制行宽。

**现状锚点**

- 默认 `bg_layout`（`fullscreen.py:69`）；ESC 关闭；fade 0.2s（`OverlayMotion duration="base"`）；
  `fullscreen` 命名层；无遮罩。

**建议**

| 优先级 | 建议 | 说明 |
|:---|:---|:---|
| P1 | 可见退出 affordance | 不只依赖 ESC；全屏内容角落提供关闭/退出 |
| P1 | 焦点归还 | 退出后焦点回到触发元素 |
| P2 ✅ | 内容最大宽度 | **已修复（2026-12-06 P2）**：新增 `content_max_width`（文本/表单传 960；视频/画布不传仍铺满） |

### 4.7 Icon / Svg

**角色 / 原型**：图标，最近邻是 antd 图标设计规范。
`Icon` 是文本/Emoji/Svg 的统一入口；`Svg` 是路径渲染原语。

**设计规则**

- 尺寸档：12 / 14 / 16 / 20 / 24；默认 16；同一区域统一。
- 单色继承文字；状态色只表状态；可点击图标补 hover/active 与 ≥24 命中。
- 24 网格、线条/圆角/角度落在 8 倍数；视觉重心对齐，不靠手调 y。
- Emoji 只做装饰/兜底；关键操作图标用 Svg，保证跨平台可染色。
- 图标按钮要有可访问标签（`Tooltip` 或 `aria` 等价物）。

**现状锚点**

- `Icon` 默认 16、颜色 `text`；`Svg` 默认色 `text`，路径 fill/stroke 优先
  （`icon.py:47`、`:62`；`svg.py:55`、`:219-229`）。
- 可点击 `Icon` 有 hover 光标与 `_pressed` 标志，但 `_pressed` 只写不读、render 不消费，
  颜色也不变（`icon.py:104-126`、`:249-272`）；`disabled` 未拦截 hover/pressed 处理器。
- 默认 `size=16.0` 是字面量，不随 compact / 字号缩放（`icon.py:47`）。

**建议**

| 优先级 | 建议 | 说明 |
|:---|:---|:---|
| P2 | 可点击态视觉 | hover/active 改 `primary`/`primary_hover`；命中 ≥24 |
| P2 | 清理死状态 | `_pressed` 要么在 render 中消费（压深/变色），要么删除 |
| P2 | disabled 闸门 | disabled 时不显示手型光标、不记录按下 |
| P2 | 尺寸档校验 | 组件层不做枚举，但文档/示例统一 12/14/16/20/24 |
| P2 | 状态图标 | 成功/警告/错误图标用语义色 + 文字，不单独用颜色 |

### 4.8 Effects（Opacity / Transform / ClipRect / ClipPath / Shadow / Border / Background / Visible / Disabled）

**角色 / 原型**：无观点的视觉原语，antd 无对应组件；只服从令牌、层级、动效与语义规则。

**设计规则**

- **布局透明**：效果器不改变子组件布局（父约束下传，自身取子尺寸）。
- **颜色不预设**：`Background` / `Border` 默认无填充/无描边；调用方传 token。
- **阴影成组**：color / offset / blur 取同一档（light / medium / secondary），不跨档拼。
- **边框与阴影二选一**：在流内容用边框，浮起才用阴影；不要两者叠加制造「卡片套卡片」。
- **透明度下限**：正文/关键信息不要低于可读对比；禁用态用 `text_disabled` 而非整体 0.2。
- **Transform / Clip 只用于动效/揭示**：绘制期生效，不参与布局；动画帧不 `request_layout()`。
- **Visible vs Disabled**：`Visible` 隐藏但保留状态；`Disabled` 禁交互 + 轻遮罩提示不可用，
  遮罩不能淹没语义色（选中/填充仍可辨）；需要卸载用 `Show` 默认行为。

**现状锚点**

- `_SingleChildEffectBase` 布局透明代理（`effects/_base.py:50-58`）。
- `Shadow` 默认颜色 `shadow_medium_color`，但模糊/偏移取 `shadow_light_*`（`shadow.py:69-92`）。
- `Opacity` 为 0 时不可命中（`opacity.py:60-67`）；`Visible` = `Show(keep_alive=True)`。
- `Background` / `Border` 默认 `None` → 不绘制（`background.py:39-42`、`border.py:37-39`）；
  默认 `radius=0`，调用方不传就是直角。
- `Disabled` 遮罩用 `fill_quaternary` 5%（`disabled.py:62`、`:315`）：暗色下该 token 偏白，
  会把内容**提亮**而不是压暗；`radius=0` 还会把圆角子组件切成直角。

**建议**

| 优先级 | 建议 | 说明 |
|:---|:---|:---|
| P1 | Disabled 遮罩方向 | 用 `bg_mask` 低 alpha 或 `text_disabled` 语义，亮/暗都应是「压暗」；继承子组件圆角 |
| P2 | Shadow 档位成组 | 默认用 light 组，或显式 medium 组；不要 medium 色 + light 模糊 |
| P2 | 边框/背景默认圆角 | `radius=None` → `theme.border_radius`，与控件圆角一致（当前 0） |
| P2 | 文档补「边框 vs 阴影」 | 在效果器 docstring 写清使用边界 |
| P2 | 透明度可访问性 | 禁用/次要文本不要用整体 Opacity 压到不可读 |

### 4.9 Layouts（Row / Column / Container / Stack / Positioned / GridView / ListView / ScrollView / Scrollbar / Wrap / Center / Align / Padding / SizedBox / Expanded / Flexible / Spacer）

**角色 / 原型**：Flutter 语义的布局原语，与 antd 的 Flex/Space/Layout 不是同一套。
它们不提供视觉身份，但决定页面节奏，必须服从 antd 的网格与表面规则。

**设计规则**

- 间距落 4px 网格；优先 8/16/24；`spacing_sm` 12 是半步。
- 容器（`Container`）是「表面」：`bg_container` / `bg_layout` + `border_radius_lg`（8）
  + `border`；不做无意义的阴影。
- 栅格（`GridView`）：gutter 16；一行最多 4 张卡片；窄宽自动减列；单元格内边距 16。
- 列表（`ListView`）：行视觉属于**行模式**——显式 `size`（32/40/48）或 `row_height` 时启用
  行高、分割线 `border_secondary`、hover `fill_secondary`；默认（`size` / `row_height` 均未传）
  是页面滚动容器，不绘制行 hover，需要时显式 `hoverable=True`。
- 滚动条：overlay、thumb-only、6-8 宽、圆角胶囊、hover 加深；不常驻抢占布局。
- `Stack` / `Positioned`：用于浮层/角标，不用于常规排版；z 序显式。
- **口径确认（2026-11-30 用户确认，2026-12-06 复核）**：`Container` 默认圆角取
  `theme.border_radius`（6）且不默认绘制表面 / 阴影，显式传 `bg_container` /
  `border` / `shadow` 才成卡片；`GridView` 的 `cell_padding` 默认 0、列数不设 4
  上限（卡片场景由调用方传 gutter / padding，一行最多 4 卡是设计建议而非硬规则）。
  这两条与本节上方「默认 8 + border」「cell padding 16 / 一行最多 4 卡」的早期表述
  冲突时，以本口径为准。
- `Wrap`：行间距 ≥ 主轴间距；最后一行不拉伸。
- 响应式：用 `LayoutBuilder` / `MediaQuery` + 断点，不写死 1366。

**现状锚点**

- `GridView` 默认 `spacing=12` / `run_spacing=12`（compact 8），已回到 4px 网格。
- `Wrap`：未显式 `run_spacing` 时行距跟随 `spacing`（`run_spacing == spacing`），
  显式 0 仍是「不要行距」；只设 `spacing` 不再出现行距 0（2026-12-06 P2）。
- `Scrollbar` 轨道/滑块用 `fill` / `fill_secondary` / `fill_tertiary`；轨道圆角
  `border_radius_sm`、滑块 `width/2`；自动隐藏淡出走 `motion_duration("slow")` +
  `motion_curve("leave")`；视觉 6–8、命中 ≥24（2026-12-06 P2）。
- `Splitter` 虽是 antd 组件，但热区/状态可作参考：bar 6、handle 20、hover/active `primary`、
  背景 `fill_secondary/tertiary`（`_metrics.py:466-472`、`splitter.py:712-739`）。

**建议**

| 优先级 | 建议 | 说明 |
|:---|:---|:---|
| P2 ✅ | GridView 默认 10 → 12 | **已修复**：默认 12（compact 8） |
| P2 | 布局示例统一 gutter 16 | 文档/示例不出现 10/14/18 的 gutter |
| P2 ✅ | 滚动条热区 | **已修复（2026-12-06 P2）**：视觉 6–8，命中 ≥24；ScrollView / Console 同步 |
| P2 ✅ | 滚动条动效 | **已修复**：`motion_duration("slow")` + `motion_curve("leave")` |
| P2 ✅ | 滚动条圆角一致 | **已修复**：轨道与滑块统一胶囊半径（`size / 2`） |
| P2 ✅ | Wrap 行距 ≥ 主轴间距 | **已修复（2026-12-06 P2）**：`run_spacing` 未显式时跟随 `spacing` |

### 4.10 Control Flow 与过渡

**角色 / 原型**：`For` / `Show` / `Switch` / `Match` / `Index` / `Provider` / `ErrorBoundary`
是渲染控制，antd 无对应组件；视觉上只关「出现/消失/切换」的过渡。

**设计规则**

- 过渡语义对齐 antd：**Adding**（新增元素要能被识别）、**Receding**（移除要说明）、
  **Normal**（不变元素保持上下文）。
- 默认不做动画：高频数据列表、表单联动、条件切换立即完成；只有浮层/展开/新增高亮值得动。
- `Show` 默认卸载（无离场）；需要离场用 `transition=True`（0.2s fade）。
  `Visible` 隐藏保留状态，不播放动画。
- 列表增删不整表重排；需要高亮新增项时用背景色渐隐（几秒），不改变行高。
- reduced/off 直接终值。

**现状锚点**

- `Show(transition=True)` 0.2s 淡出，与 `keep_alive` / `fallback` 互斥
  （`control_flow/show.py:79-103`、`:253-310`）。
- `For` / `Index` 按 key 复用；`Visible` = `Show(keep_alive=True)`（`visible.py:14-53`）。
- 默认 `transition=False`，零开销（`show.py:288`）。

**建议**

| 优先级 | 建议 | 说明 |
|:---|:---|:---|
| P2 | 文档补过渡语义 | 在控制流文档写清 Adding/Receding/Normal 的适用场景 |
| P2 | 高亮新增行 | 表格/列表新增项用 `primary_bg` 渐隐 2-3s，不永久着色 |

### 4.11 基础设施（OverlayComponent / Shortcuts / Actions / AnimatedProps / RouterView）

- **OverlayComponent**：只定义显隐/层/生命周期，无视觉；视觉由子类负责。显隐动画统一用
  `OverlayMotion`，不做入场动画的组件不要强行加。
- **Shortcuts / Actions**：无视觉；要求键盘可达、冲突可诊断、焦点不丢失。
- **AnimatedProps**：动效原语；目标属性必须可插值；用 `motion_duration()` / `should_animate()`；
  不对布局属性做高频动画。当前默认 `duration=0.3` + `EaseOutCurve`（`animated_props.py:91`、
  `:151`），未走 motion token，建议改为启动时解析。
- **RouterView / MediaQuery / LayoutBuilder**：无视觉；不改变页面令牌与断点体系。

---

## 5. 新建 / 改造组件设计检查清单

> 所有组件通用：antd 对应组件另对照 antd 官方组件文档；自研组件另过 §4 的逐组件规范。
> 按顺序过，缺一项视为未完成设计：

| # | 检查项 | 通过标准 |
|:--|:---|:---|
| 1 | 角色 | 说清它是「antd 对应组件 / 自研视觉组件 / 原语 / 基础设施」；前两类必须过本规范 §2/§3 |
| 2 | 原型 | antd 对应组件以 antd 官方为准；自研组件找最近邻原型，并写明借用了哪几条规则 |
| 3 | 令牌 | 颜色只读 Alias/Component；尺寸只读 `theme.*` / `_metrics.py`；无字面量 |
| 4 | 字号 | ≤3 档；用 `font_size_*`；不出现 11/13/17 等一次性字号 |
| 5 | 字重 | 400/600；700 仅用户显式 bold |
| 6 | 间距 | 布局间距落 4px 网格；padding/gap 来自 metrics；布局不出现 10/11/13/15/18/20（控件内边距按 antd ComponentToken 取 15/11/7 属正常） |
| 7 | 圆角 | 按角色：控件 6 / 表面 8 / 小件 4 / 胶囊；不混用大圆角 |
| 8 | 层级 | 在流用边框；浮层才用阴影；阴影成组取档 |
| 9 | 表面 | `bg_layout` / `bg_container` / `bg_elevated` 三层；不硬编码白/灰 |
| 10 | 状态 | default / hover / focus-visible / pressed / disabled；按语义补 selected/loading |
| 11 | 焦点 | 键盘可见；不无替代移除焦点；焦点顺序合理 |
| 12 | 禁用 | 只禁交互，不覆盖选中/语义色；对比可读 |
| 13 | 空态 | 说明原因 + 下一步；不是空白或一句「暂无数据」 |
| 14 | 加载 | >2s 才显示；保持尺寸；长任务可取消 |
| 15 | 错误 | 原因 + 处理建议 + 重试；重要失败用 Modal |
| 16 | 长文本 | 换行/省略 + Tooltip；窄宽保留主信息；不压图标 |
| 17 | 数字 | 千分位/精度/单位/等宽；同屏同级一致 |
| 18 | 动效 | 0.1/0.2/0.3；reduced/off 终值；不做无意义动画 |
| 19 | 布局动画 | 只落在条目级布局根；不用整窗 `request_layout()` |
| 20 | 命中 | 视觉与命中分离；≥24；负坐标守卫 |
| 21 | 对比度 | 正文 7:1；次级 ≥4.5:1；颜色非唯一通道 |
| 22 | 暗色 | 三主题走查；无消失/无低对比 |
| 23 | 紧凑 | 字号/行高/padding 同步缩；不溢出 |
| 24 | 响应式 | 1366/1440/1920 可用；窄宽有降级 |
| 25 | 验收 | light/dark/compact × 空/加载/错误/长文本 截图或测试 |

---

## 6. 反模式

| ❌ 反模式 | ✅ 正确做法 | 依据 |
|:---|:---|:---|
| Chart 用 `error` 红画普通系列 | 语义色只给阈值/告警；分类用非状态色 | antd 色彩：功能色只表状态 |
| Console 给每行日志上不同颜色 | 只有级别/关键字着色，正文 `text` | 意义感：颜色不装饰 |
| 布局用 10/11/13px 间距（把控件内边距当布局模度用） | 布局间距走 4px 网格 + metrics；控件内边距取 antd ComponentToken（15/11/7） | antd 布局：4px/8px 网格 + 组件 token |
| 卡片套卡片都加阴影 | 在流用边框；浮层才阴影 | antd：flat-first |
| 阴影 color 用 medium、blur 用 light | 同档位成组取 | antd 三层阴影 |
| 圆角 16 的按钮/4 的卡片 | 按角色：控件 6 / 表面 8 / 小件 4 | antd 形状 |
| 两个 primary 实心按钮并排 | 一个主操作，其余 default | antd DESIGN.md |
| 图表空数据画空白坐标轴 | Empty + 说明 + 操作 | antd 空状态 |
| 加载 0.2s 闪一下 | `delay` / 2s 阈值 | antd 反馈 |
| 只靠颜色表达状态 | 颜色 + 文字/图标/形状 | 可访问性 |
| 组件去掉 focus 边框 | 1px primary + 2px 10% 外环 | antd 焦点/Input activeShadow |
| 禁用态把选中色换成灰 | 只禁交互，保留语义色 | AGENTS §6 / 历史 bug Rate |
| 大列表每行入场动画 | 默认无动画；只高亮新增项 | antd 过渡：克制 |
| 用 30/38 展示字号 | 产品内最大 24（无 token 不发明） | 本仓字阶 |

---

## 7. 现状差距与优先级（2026-11-30 静态审计）

> 执行状态（2026-12-01）：按 `AUDIT_design_2026-11-30.md` §12 的 P0 → P1-A → P1-B → P2 批次已完成落地
> （提交见 CHANGELOG；每批 ruff/mypy/pytest 全绿）。下表 ✅ = 已修复、⚠️ = 部分修复或有明确后续项。
>
> 2026-12-06 追加：与 `https://ant.design/design.md` 及 antd 包源码逐条对账，修正 4 类冲突
> （`easing_default`、控件圆角、Alert 圆角、组件级内边距/字号），见下表末四行。
>
> 2026-12-06 P2 追加：`AUDIT_design_2026-12-06.md` §六「第二批」全部落地，见下表末六行
> 与 §4 各组件「已修复（2026-12-06 P2）」条目。
>
> 口径：只列「影响自研组件与 antd 并排一致性」的项；不包含功能缺陷。
> antd 对应组件的组件级差距按其官方规格另行审计，但它们同样必须满足 §3 状态契约与 §8 验收矩阵。
> 所有视觉变化默认「需视觉确认」，不在本规范直接改代码。

| 优先级 | 组件 | 差距 | 建议 | 视觉变化 |
|:---|:---|:---|:---|:---|
| P0 ✅ | Chart | ~~无空/加载/错误态~~ **已修复 2026-12-01**（F-CHART-01；同批 Table/Transfer/Select/TreeSelect 空态） | 补 `Empty` / Spin / Alert + 重试 | 新增状态 |
| P1 ✅ | Chart | 标题/饼图标签 700 → **已修复 600**；悬停 `+30` → **已修复 `X_hover` 色板**；分类色 → **已修复（`chart_colors` 分类色板，语义色只给阈值/告警；2026-12-02 用户确认）** | 600；分类色；走 `X_hover`/色板档 | 是 |
| P1 ✅ | Chart | 固定 400×250，无响应式降级 —— **已修复 2026-12-06**（最小 280×200；窄宽隐藏图例、图例溢出省略、轴标签 / 数值标签抽稀） | 最小尺寸 + 隐藏图例/刻度 | 是 |
| P1 ✅ | Chart | 暗色表面耦合：圆环中心/描边用 `bg_container` —— **已修复（2026-12-02 用户确认）** | 按所在表面取 `bg_layout`/`bg_elevated` | 是 |
| P1 ✅ | Console | 无空态 —— **已修复 2026-12-06**（统一 `draw_empty_state`：「暂无日志 + 日志输出会显示在这里」） | 「暂无日志」+ 说明 | 新增 |
| P1 ✅ | Console | 注册焦点但无视觉；disabled 未闸门选择/复制 —— **已修复**（焦点环 + disabled 交互闸门） | 焦点外环；disabled 停交互 | 是 |
| P1 ✅ | Tabs | 窄宽等分兜底后标题仍按自然宽绘制、压到相邻标签 —— **已修复 2026-12-06**（按可用宽度截断 + 省略号，绘制宽度不越界） | 截断 + `…` | 是（窄宽） |
| P1 ✅ | Button | `text` / `link` 变体命中高 18 < 24 —— **已修复 2026-12-06**（`expand_hit_rect` 命中 ≥24×24，视觉 / 布局不变） | 命中 ≥24 | 是（热区） |
| P1 ✅ | Select | clear 命中 18、chip 关闭命中 16 —— **已修复 2026-12-06**（clear ≥24；chip 关闭 ≥24 并钳制在本 chip 内） | 命中 ≥24 | 是（热区） |
| P1 ✅ | Cascader / TreeSelect / RangePicker | 键盘焦点不可见；RangePicker 未注册 FocusManager（Tab 不可达） —— **已修复 2026-12-06**（统一焦点环；RangePicker 注册 + Enter/Space/↓ 打开、Esc 关闭） | 焦点环；Tab 可达 | 是（焦点） |
| P1 ✅ | PerformanceOverlay | 关闭命中 20 < 24；阴影 offset/blur 未走主题 —— **已修复**（命中 ≥24 + secondary 成组阴影） | slack 6 或视觉 16；用 `shadow_secondary_*` | 是（热区） |
| P1 ✅ | Loading | 2s 阈值/降级 —— **已口径化**：`reduced` 仍旋转（状态反馈）、`off` 静态零注册；文档与测试同步 | 文档 + 示例；`off` 验收 | 否 |
| P1 ✅ | Fullscreen | 无可见退出 affordance —— **已修复**（角落退出按钮 + ESC + 焦点归还） | 角落退出按钮 + ESC | 是 |
| P1 ✅ | 全局 | 自研组件 focus 可见性不统一 —— **已修复**（`ui/_focus_ring.py` 统一 1px + 2px 外环） | 统一 1px+2px 外环（参考 `_picker_base.py:1023-1040`） | 是 |
| P1 ✅ | 全局 | disabled 未接入 Chart/Console/Icon/Scrollbar —— **已修复**（Chart/Console/Scrollbar/Splitter/ListView/GridView/Segmented/Icon 交互闸门，静态语义色不灰化） | disabled 时停 hover/选择/拖拽，保留静态展示 | 是（行为） |
| P2 ✅ | ModalMask | ESC/焦点归属未文档化 —— **已文档化**（`GUIDE_overlay.md`「事件与焦点」：ModalMask 职责边界 + `sync_focus_trap()` 协议） | 文档写清职责 | 否 |
| P2 ✅ | Console | 行高 18；bold 700；padding 6；compact 只缩字号 —— **已修复**（行高 20 走 `line_height_sm`；600；padding 8；compact padding 4 + line_height 18） | 20 行高；600；8；补 compact padding | 是 |
| P2 ✅ | PerfOverlay | padding 10；compact 只缩宽 —— **已修复**（padding 12；compact 宽 200 / header 16 / row 14 / chart 36） | 12（宽度 +4）；补 compact 档 | 是 |
| P2 ✅ | Loading | 遮罩 `overlay_opacity=0.5` 覆盖 `bg_mask` 0.45 —— **已修复**（Spin/SimpleLoading/DotLoading 默认 None = bg_mask 原值） | 默认用 `bg_mask` 自带 alpha（P2） | 是（轻微） |
| P2 ✅ | Effects | Shadow 跨档 → **已修复同档成组**；Disabled 遮罩偏白/直角 → **已修复 `bg_mask` + 圆角继承**；Border/Background 默认 radius 0 → **已修复**（`radius=None` 时用 `theme.border_radius`）；Shadow 圆角 → **已修复**（`radius` 参数，圆角分层近似） | 同档成组；压暗 + 继承圆角；默认 `border_radius` | 是 |
| P2 ✅ | GridView | 默认 spacing 10 —— **已修复**（12，compact 8） | 12 | 是 |
| P2 ✅ | Scrollbar | 0.6s 线性淡出 → **已修复**（`motion_duration("slow")` + `motion_curve("leave")` + reduced 降级）；轨道/滑块圆角 → **已修复**（`Scrollbar.radius = size/2` 同源胶囊） | `motion_duration("slow")` + `motion_curve("leave")`；统一圆角 | 是 |
| P2 ✅ | AnimatedProps | 默认 `duration=0.3` + `EaseOutCurve`，未走 motion token —— **已修复**（启动期解析 + reduced/off 落终值） | 启动时解析 `motion_duration()` / `motion_curve()` | 是 |
| P2 ✅ | Icon | `_pressed` 死状态；`size=16` 不随 compact；disabled 仍手型 —— **已修复**（`_pressed` 消费；尺寸随字号/compact；disabled 闸门） | 消费/删除 `_pressed`；尺寸跟字号；disabled 闸门 | 是 |
| P2 ✅ | Chart | 图例色块复用 `bar_radius` → **已修复**（独立 `legend_swatch_radius`）；数字格式/轴宽/hover 色板 → **已修复**；compact 表 → **已补**；分类色与语义色分离 + 暗色表面跟随 → **已修复（2026-12-02 用户确认）** | 独立 swatch 圆角；补 compact 表 | 是 |
| P2 ✅ | Chart / Console / PerfOverlay | 浮层表面圆角已统一 8；Chart 背景圆角 → **已修复 `border_radius_lg`** | 二选一，写清角色 | 是 |
| P1 ✅ | 动效 | `easing_default` 误用 Flutter fastOutSlowIn `(0.4,0,0.2,1)`，与本表 §2.5 写的 `motionEaseInOut` 不符 —— **已修复 2026-12-06**（改为 `(0.645,0.045,0.355,1)`，与 antd 同值；fastOutSlowIn 保留为 `Curves.fast_out_slow_in`） | 默认曲线与 antd 同值 | 是 |
| P1 ✅ | Input / Select | 触发器圆角 4（小件档），与 §2.4「控件 6」及 antd `borderRadius` 不符 —— **已修复 2026-12-06**（取 `theme.border_radius`；Picker / Cascader / TreeSelect 触发器本就是 6，现已全一致） | 控件表面统一 6 | 是 |
| P2 ✅ | Alert | 圆角 4（小件档），antd 用 `borderRadiusLG` —— **已修复 2026-12-06**（取 `border_radius_lg` 8） | 表面档 8 | 是 |
| P2 ✅ | Button / Input / Select / Tag / Card / Modal / Table | 组件级内边距与 Tag 字号未按 antd ComponentToken —— **已修复 2026-12-06**（Button 15/7/15；Input·Select 11/7/15；Tag 字号 12 + padding 7；Card 24/24 + actions 12；Modal 20 竖 24 横，拆 `padding_v`/`padding_h`；Table cell 16） | 按 antd 组件 token 取值，见 §2.2/§2.3 | 是 |
| P2 ✅ | 字号收口 | Chart 轴 / Timeline 时间戳 / Table 编辑错误·图片占位 10；Progress 环内 32；Spin.tip 14；LoadingService 32 —— **已修复 2026-12-06 P2**（分别 12 / 12 / 12 / 字阶 ≤24 / 12+20 / 24·compact 20） | 12；字阶夹取；24 | 是 |
| P2 ✅ | 数字一致性 | Font 无 tabular-nums；Table 数值列无千分位 / 精度 —— **已修复 2026-12-06 P2**（`Font(tabular=True)` → DWrite `tnum`；`TableColumn(thousands=, precision=)`） | 等宽数字；可选 formatter | 是（数字） |
| P2 ✅ | 状态补齐 | Select 空态单句 / 无 loading；Empty 默认无下一步；Steps 无 error；Pagination 激活边框非 primary —— **已修复 2026-12-06 P2**（默认 details + `loading`；`EMPTY_DETAILS`；`Steps.status` / `StepItem.status="error"`；激活边框 primary） | 空态下一步；loading；error；selected | 是 |
| P2 ✅ | 表面 / 网格 / compact | Table 无默认表面且外框直角；Notification 13/14/15/26；Steps 6/10；Alert compact 6/10；Wrap 行距 0；Table/ListView/Upload/Timeline/Notification/Picker 无 compact —— **已修复 2026-12-06 P2** | 默认表面 8 圆角；4px 网格；compact 换档 | 是 |
| P2 ✅ | 焦点环 / 命中 / 其他 | 7 个组件焦点环缺 1px 边框；Button text hover fill_tertiary；ScrollView disabled；Scrollbar/Console 命中 8/12；PerfOverlay 无样本 0.0；Chart 挖空表面固定 —— **已修复 2026-12-06 P2**（焦点环双通道；fill_secondary；闸门；24；`--`；`surface_color`） | 统一双通道；热区 ≥24；显式表面 | 是 |

> P0 = 缺状态导致内容不可理解；P1 = 与 antd 并排明显不一致或可访问性不足；
> P2 = 一致性/精致度问题，可排期。

### 7.1 2026-12-09 逐组件 antd v6.7.2 对账（已落地）

对 `es/<component>/style/*.js` 逐文件复核组件 token 与动效，按 antd 源码修正如下
（每条都有回归测试；原值以「旧 → 新」标注）：

| 组件 | 修正项 | 旧 → 新（antd 来源） |
|:---|:---|:---|
| Segmented | 轨道 / 选中项表面；未选中项 hover 文字色；文字色过渡 | `track_bg` fill_tertiary→`bg_layout`；`thumb_bg` bg_container→`bg_elevated`；新增 `item_text` / `item_hover_text` / `item_selected_text`；补 0.2s 文字色过渡 |
| Alert | 描述字号；图标间距；关闭件 | 描述 12→14（`fontSize`）；图标间距按有无描述 8/12（`marginXS`/`marginSM`）；关闭件 14→12（`fontSizeIcon`），hover → `colorText` |
| Message | 内边距 / 图标 / 动效 | padding 8/8→**9/12**（contentPadding 9 + paddingSM 12）；icon 18→16（`fontSizeLG`）；icon_gap 4→8（`marginXS`）；条目动效 0.3s→**0.2s**（`motionDurationMid`） |
| Notification | 入场位移 / 条目动效 | 位移「整卡宽/高」→**固定 64**（`notificationMotionOffset`）；条目动效 0.3s→**0.2s** |
| Tooltip | 字号 / 圆角 / 最小尺寸 / 最大宽 | 12→14（`fontSize`）；4→6（`borderRadius`）；min_width 10→**28**（`borderRadius×2 + sizePopupArrow16`）；新增 min_height 32 / max_width 250 |
| Avatar | 默认底色 / 文字字号 / 方形圆角 | bg primary→**`text_placeholder`**（`avatarBg = colorTextPlaceholder`）；三档字号统一 14（`textFontSize* = fontSize`）；方形圆角 4/4/4→**4/6/8** |
| Radio | 选中态填充与圆点 | 填充 bg_container→**主色实心**，圆点 primary→**白色**（`radioColor = colorWhite`）；圆点直径 `dot×0.45`→**`dot − (4+lineWidth)×2`**；disabled 边框 `text_disabled`→`border` |
| Checkbox | 半选态；勾选曲线；disabled 边框 | 半选不再填主色框 + 横线，改为**未选外观 + 居中主色实心方块**（`colorBgContainer` + `colorBorder` + `8×8` primary）；勾选曲线 `ease_in_back`→**`ease_out_back`**（0.1s delay + 0.2s）；disabled 边框→`border` |
| Divider | 标题字重；垂直高度 | 标题 600→**500**（`fontWeight: 500`）；垂直无标题高度 `line_height_base`→**0.9em** |
| Badge | 字重 / 内缩 / 呼吸环 | 字重 600→**400**（`textFontWeight: 'normal'`）；角标内缩 `offset//2`→**0**（`translate(50%,-50%)`）；呼吸环起始 scale 1.0→**0.8** |
| Statistic | 标题字号 / 颜色 | 12→14（`titleFontSize = fontSize`）；`secondary`→**`tertiary`**（`colorTextDescription`） |
| Timeline | 正文字号 | 12→14（继承 `fontSize`） |
| Tree | 选中文字色 | `primary`→**`text`**（`nodeSelectedColor = colorText`，选中靠底色区分） |
| Tabs | 选中字重 / card 表面 | 选中 600→**400**（antd 选中只改颜色）；card 未选中底 4%→**2%**（`cardBg = colorFillAlter`）；card 圆角 4→**8**（`borderRadiusLG`） |
| Pagination | 间距 / 字号 / 圆角 / 边框 | `gap` 固定 4→**4/8/12**（`itemSpacing` small/默认/large）；默认字号 12→**14**；item 圆角 4→**6**；未激活边框 `border_secondary`→**透明**；跳页框 48→**50**（`controlHeightLG×1.25`） |

**第二批（结构性对齐）**

| 组件 | 修正项 | 旧 → 新（antd 来源） |
|:---|:---|:---|
| Slider | 轨道 / 手柄尺寸与 hover 模型 | `rail` 3/4/6→**固定 4**（`railSize`）；`handle` 12/14/16→**固定 10**、hover 放大到 **12**（`handleSizeHover`）；轨道色 `primary`→**`primary_border`**（`trackBg`）；强调色单列 `accent`(=primary)；hover 改为「放大 + 3px 实环 + 6px @20% 外带」而非改填充色；刻度点 2×3 短线→**8×8 圆形**；刻度文字 12→**14**、`text_secondary`→`text_tertiary` |
| Collapse | 箭头位置 / 表头 / 内容内边距 | 展开图标由**右侧移到左侧**（`&-icon` 前置 + `arrow_gap` 12）；表头底 `bg_container`→**`fill_quaternary`**（`headerBg`）、hover 不再变色；边框 `border_secondary`→**`border`**；圆角 4→**8**（`borderRadiusLG`）；表头字重 600→**400**；表头高度 40→**46**（`12+22+12`）；新增**内容 `contentPadding` 16 四边**（布局 / 裁剪 / 命中同步） |
| Card | 表头内边距 | 表头原为四边 24，改为**仅水平 24 + 垂直 `header_vertical_pad`**（antd `padding: 0 24px` + `min-height 56`），有标题卡片头部由 ≈70 收到 ≈54 |
| Steps | disabled 语义 | 移除整层 `set_opacity(0.45)`（违反红线 12），状态圈按语义色绘制，仅闸掉 hover 反馈 |
| Transfer | 面板 / 表头 / 行 / 颜色 | `header_height` 36→**40**、`item_height` 28→**32**（`controlHeightLG`/`controlHeight`）；面板圆角 4→**8**，勾选框 / 按钮圆角单列 `check_border_radius`=**4**；边框 `border_secondary`→**`border`**；表头底 `bg_layout`→**`bg_container`**；表头字重 600→**400**；选中行文字 `primary`→**`text`**（只靠底色表达选中）；新增固定面板 **`list_width` 180 / `list_height` 200**，首选尺寸 480×280→**404×200** |

> 说明：上表是**对账后的落地值**，与 §7 早期快照冲突时以本表为准。仍未对齐、
> 需要视觉确认后再动的项见 §7 剩余条目与各审计报告（Table 行高派生 / Table 顶部
> 圆角 / Table 表头分隔线 / Progress 不确定态擦除动画 / Form 标签冒号 /
> Select 面板内边距与选项圆角 / Switch 手柄阴影等）。

**第三批（导航 / 数据展示 / 媒体）**

| 组件 | 修正项 | 旧 → 新（antd 来源） |
|:---|:---|:---|
| Menu | 箭头 / 分割线 | `arrow_size` 12→**10**（`menuArrowSize = fontSize/7×5`）；`divider_height` 9→**3**（`marginBlock: lineWidth` ⇒ 1px 线 + 上下各 1） |
| Descriptions | 内边距 / 字号 / label 色 / 边框 | `padding_h` 8/12/16→**16/24/24**（bordered 各档 `paddingXS/paddingSM/padding` + `paddingLG`）；label / content 字号统一 **14**（antd 与 size 档无关）；label 色 `secondary`→**`tertiary`**（`labelColor = colorTextTertiary`）；label 底带 6%→**2%**（`labelBg = colorFillAlter`）；bordered 边框 `border`→**`border_secondary`**（`colorSplit`）、圆角 0→**8** |
| Tree | 选中高亮 / 勾选框 / 箭头 | 高亮由**整行直角**改为**内缩 8px 圆角 6** 的 wrapper（`node-content-wrapper` 的 `paddingInline: 8` + `borderRadius: 6`）；勾选框 14→**16**（`controlInteractiveSize = controlHeight/2`）；switcher 字形 12→**10** |
| Image | 预览遮罩 | 硬编码 `mask_opacity=0.85`→**`ModalMask` 默认 `bg_mask`(0.45)**（`colorBgMask`），消除字面量违规 |
| Upload | 拖放区边框 / 底色 / 圆角 | 实线→**虚线**（`border: 1px dashed`）；边框色 `border_secondary`→**`border`**（`colorBorder`）；底色 `bg_container`→**`fill_quaternary`**（`colorFillAlter`）；hover 边框 `primary`→**`primary_hover`**；外框圆角 4→**8**（`borderRadiusLG`，行圆角仍 4） |
| Progress | 环形尺寸 / 描边 | 小号环形 80→**60**（`getSize` small）；圆环描边 `max(4, size/10)`→**`max(6, round(size×0.06))`**（`max(3/width×100, 6)`）；compact 环形改为**从基线派生 −8**（消除硬编码 72/112/152） |

> 说明：上表是**对账后的落地值**，与 §7 早期快照冲突时以本表为准。仍未对齐、
> 需要视觉确认后再动的项见 §7 剩余条目与各审计报告（Table 行高派生 / Table 顶部
> 圆角 / Progress 不确定态擦除动画 / Form 标签冒号 / Select 面板内边距与选项圆角
> / Switch 手柄阴影 / Empty 插画尺寸等）。

**第四批（Table 低风险项；行高派生暂缓）**

| 组件 | 修正项 | 旧 → 新（antd 来源） |
|:---|:---|:---|
| Table | 行 hover 底色 | `fill_tertiary`(4%)→**`fill_quaternary`**(2%)（`rowHoverBg = colorFillAlterSolid`，与表头同档） |
| Table | 选择列宽度 | 字面量 **48**→**`selection_column_width` = controlHeight(32)**（`tableSelectionColumnWidth`），并消除 `table.py` 硬编码 |

> **行高派生暂缓**：antd 行高 = `2 × cellPaddingBlock + lineHeight`（默认 54 / MD 46 / SM 38），
> 但本仓 `ListView` 直接复用 `table_metrics()["row_height"]` 作为行视觉高度，改动会级联到
> 虚拟滚动的行索引、命中、摘要高度与 `ListView` 全部几何断言（约 30 处）。已在
> `_metrics.py` 就地留 `TODO(antd 对齐)` 注释，需独立「行密度」批次处理（含 ListView 分离
> 出独立 schema）。
>
> 同理暂缓：Table 表面圆角只作用顶部两角、表头列分隔线常显（`headerSplitColor`）。

**第五批（P0 低风险零散 token；2026-12-10）**

| 组件 | 修正项 | 旧 → 新（antd 来源） |
|:---|:---|:---|
| Button | 尺寸 / 间距 / loading / text 变体 | 圆角统一 6→**按档 4/6/8**（`borderRadiusSM` / `borderRadius` / `borderRadiusLG`）；SM 字号 12→**14**（`contentFontSizeSM ?? fontSize`）；`iconGap` 4→**8**（`marginXS`）；loading 整体 **opacity 0.65**（`opacityLoading`，新增 Alias `opacity_loading`）；text 变体默认 hover→**`fill_tertiary`**、active→**`fill`**，语义色 hover→`X_bg_hover`、active→`X_border` |
| Tag | filled / outlined / checkable / close / disabled | filled 边框→**透明**；outlined 中性底→**`fill_tertiary`**；checkable 未选中→**透明无边框**、checked hover→**`primary_hover`**；关闭件改为**无彩色圆底**，仅 `text_tertiary`→`text`；disabled 底→**`fill_tertiary`**（`colorBgContainerDisabled`） |
| Select | 面板 / 选项 / 触发器 / clear / chip | 选项水平内边距 10→**12**（`controlPaddingHorizontal`）；面板内边距 0→**4**（`paddingXXS`）并计入面板总高；选项圆角→**`border_radius_sm`**；触发器 hover→**`primary_hover`**（focus 仍 `primary`）；clear 14→**12**、色→**`text_quaternary`**；多选 chip 高 22→**24** |
| Input | addon / clear | addon 内边距 8→**7/11/11**（`paddingInline`）；addon 底→**`fill_quaternary`**（`colorFillAlter`）；clear 14→**12**、色→**`text_quaternary`** |
| Switch | loading 图标 | 关闭态→**`rgba(0,0,0,opacityLoading)`**、开启态→**`primary`**（`switchLoadingIconColor` / `switchColor`） |
| Rate | 星尺寸 / 间距 / 颜色 | SM 16→**15**、LG 24→**25**（`controlHeight×0.625`）；间距统一 **8**（`marginXS`）；星色 warning→**`yellow6`**（新增预设色板 Alias `yellow`）；空星 `fill`→**`fill_secondary`**（`starBg = colorFillContent`） |
| Empty | 插画 / 文案 / 间距 | 插画 48→**100**（`controlHeightLG×2.5`；compact 88）；描述 16→**14**、`text_secondary`→**`text_tertiary`**；外层内边距 16→**8**（`marginInline = marginXS`） |
| Form / FormItem | label / help / extra | 每个 label 后追加 **`:`**；label 高度→**`controlHeight(32)`**；help / extra 12→**14**、`text_secondary`→**`text_tertiary`** |

> 说明：上表为 `antd@6.7.2` 逐文件复核后的落地值；P0 只动 token / 度量与局部绘制，
> 未改变组件公开 API。Switch 按下拉伸（`switchHandleActiveInset: -30%`）与 Drawer
> 面板 opacity 0.7→1 在此前批次已落地。

**第六批（P1 结构性对齐；2026-12-10）**

| 组件 | 修正项 | 旧 → 新（antd 来源） |
|:---|:---|:---|
| Drawer | 面板主干 | header 48→**56**；close 16→**24 盒** + gap 8 + hover 圆底；body 四边 **24**；footer **8/16**；面板圆角 **0**、阴影按 placement 定向；关闭色 `text_placeholder`→**`text_tertiary`**；动画曲线→**CSS ease** |
| Modal | 头部 / 关闭 / 间距 | `title_icon_gap` 8→**12**；状态图标 18→**22**（fontHeight）；`content_gap` 仅在有 footer 时追加；关闭 **16 glyph + 32 盒** + hover 圆底；保留居中定位（antd 默认 top 100） |
| Popover / Popconfirm | 表面 / 宽度 / 图标 | Popover padding_h 16→**12**、标题 16→**14**、去掉默认分隔线、宽度 200→**内容驱动 max-content**；Popconfirm 图标恒 **`colorWarning`**、16→**14**，有描述时标题 **600** |
| Message / Notification | 宽度 / 堆叠 / 关闭 | Message 最大宽 600→**无上限**，stack 改**单层扁平占位**；Notification close inset 16→**24**、`text_placeholder`→**`text_tertiary`**、补 hover 圆底 |
| Skeleton | 占位色 / 扫光 / 间距 | 基色 `fill`→**`fill_secondary`**；扫光向 **`fill` 加深**、曲线→**ease**；头像 **40**、行距 **16**；新增有头像 title gap **28** |
| Alert | 有描述形态 / 离场 | 有描述 padding **20/24**、图标 **24**、标题 **16**；离场 **0.3s** + opacity/高度裁剪同步 |
| Result | 图标 / 间距 / 内容区 | 图标 64→**72**；图标→标题 **24**、标题→副标题 **8**；副标题→**`text_tertiary`**；children 容器 **`fill_quaternary` + 24/40 + marginTop 24** |
| Cascader / TreeSelect | 面板 | Cascader 列宽 **111**、触发器 **184**、面板高 **180**、行内边距 **12**、行距 **8**、选项圆角 **4**、选中 **600**、展开图标 `text_tertiary`；TreeSelect padding 拆为 **垂直 8 / 水平 4** |
| Picker | 触发器 / 面板 / RangePicker | Picker 圆角按档 **4/6/8**、large padding **15**；RangePicker 聚焦 **2px primary 下划条**（0.3s ease-out）；日期面板 **288** / 水平 padding **18** |
| Menu | 缩进 / 指示条 / 过渡 | inline indent 20→**24**（2026-12-13 复核修正，原 P1-18 误设为 0）；水平指示条左右内缩 **16**；hover 背景 **0.3s** 过渡 |

> 已知偏差：Picker 日历格子 `background-color 0.2s` 过渡尚未实现（需逐格颜色动画）；
> Modal 仍居中而非 antd 默认 top 100px。两项留待独立批次评估。
>
> 2026-12-13 勘误：P1-18 的「antd v6 inline 不再层级缩进」结论不成立。antd 6.7.2 的
> rc-menu 1.6.2 仍在 inline 模式对 `MenuItem` / `SubMenu` 标题应用
> `paddingLeft = level × inlineIndent`（默认 24），故 `menu.indent` 恢复为 **24**；
> `base_indent` 保持 **20**（首级内容基准），`inline_indent` 实例覆盖继续生效。

**第七批（P2 低风险项；2026-12-10）**

| 组件 | 修正项 | 旧 → 新（antd 来源） |
|:---|:---|:---|
| Collapse | 展开动效 | 高度裁剪之外叠加 **opacity = 展开进度**，与 `collapse` motion 同步 |
| Carousel | 指示条 / 箭头 | 圆点 10/6 → **条形 16×3 / 激活 24×3**，gap 4、offset 12、alpha 0.2/0.75，激活宽度 0.3s；箭头 24→**16**、opacity 0.63→**0.4**（hover 0.3s） |
| Tree | 容器 / 复选框间距 | 容器补 **`bg_container` + radius 6**；`checkbox_gap` 20→**4**（(24−16)/2） |

> 仍未执行（高风险 / 需先决策）：Progress 不确定态整宽擦除、Table 行密度（需先拆
> ListView 行高 schema）、Text 二级语义色（antd `colorTextDescription` = tertiary 45%，
> 与 §2.2 文档「二级 65%」冲突）。

> 2026-12-14 Menu 弹层：补 antd `itemMarginBlock`（`marginXXS` = 4，与 hover 背景
> 左右内缩 `itemMarginInline` 同值）。此前行紧贴面板顶边、hover 背景上 1px / 左右 4px，
> 首项到上边框的距离明显小于左右；现首行 / 末行到边框、相邻行之间均为 4px
> （metrics `item_margin_y`，Menu 与 ContextMenu 共用）。

> 2026-12-23 Dropdown 独立几何（对齐 antd Dropdown，`es/dropdown/style/index.js`）：
> `item_height` = `controlHeight` 32（compact 28）、`panel_pad_y` = `paddingXXS` 4、
> `item_margin_y` 0（行连续）、`hover_inset` 4、`item_pad_x` = `controlPaddingHorizontal` 12、
> `item_border_radius` = `borderRadiusSM` 4、`panel_border_radius` = `borderRadiusLG` 8、
> 分割线 `1px + 上下 marginXXS(4)` = 9；根面板与级联子面板同源。Menu 仍保持
> `item_height` 40 + `item_margin_y` 4（vertical / inline 弹层 40，水平栏 46），
> 两者不再共享几何 schema。

> 2026-12-14 Tree 行结构：高亮背景是 `node-content-wrapper` 自身（`paddingInline` 8 +
> 圆角 6），位于 `indent → switcher(24) → checkbox(16)` 之后，默认随内容宽度收缩；
> 不再按整行内缩 8px 绘制（会切到箭头 / 勾选框）。switcher / checkbox 的
> `marginInlineEnd` 均为 `(24 − 16) / 2 = 4`（metrics `text_gap` 20 → 4），箭头字形在
> 24px switcher 槽位内居中。`Tree.block_node=True`（TreeSelect 面板）时 wrapper 铺满剩余行宽。

---

## 8. 验收与回归

### 8.1 设计走查矩阵

| 维度 | 取值 |
|:---|:---|
| 主题 | light / dark / light-compact / dark-compact |
| 宽度 | 1366 / 1440 / 1920（浮层另测 800 窄窗） |
| 状态 | default / hover / focus / pressed / disabled / loading / empty / error |
| 内容 | 正常 / 空 / 超长文本 / 大数据量 / 多系列 |
| 动效 | full / reduced / off（`set_motion_tier`） |

> 自动化基线：`tests/headless/test_design_matrix.py` 覆盖四主题 × 代表组件状态 + hover/focus
> （headless smoke）；像素级走查仍按本矩阵人工执行。

### 8.2 静态检查

```bash
# 1) 令牌纪律：组件内不得出现硬编码颜色/尺寸
rg -n "#[0-9a-fA-F]{6}|Color\.from_rgb|font_size=\d+|radius=\d+" src/tiny_gui/ui

# 2) 自研组件的主题读取
rg -n "current_theme|_metrics\(\)" src/tiny_gui/ui/chart src/tiny_gui/ui/feedback \
  src/tiny_gui/ui/effects src/tiny_gui/ui/layouts
```

> `rg` 可用时优先；不可用用编辑器全局搜索。白名单：测试、示例、平台层。

### 8.3 代码门禁（涉及 `src/` 改动时）

```bash
uv run ruff check src tests examples
uv run mypy src
uv run pytest
```

---

## 9. 来源与版本

本节所有 antd 结论来自 **antd 6.7.2** 仓库标签下的设计文件（2026-11-30 核对）；
组件级 token 默认值（`paddingInline` / `tagFontSize` / `contentPadding` / `bodyPadding` 等）
于 **2026-12-06** 直接对照 `antd@6.6.8` 发布包源码（`es/*/style/token.js`、`es/*/style/index.js`）
逐条复核：

| 文件 | 用途 |
|:---|:---|
| [`DESIGN.md`](https://ant.design/design.md)（在线渲染版） | v6 机器可读设计文件：色板、字阶、圆角、间距、组件原型、Do/Don't |
| [`DESIGN.md`](https://gitee.com/ant-design/ant-design/raw/6.7.2/DESIGN.md)（6.7.2 标签） | 同上，与 npm `latest` 对齐的固定版本 |
| [`docs/spec/values.zh-CN.md`](https://gitee.com/ant-design/ant-design/raw/6.7.2/docs/spec/values.zh-CN.md) | 自然 / 确定性 / 意义感 / 生长性 |
| [`docs/spec/colors.zh-CN.md`](https://gitee.com/ant-design/ant-design/raw/6.7.2/docs/spec/colors.zh-CN.md) | 系统色 / 产品色 / 中性色 / 功能色 |
| [`docs/spec/layout.zh-CN.md`](https://gitee.com/ant-design/ant-design/raw/6.7.2/docs/spec/layout.zh-CN.md) | 8px 网格 / 24 栅格 / 1440 画板 / 模度 |
| [`docs/spec/font.zh-CN.md`](https://gitee.com/ant-design/ant-design/raw/6.7.2/docs/spec/font.zh-CN.md) | 字体家族 / 14 基准 / 字阶行高 / 字重 / 对比度 |
| [`docs/spec/shadow.zh-CN.md`](https://gitee.com/ant-design/ant-design/raw/6.7.2/docs/spec/shadow.zh-CN.md) | 4 个高度层级 / 光源 / 三层阴影 |
| [`docs/spec/motion.zh-CN.md`](https://gitee.com/ant-design/ant-design/raw/6.7.2/docs/spec/motion.zh-CN.md) | 自然 / 高效 / 克制 |
| [`docs/spec/icon.zh-CN.md`](https://gitee.com/ant-design/ant-design/raw/6.7.2/docs/spec/icon.zh-CN.md) | 图标画板 / 出血 / 形式 / 韵律 / 平衡 / 辨识 |
| [`docs/spec/dark.zh-CN.md`](https://gitee.com/ant-design/ant-design/raw/6.7.2/docs/spec/dark.zh-CN.md) | 暗色舒适性 / 信息一致性 |
| [`docs/spec/visual.zh-CN.md`](https://gitee.com/ant-design/ant-design/raw/6.7.2/docs/spec/visual.zh-CN.md) | 可视化四原则 / 图表类型 / 组件 / 交互 |
| [`docs/spec/feedback.zh-CN.md`](https://gitee.com/ant-design/ant-design/raw/6.7.2/docs/spec/feedback.zh-CN.md) | 反馈层级 / 2s 加载 / Message vs Modal |
| [`docs/spec/data-display.zh-CN.md`](https://gitee.com/ant-design/ant-design/raw/6.7.2/docs/spec/data-display.zh-CN.md) | 表格/卡片/折叠/轮播/树/时间线 |
| [`docs/spec/data-entry.zh-CN.md`](https://gitee.com/ant-design/ant-design/raw/6.7.2/docs/spec/data-entry.zh-CN.md) | 录入模式 / 标签 / 帮助 |
| [`docs/spec/research-empty.zh-CN.md`](https://gitee.com/ant-design/ant-design/raw/6.7.2/docs/spec/research-empty.zh-CN.md) | 空状态：明确 + 邀请 |
| [`docs/spec/research-exception.zh-CN.md`](https://gitee.com/ant-design/ant-design/raw/6.7.2/docs/spec/research-exception.zh-CN.md) | 异常页 / 加载失败 / 部分状态 |
| [`docs/spec/transition.zh-CN.md`](https://gitee.com/ant-design/ant-design/raw/6.7.2/docs/spec/transition.zh-CN.md) | Adding / Receding / Normal |

**版本核对方式**

- npm registry `antd/latest` = `6.7.2`（2026-11-30 查询）；
- antd 6.7.2 的 `DESIGN.md` frontmatter 标注 `version: alpha`，属于仓库新增的机器可读文件；
  与 `docs/spec` 个别表述有差异时，以 **docs/spec + 运行时 token** 为准（例如 `DESIGN.md`
  的 spacing YAML 命名与运行时 `paddingXXS/XS/SM/...` 不同）；
- 本仓 token 参考值固化在 [`tests/theme/antd_reference_data.py`](../tests/theme/antd_reference_data.py)
  （antd 6.6.8），与 6.7.2 的设计文件只存在补丁级差异；升级 antd 时重跑该参考数据并复核本规范。
- 组件级默认值以**发布包源码**为唯一依据，不从 `DESIGN.md` 的 YAML 反推：`DESIGN.md` 是
  浓缩说明（如它是把 `button padding` 写成 `0 15px`、把 `input padding` 写成 `4px 11px` 的
  结果值），而 token 公式（`paddingContentHorizontal - lineWidth` 等）只在源码里。
  两者不一致时以源码为准。

> 访问说明（2026-12-06 更新）：本环境现可直连 `ant.design` 与 `unpkg.com`，因此
> `DESIGN.md` 与 `antd@6.6.8` 源码可直接核对；Gitee 镜像链接作为离线读者与固定版本的备用入口保留。

---

## 附录 A：自研组件清单与评审状态

| 组件 | 类别 | 是否有视觉规格 | 本规范位置 | 责任文件 |
|:---|:---|:---|:---|:---|
| Chart | 视觉组件 | 是（本规范） | §4.1 | `ui/chart/chart.py` |
| Console | 视觉组件 | 是（本规范） | §4.2 | `ui/feedback/console.py` |
| PerformanceOverlay | 视觉组件 | 是（本规范） | §4.3 | `ui/feedback/perf_overlay.py` |
| Spin / SimpleLoading / DotLoading | 视觉组件 | 是（本规范） | §4.4 | `ui/feedback/loading.py` / `simple_loading.py` |
| ModalMask | 视觉组件 | 是（本规范） | §4.5 | `ui/feedback/modal.py` |
| Fullscreen | 视觉组件 | 是（本规范） | §4.6 | `ui/feedback/fullscreen.py` |
| Icon / Svg | 视觉组件 | 是（本规范） | §4.7 | `ui/display/icon.py` / `svg.py` |
| AnimatedProps | 视觉原语 | 否（§2/§3） | §4.11 | `ui/display/animated_props.py` |
| Effects | 视觉原语 | 否（§2/§3） | §4.8 | `ui/effects/` |
| Layouts | 视觉原语 | 否（§2/§3） | §4.9 | `ui/layouts/` |
| Control Flow | 视觉原语 | 否（§4.10） | §4.10 | `ui/control_flow/` |
| OverlayComponent | 基础设施 | 否 | §4.11 | `ui/overlay/component.py` |
| Shortcuts / Actions | 基础设施 | 否 | §4.11 | `ui/shortcuts.py` |
| RouterView / MediaQuery / LayoutBuilder | 基础设施 | 否 | §4.11 | `ui/router_view.py` / `media_query.py` |
| InputHistory | 基础设施（非视觉） | 否 | — | `ui/form/input_history.py` |

---

## 附录 B：一句话速记

- **像 antd，不像「另一个库」**：令牌、网格、字阶、圆角、阴影、动效全部复用。
- **先找原型**：能对应 antd 组件就抄组件规格；没有就抄最近邻 + 全局规则。
- **四个必答**：hover？focus？disabled？empty？答不上就是没设计完。
- **一个主操作，一种状态色，一套分类色**：颜色只表达意图。
- **在流边框，浮层阴影**：不要给静态内容加阴影。
- **动效只为解释**：0.1/0.2/0.3，reduced 落终值。
- **数字不撒谎**：零基线、不截断、带单位、可对比。

# ADR 0006：主题 token 四层模型 + AntD 视觉目标

- 状态：**已采纳**（2026-11-02）；T1–T9 结构重构随 0.8.x，T10–T12 视觉迁移随 0.9
- 日期：2026-11-02
- 关系：修订 `AGENTS.md` §6 的主题模型（T13 同步文档）；取代「Theme 扁平 token 袋 +
  EP ramp 直读」的现状
- 影响面：`theme/theme.py`、`theme/palette.py`、`theme/manager.py`、
  `ui/_component_tokens.py`（新增）、`ui/_metrics.py`、`ui/_semantic_colors.py`、
  Button / Tag / Alert 及全部状态消费组件、`tests/theme/*`、
  `docs/GUIDE_implementation_patterns.md` §6、`docs/MIGRATION_0.9.md`（新增）、
  `CHANGELOG.md`

## 背景

当前 `Theme` 是**扁平 token 袋**：种子、中性语义、EP 状态 ramp
（`X_light3/5/7/8/9`、`X_dark2`）、组件专属尺寸 token 全部平铺在同一命名空间。
由此产生四类问题：

1. **组件直接拼接 token 名**：`getattr(theme, f"{prefix}_light9")` 散落在
   Button / Tag / Alert / Select / Menu / TimePanel 等组件中，ramp 语义（EP）与
   组件语义（按钮悬停、选中面）耦合，改色板即改组件行为。
2. **没有组件级覆盖入口**：用户只能整体替换主题或逐个实例传 `color`，无法表达
   「Tag 统一加高」「Button 禁用态换色」这类组件级定制。
3. **颜色与尺寸分裂**：颜色有 `Theme` 派生，尺寸散落在 `_metrics.py` 与组件硬编码
   （`padding=12` / `spacing=4`），没有统一的组件 schema。
4. **视觉体系停在 EP**：状态矩阵按 Element Plus 对齐，而项目其余设计语言已向
   Ant Design 5.x 靠拢（中性色、字号、行高）。EP ramp 的派生公式与 AntD
   map token 不是同一套，无法只换种子得到 AntD 视觉。

本 ADR 冻结**四层 token 模型**、**AntD 视觉目标**、**组件级覆盖 API** 与
**尺寸/间距边界**，作为后续任务（T2–T14）的裁决依据。

## 决策

### 1. 四层模型

```text
SeedTokens（用户入口：颜色 / 尺寸种子 + components 覆盖）
    │  generate（palette / AntD algorithm）
    ▼
Map tokens（AntD map token：X_bg / X_bg_hover / X_border / X_border_hover /
            X_hover / X_active / X_text_hover / X_text / X_text_active +
            中性 map token：text* / fill* / bg* / border*）
    │  curate（公开小集合）
    ▼
Alias tokens（Theme 公开集合：5 基色 / 中性语义 / 字号 / 行高 / 圆角 /
              spacing / 阴影 / 动画 / 断点）
    │  resolve
    ▼
Component tokens（颜色 ui/_component_tokens.py + 尺寸/间距 ui/_metrics.py）
    │
    ▼
组件 render() / layout()
```

| 层 | 归属 | 职责 | 谁可以读 |
|:---|:---|:---|:---|
| **Seed** | `SeedTokens` | 用户可配置的原始值；种子变化触发整链重算 | 主题内部 |
| **Map** | `Theme` 派生属性（`X_bg` …） | AntD map token 全集；可被 `overrides` 覆盖 | 仅 `_component_tokens.py` / `_semantic_colors.py` / `_metrics.py` |
| **Alias** | `Theme` 公开小集合 | 稳定的公开语义（基色、中性色、字号、圆角、spacing、阴影、动画） | 组件可直接读（无组件级语义时） |
| **Component** | `_component_tokens.py` / `_metrics.py` | 组件状态矩阵与尺寸/间距 schema；应用 `components` 覆盖 | 组件唯一入口 |

**存储仍是扁平属性**：四层是**消费与演进约束**，不是新的嵌套对象。`Theme` 继续以
属性暴露 Map / Alias，便于 `overrides` 与 `components` 校验；但组件代码只允许读取
Alias + Component，禁止直接读 Map ramp。

**依赖方向不变**：`core < theme < platform < ui`。`ui/_component_tokens.py` 与
`ui/_metrics.py` 只能依赖 `theme` / `ui.enums`；`theme` 不得反向 import `ui`。

### 2. 消费规则

1. **组件只读 Alias + Component token**。颜色一律通过 `button_colors` /
   `tag_colors` / `alert_colors` 等 resolver；尺寸/间距一律通过
   `control_metrics` / `tag_metrics` 等 metrics 函数。
2. **Map 可覆盖不可读**：`SeedTokens.overrides` 可覆盖 map token（如
   `primary_bg`），组件不得用 `getattr(theme, f"{prefix}_...")` 拼名读取。
3. **resolver / metrics 显式接收 `theme` 参数**，由组件在 `render` / `layout` 时传
   `theme_manager.current_theme`；resolver 内部不得读 `theme_manager` 单例，
   禁止缓存主题值（§6）。
4. **主题切换安全**：每次 render/layout 重新解析；`Theme` 实例 identity 变化时
   metrics 缓存自动重建。
5. **选中面统一走 Alias `primary_bg`**（T10 后 = AntD `colorPrimaryBg`），
   不得使用 EP ramp 或层名推导。

### 3. 命名语法

| 类别 | 语法 | 示例 |
|:---|:---|:---|
| 颜色 Map / Alias | `{part}_{element}_{state?}` | `primary_bg`、`primary_bg_hover`、`primary_border_hover`、`primary_text_active`、`text_secondary`、`bg_elevated`、`border_secondary`、`fill_tertiary` |
| 颜色 Component | 组件 schema 内平铺 `{role}_{element}_{state?}`（省略组件前缀） | `ButtonColors.bg_hover`、`TagColors.close_hover_bg`、`AlertColors.title` |
| 尺寸/间距 Alias | `spacing_{size}` / `{family}_{size}` | `spacing_sm`、`font_size_base`、`line_height_lg`、`border_radius_sm` |
| 尺寸/间距 Component | schema 内 `{part?}_{dimension}_{size?}`（根节点省略 part） | `height`、`padding_x`、`padding_y`、`close_size`、`item_height`；全名写作 `Tag.height`、`Button.padding_x_sm` |
| 主题级组件 token（过渡期） | `{component}_{dimension}_{size?}` | `tag_height_small`、`tabs_indicator_height`（T12b–T12d 归位后删除） |

**禁止**：新代码出现一次性角色名（只为单个分支存在的 token）；token 名中编码
EP 语义（`lightN` / `dark2`）作为**新**公开名。

### 4. AntD 视觉目标

#### 4.1 默认种子

| 种子 | 值 |
|:---|:---|
| `color_primary` | `#1677ff` |
| `color_success` | `#52c41a` |
| `color_warning` | `#faad14` |
| `color_error` | `#ff4d4f` |
| `color_info` | `#1677ff`（同 primary） |

`SeedTokens` 的完整自定义种子能力保留：用户传任意品牌色时，全部 map token 按同一
算法从该种子派生；参考值测试按种子参数化，不锁死默认品牌色。

#### 4.2 Map token

每个语义色 `X ∈ {primary, success, warning, error, info}` 派生：

```text
X_bg            X_bg_hover       X_border        X_border_hover
X_hover         X_active
X_text_hover    X_text           X_text_active
X（基色，同时作为 Alias 公开）
```

中性 map token（对齐 AntD `generateNeutralColorPalettes`）：

```text
text / text_secondary / text_tertiary / text_quaternary /
text_placeholder / text_disabled
fill / fill_secondary / fill_tertiary / fill_quaternary
bg_layout / bg_container / bg_elevated / bg_spotlight / bg_mask / bg_code
border / border_secondary / border_disabled
white / black
```

- `X_bg` 的语义 = AntD `colorXbg`（如 `primary_bg` = AntD `colorPrimaryBg`，
  **不再等于 EP `light9`**）。
- 色板生成以 `@ant-design/colors` v7 `generate()` 为基准（索引 0–9，基色位于
  索引 5），并在 T10 修正现有 `generate_palette` 的索引方向 / HSV 步进差异。
- `make_variants` 改为同一算法的任意基色派生，供自定义 `color=` 路径使用。

#### 4.3 darkAlgorithm

- 暗色主题不手写颜色，统一走 AntD `darkAlgorithm`：中性色板按
  `colorBgBase = #000000` / `colorTextBase = #FFFFFF` 派生，
  得到 `bg_layout #000000`、`bg_container #141414`、`bg_elevated #1F1F1F`
  与 AntD dark 文本 / 边框 / 填充值。
- 亮色主题走默认算法（`colorBgBase = #FFFFFF` / `colorTextBase = #000000`）。
- light/dark 切换是既有能力：T10–T14 必须保证切换后组件颜色与尺寸正确，
  并纳入参考值测试与手动冒烟。
- **AntD 视觉迁移 ≠ 明暗切换**：前者是默认色板与状态矩阵换值，后者是主题注册与
  切换机制，二者独立。

### 5. 尺寸/间距分层

| 层 | 内容 |
|:---|:---|
| **Seed** | `height_small/default/large`、`font_size_base`、`spacing_unit: int = 4`、`border_radius` |
| **Alias** | `spacing_xxs/xs/sm/md/lg/xl = unit × {1,2,3,4,6,8}`（4/8/12/16/24/32）；字号 / 行高 / 圆角家族；`padding_*` / `margin_*` 为 deprecated 别名（值不变，T12a 移除） |
| **Component** | `control_metrics` / `tag_metrics` 等：控制高度、字号、`padding_x` / `padding_y`、组件专属尺寸；按 `ComponentSize` 三档解析 |
| **过渡期主题 token** | `tag_height*`、`tabs_indicator_height` 等组件专属扁平 token，T12b–T12d 归位到组件 schema 后删除 |

**边界（D9）**：只令牌化「全局 spacing scale + T12b–T12d 清单内的组件专属尺寸 +
已迁移组件内部 padding/spacing」；**不对布局容器的显式几何值（width/height/gap）
做全量令牌化**。

### 6. 组件级覆盖 API

```python
SeedTokens(
    components={
        "Button": {"padding_x": 20, "bg": "#1677ff"},   # 颜色 + 尺寸
        "Tag": {"height": 24},                           # 仅尺寸
        "Alert": {"bg": "#e6f4ff"},                      # 仅颜色
    }
)
```

- `SeedTokens.components: Optional[Dict[str, Dict[str, Any]]] = None`；`Theme` 保存
  原始 dict 并提供只读访问器。`theme` 模块不得 import `ui`（依赖方向）。
- **校验**：`theme/manager.py` 提供 `set_component_validator(fn)`，`register()` 时
  调用；`ui/__init__.py` 导入时注册 `validate_component_overrides`（读取
  `COLOR_SCHEMAS` + `METRICS_SCHEMAS`）。未知组件 / 未知 key / 类型错误抛
  `ValueError`，错误信息列出可用项。直接构造 `Theme` 未经 manager 时，由
  resolver / metrics 首次解析兜底校验。
- **优先级**：实例参数（`color` / `preferred_height` / `padding_x` 等）>
  组件覆盖 > size 档位 / 类型默认。
- **值类型**：颜色接受 `Color` 或 `"#RRGGBB"`；尺寸接受 `int` / `float` 且 `>= 0`。
- 覆盖属于 `Theme` 的一部分，随主题切换生效；不单独缓存。

### 7. 组件状态规格映射表

lyncui 公开变体 → AntD 组件规格 → 使用的 token。**EP-only 变体必须显式定义并
文档化**，不得静默沿用 EP 公式。

| 组件 | lyncui 公开变体 | AntD 规格 | 使用 token |
|:---|:---|:---|:---|
| **Button** | `type=primary/success/warning/error/info`（实底） | solid | `X` / `X_hover` / `X_active`；disabled = `X_border` + `white` |
| | `type=default` | default | `text` / `bg_container` / `border`；hover = `primary_hover` + `primary_hover` + `bg_container`；active = `primary_active` + `primary_active` + `bg_container`；disabled = `text_disabled` / `fill_tertiary` / `border_disabled` |
| | `plain=True` | **lyncui 扩展**（AntD 无 plain） | bg `X_bg` / border `X` / text `X`；hover `X` + `white`；active `X_active` + `white`；disabled `X_bg` / `X_border` / `text_disabled` |
| | `only_text=True` | text | 透明底；默认文字 `text`、语义类型文字 `X`；hover `fill_tertiary`；active `fill_secondary`；disabled `text_disabled` |
| | link 语义（无独立参数，`only_text` + 颜色由调用方表达） | link | `colorLink` = `primary` / hover `primary_hover` / active `primary_active` |
| **Tag** | 默认（light effect） | preset tag | bg `X_bg` / border `X_border` / text `X` |
| | `light=True`（plain） | **lyncui 扩展** | bg `bg_container` / border `X_border_hover` / text `X` |
| | `dark=True` | **lyncui 扩展** | bg `X` / border `X` / text `white` |
| | 关闭钮悬停 / 按下 | **lyncui 扩展** | light/plain `X`；dark `X_hover`；按下再混 20% 黑 |
| | `color=` 自定义 | AntD 任意基色派生 | 同一算法从 `color` 派生 `X_bg` …，不再走 EP `lightN` |
| **Alert** | `success/info/warning/error` | Alert | bg `X_bg` / border `X_border` / title+icon `X`；`color=` 仅覆盖 title+icon |
| **Select** | 选中项 / 悬停项 | Select option | 选中 `primary_bg`（`controlItemBgActive`）+ text `primary`；悬停 `fill_tertiary` |
| **Menu** | 选中 / 悬停 | Menu item | 选中 `primary_bg`；悬停 `fill_tertiary`；选中文字 `primary` |
| **Tree** | 选中 / 悬停 | Tree node | 选中 `primary_bg`；悬停 `fill_tertiary` |
| **Tabs** | 激活 / 悬停 / 指示条 | Tabs item | 激活 `primary`；悬停 `primary_hover`（自定义色按 AntD 色板派生）；指示条 `primary` |
| **Pagination** | 激活 / 悬停 | Pagination item | 激活 border/text `primary`；悬停 border/text `primary`（无填充） |
| **Checkbox** | checked / hover / disabled | Checkbox | `primary`；选中悬停 `primary_hover`；禁用 `fill_tertiary` + `text_disabled` |
| **Radio** | checked / hover / disabled | Radio | `primary`；选中悬停 `primary_hover`；禁用 `fill_tertiary` + `text_disabled` |
| **Switch** | checked / hover / disabled | Switch | 开 `primary` / 悬停 `primary_hover`；关 `text_quaternary` / 悬停 `text_tertiary`；禁用 65% alpha |
| **Slider** | rail / handle / disabled | Slider | rail `fill_tertiary`；handle `primary`（静止 `bg_container`）；禁用 `fill_tertiary` / `fill` |
| **Input** | hover / focus / disabled | Input | hover border `primary_hover`；focus border `primary` + shadow `primary_border`；disabled `fill_tertiary` / `text_disabled` |
| **DatePicker** | hover / focus / selected cell | DatePicker | 同 Input；选中 `primary_bg` / `primary`；今天 `primary_border` |
| **Message** | success/info/warning/error | message | icon `X`；表面 `bg_elevated`；分隔 `border_secondary` |
| **Notification** | success/info/warning/error | notification | icon `X`；标题 `text`；表面 `bg_elevated`；边框 `border_secondary` |
| **Dialog** | primary / confirm / cancel | Modal | 表面 `bg_elevated`；蒙层 `bg_mask`；按钮走 Button 映射；confirm 用 `warning` |

> 表中 `X` 指对应语义基色（如 `primary` / `success`）；`X_bg` 等为 Map token。
> 组件 resolver 只输出状态色，状态优先级统一为 `disabled > active > hover > normal`。

### 8. 与 Ant Design v6 的对应关系（不照搬的部分）

| AntD v6 | lyncui | 说明 |
|:---|:---|:---|
| Seed / Map / Alias token 分层 | 同构 | 四层模型直接对齐 |
| `generate()` / `darkAlgorithm` | 移植为 Python | 参考值测试以 AntD 源码为准 |
| `theme.components.Button` 覆盖 | `SeedTokens(components={"Button": {...}})` | 简化：只支持扁平 key，不支持算法组合 |
| CSS 变量 / `classNames` / `styles` | **不实现** | 项目没有 CSS/DOM 层 |
| Semantic DOM | **不实现** | 同上 |
| 组件 token 的算法继承链 | **不实现** | 只保留「种子 → map → 组件默认 → 实例参数」 |

### 9. 弃用策略（0.9）

> **实施状态（2026-11-02）**：下表删除项已在 T12a–T12d 完成；`Theme` 公开属性
> 244 → 124，组件专属尺寸/间距全部移入 `ui/_metrics.py` schema。

| 删除项 | 替代 | 任务 |
|:---|:---|:---|
| `X_light3/5/7/8/9`、`X_dark2`（30 个） | `X_bg` / `X_bg_hover` / `X_border` / `X_border_hover` / `X_hover` / `X_active` | T12a |
| 无消费者的旧语义 token（`X_bg` 等逐个审计；`error_bg_active`） | 有消费者或被覆盖 API 引用的 AntD map token | T12a |
| `padding_*` / `margin_*` 旧间距别名 | `spacing_*` | T12a |
| `Theme.default_*` 系列 | `components={"Button": {...}}` | T12b |
| `Theme.tag_height*` / `tag_close_size` / `alert_padding_*` | Tag / Alert metrics schema | T12b |
| `Theme.checkbox_size*` … `tabs_tab_height*` 等控制组件 token | `components={"<组件>": {...}}` | T12c |
| `Theme.menu_item_height` … `popover_padding_*` 等其余组件 token | 各自 metrics schema | T12d |

- **不保留兼容 shim**；`overrides` 未知 key 抛 `ValueError`，
  `docs/MIGRATION_0.9.md` 提供旧 token → 新覆盖 key 对照表。
- 结构阶段（T2–T9）**视觉零变化**：继续使用 EP 语义值作为安全网（D1）；
  T10 后测试期望值一次性切换为 AntD 参考值，**不得同时保留两套期望**（D11）。

### 10. 术语澄清

- **AntD 视觉迁移**：默认种子 / map token / 状态矩阵从 EP 换成 AntD。
- **明暗切换**：主题注册表按名称切换（`theme_manager.set_theme("dark")`），
  是既有能力，不因视觉迁移改变。
- **结构阶段**（T2–T9）：建立四层结构与覆盖 API，组件视觉保持 EP 不变。
- **视觉阶段**（T10–T12）：切换 AntD 值并删除 EP 层。
- **0.8.x vs 0.9**：T1–T9 可作为 0.8.x 发布；T10–T12 是 0.9 破坏性变更，
  同步 `MIGRATION_0.9.md` 与 `CHANGELOG.md`，未发布前不改版本号。

## 被拒方案

| 方案 | 原因 |
|:---|:---|
| 保持扁平 Theme，组件继续拼 token 名 | 组件与 ramp 强耦合，无法换算法；覆盖 API 无从校验 |
| 直接引入 AntD token 对象 / CSS 变量模拟 | 项目无 CSS/DOM；会引入大量无用抽象（D5 排除） |
| 保留 EP ramp 与 AntD map 双轨 | 测试出现混合期望（D11 禁止）；消费者无法判断哪套是权威 |
| 组件内硬编码 AntD 色值 | 破坏主题切换与自定义种子；与 §6 设计令牌禁令冲突 |
| 把组件覆盖做成全局 CSS 式 class | 无 DOM 层；`classNames` / `styles` 明确不执行 |
| 先换 AntD 视觉再重构结构 | 无 parity 安全网，视觉回归与结构错误无法区分 |

## 风险与缓解

| 风险 | 触发信号 | 处置 |
|:---|:---|:---|
| AntD 算法移植不准确 | 参考值测试失败 | 以 AntD 源码 / Theme Editor 为准修算法；禁止改参考值迁就实现 |
| 视觉回归超出预期 | 手动冒烟发现大面积变化 | T10 / T11 独立提交；按组件回退，不回退结构层 |
| 主题切换后颜色/尺寸不更新 | 切 dark 后仍显示 light 值 | resolver / metrics 每次 render 读取 `theme_manager.current_theme`；补切换测试 |
| 组件 token 膨胀 | resolver 出现一次性角色 | 合并到已有语义；只保留 ≥2 消费者或组件公开状态 |
| 覆盖校验失效 | 未知 key 静默生效 | T9 注册钩子 + resolver 兜底校验；补错误路径测试 |
| 硬编码 spacing 残留 | T8 grep 发现未清零 | 按组件归属补迁移；例外需注释说明 |
| `overrides` 破坏 | 用户旧 key 抛 `ValueError` | T12a–T12d 对照表；不保留兼容 shim |
| 文档与代码再次分叉 | AGENTS / GUIDE 仍说 EP / 组件直读 Theme | T13 的 grep 验收 + review 检查 |

## 验收

- 四层模型、AntD 目标、覆盖 API、尺寸/间距边界被后续任务（T2–T14）引用且无冲突。
- 组件状态映射表覆盖 Button / Tag / Alert / Select / Menu / Tree / Tabs /
  Pagination / Checkbox / Radio / Switch / Slider / Input / DatePicker / Message /
  Notification / Dialog。
- T2–T9 保持 EP parity；T10–T12 只保留 AntD 参考期望。
- 三条门禁全绿；`MIGRATION_0.9.md` / `CHANGELOG.md` / AGENTS §6 在 T13 同步。

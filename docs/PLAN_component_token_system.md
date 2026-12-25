# ComponentToken 完善：实施计划

> 日期：2026-12-05 ｜ 关联审计：[AUDIT_token_coverage_2026-12-04.md](AUDIT_token_coverage_2026-12-04.md)
> 目标：把 `_metrics.py` / `_component_tokens.py` 从“扁平默认值 + 少量颜色 schema”升级为**完整的 ComponentToken 层**，覆盖入口收敛到 `theme.components` / `ThemeScope`。
> 修订（2026-12-05）：移出原 Phase 3 的实例级 `tokens=`（`TokenRef` / typed `Style`）；单实例差异仍用 typed 参数。

---

## 0. 目标与非目标

### 目标

1. **ComponentToken 完整**：每个组件的公开视觉值都有稳定的 token key；默认值从主题 Alias 派生；组件内部读 token，而不是到处直读 Alias。
2. **覆盖入口一致**：`theme.components`、`ThemeScope` 使用同一套 key，优先级明确。
3. **antd 可对照**：为后续 parity 提供逐组件 token 表，而不是只有示例。

### 非目标（本计划不做）

- 一次性对齐 antd 全部组件 token（单独 track）。
- 把所有几何/光学常量都 token 化。
- 实例级样式覆盖（`tokens=` / `TokenRef` / typed `Style`）：单实例差异只走 typed 参数（`color` / `size` / `variant` / `height` / `padding`）。
- 通用 CSS 风格 `style` dict。
- 运行时无 schema 的 Theme patch。

---

## 1. 现状（来自审计）

- metrics schema：58 组 / 392 key / 61 组件名；`*_metrics()` 输出与 schema 一致；1 个死 key（`notification.padding_right`）。
- 颜色 schema：只有 Button / Tag / Alert / Result。
- UI 层 317 处直读 Alias（`font_size_*` / `spacing_*` / `border_radius_*` / `height_*`）。
- 字重 98 处、边框宽度 57 处，无 token。
- 17 个公开组件名不能被 `components` 覆盖；Button / Segmented / TreeSelect / Console / Skeleton 有“组件会读、校验器拒绝 / 未按组件名取值”的不一致。
- 快照：Button 的 icon/loading gaps、Calendar 的几何、TimePanel 的 item/column/viewport 在构造期缓存。
- 测试：`test_metrics_component_overrides_all_keys.py` 覆盖 389/392 key 的 `_table` 合并层；button schema 3 个 key 跳过；不是组件读取层。

**结论：先补 ComponentToken 层，让组件真正读 token；实例级覆盖不进入本计划。**

---

## 2. 设计决策（先定这几条）

### 2.1 ComponentToken 的边界

| 类型 | 放哪 | 例子 |
|:---|:---|:---|
| 全局语义 | Alias | `text` / `border` / `spacing_*` / `font_size_*` |
| 组件专属、用户可能覆盖 | ComponentToken | `Button.bg` / `Table.header_bg` / `Card.header_font_size` |
| 派生几何 / 光学常量 | 组件内部常量 | `size/2`、图标比例、图表极角 |
| 平台/命中几何 | 组件内部 | 浮层 margin、hit slop |

判定规则：**组件专属 + 用户可能想单点覆盖 → token；跨组件共享语义 → Alias；无法语义化的几何 → 常量。**

### 2.2 派生与覆盖顺序

```
1. 显式实例参数（color / height / padding / size / variant ...）
2. theme.components[Component]
3. 组件默认（`_build(theme)` / `prepare_*`，从 Alias 派生）
4. Alias fallback（仅当该值没有 component token）
```

- **先派生、后覆盖**：默认值由 `_build(theme)` / `prepare_*` 计算；`theme.components` 是最终值 merge，不重算依赖 token。
- **显式参数永远优先**：`Button(height=36)` + `components={"Button": {"height": 40}}` → 36。
- **组件级覆盖影响该组件的全部实例**：单实例差异用 typed 参数，不提供实例 token 入口。

### 2.3 公开 token 子集

新增元数据（建议放 `_metrics.py` / `_component_tokens.py` 旁边）：

```python
@dataclass(frozen=True)
class TokenMeta:
    kind: Literal["color", "size", "font", "enum"]
    invalidates: Literal["layout", "repaint"]
    public: bool = True
    stability: Literal["stable", "experimental"] = "stable"

TOKEN_META: dict[str, dict[str, TokenMeta]] = {...}
```

- `components` 只接受 `public=True` 的 key（或先保持“schema 全接受”，逐步收紧）。
- public key 是契约；internal key 只给组件内部用。
- 新增 key 必须带 `TokenMeta` + 测试；否则校验器拒绝。

### 2.4 颜色状态

- ComponentToken 颜色 key 按状态拆（`bg` / `bg_hover` / `bg_active` / `text` / `border` ...），与现有 `ButtonColors` 一致。
- **base 色用 typed `color=`**（自动派生状态）——给“这个按钮变紫”这类单实例需求。
- **显式 `color=` 优先**：设置 `color=` 时，组件级颜色 token 覆盖不生效（与现有 `custom_color` 语义一致）。
- 组件级覆盖走 `theme.components` 的 full matrix；不发明“只写 bg 自动派生”的隐式规则。

### 2.5 响应式与失效

- 组件内部所有 `effective_xxx` 必须读 **resolved token**，不要在 `__init__` 缓存；Button / Calendar / TimePanel 的快照已修。
- token 在 layout / render 时解析；主题切换 / compact 后由缓存键（theme identity）自动重建。
- `theme.components` 变更（theme 对象替换）后重建 resolved token；组件不需要额外监听。

### 2.6 兼容与迁移原则

- **默认值不变**：新增 token 的默认值 = 当前字面量/alias 值，先做“零视觉迁移”；视觉对齐另起批次。
- **只增不删**：现有 `components` key 保持可用；新增 key additive；废弃走 deprecation。
- **不新增实例级入口**：typed params 是单实例 API；`theme.components` / `ThemeScope` 是组件级 / 子树级覆盖入口。
- **public 子集逐步收紧**：先允许 schema 全量，标 `public` 后只接受 public key；给迁移期。
- **测试基线**：每阶段跑 `ruff` / `mypy` / `pytest`，默认视觉不变用现有断言锁定。

---

## 3. 分阶段计划

### Phase 0 — 正确性收口（1–2 天）

> **状态：已完成（2026-12-05）。** 落地内容：`COMPONENT_METRICS_SCHEMAS` 多 schema 并集校验
> （Button / Segmented / TreeSelect / Console / Skeleton 的 `control_metrics()` 改为传自己的
> `component=`）；`COMPONENT_METRICS_ALIASES` / `COMPONENT_METRICS_PENDING` 让 17 个公开名字
> 给出明确父名或待补入口；`notification.padding_right` 废弃为 `group_right` 别名（无死 key）；
> Button / Calendar 面板 / TimePanel 改为逐轮读 metrics（构造期快照消除）；
> 回归用例见 [tests/theme/test_component_override_consistency.py](../tests/theme/test_component_override_consistency.py)，
> 组件覆盖名对照表见 [GUIDE_implementation_patterns.md §6.4](GUIDE_implementation_patterns.md#64-组件-token-命名与覆盖)。

| # | 任务 | 文件 | 验收 |
|:--|:---|:---|:---|
| 0.1 | 修多 schema 组件的校验/消费映射 | `_component_overrides.py` / `_metrics.py` / 组件 | Button 允许 `loading_gap`/`loading_icon_size`；Segmented/TreeSelect/Console/Skeleton 的 `control_metrics()` 传自己的 `component=`；InputNumber/RangePicker 的别名行为写清 |
| 0.2 | 17 个名字：接受或明确别名 | `COMPONENT_METRICS_SCHEMA` + 文档 | 每个名字要么能 `components` 覆盖，要么错误信息给出“应写哪个父名” |
| 0.3 | 删/实现 `notification.padding_right` | `_metrics.py` / `notification.py` | 无死 key |
| 0.4 | 修快照 | `button.py` / `_calendar_panel.py` / `_time_panel.py` | 切主题/compact/覆盖后，存活实例的几何更新 |
| 0.5 | 补回归测试 | `tests/theme/` | 上述每条至少 1 个断言 |

### Phase 1 — ComponentToken 基础 + 试点（约 1 周）

> **状态：已完成（2026-12-05）。** 落地内容：新增 `ui/_token_meta.py`（`TokenMeta` +
> `TOKEN_META`，pilot 全量登记 + `public` 标注）；`_build(theme)` 补齐 pilot 的圆角 / 字号
> 派生，`prepare_component_colors()` 派生 Input / Card / Table / Select 静态颜色
> （默认值 = 迁移前直读 Alias 的值，零视觉迁移）；`_table` 拆为
> `build_component_tokens()` + `apply_component_overrides()` 单一合并入口，并新增
> `resolve_component_tokens()` / `button_tokens()` / `input_tokens()` / `card_tokens()` /
> `table_tokens()` / `select_tokens()`；5 个试点组件改为读 component token，Table 的
> ComponentToken 按主题 identity 缓存；回归 / 覆盖 / 主题 / compact / 状态用例见
> [tests/theme/test_component_tokens_phase1.py](../tests/theme/test_component_tokens_phase1.py)
> （103 例），机制说明见
> [GUIDE_implementation_patterns.md §6.4.1](GUIDE_implementation_patterns.md#641-componenttoken-层与-pilot-公开子集phase-1)。
>
> 实际 pilot public 子集：Button 12 色 + 8 几何/字号；Input 19 色 + control/input 几何；
> Card 5 色 + 9 几何 / 2 字号；Table 13 色 + 9 几何 / 3 字号；Select 23 色 + 17 几何 / 2 字号。
> Button / Tag / Alert / Result 的状态矩阵颜色仍由专用 resolver 解析（variant / state 维度）。

**试点组件**：Button、Input、Table、Card、Select。

| # | 任务 | 说明 |
|:--|:---|:---|
| 1.1 | 定义 pilot 的 public token 子集 | 颜色 + 尺寸/字号/圆角；标 `TokenMeta` |
| 1.2 | 扩展 `_build(theme)` 的派生 | 默认值从 `theme.spacing_*` / `font_size_*` / `border_radius_*` / `surface_colors` 派生；颜色/字体等不在 `_build` 的值再加 `prepare_*` 计算，**避免两套默认值** |
| 1.3 | 组件改为读 component token | 字面/直读 Alias 的地方换成 token；保留 Alias fallback |
| 1.4 | `theme.components` 覆盖走“先派生、后覆盖” | 把 `_table` 拆成 `build_component_tokens()` + `apply_component_overrides()`，避免重复 merge |
| 1.5 | 测试：每个 public token 可覆盖 | 覆盖 → 几何/颜色变化；未知 key 报错 |
| 1.6 | 测试：主题切换 / compact / 状态 | light↔dark、compact、hover/active/disabled |

**验收**：pilot 声明的 **public token 子集** 100% 有 token、可被 `components` 覆盖、无直读 Alias（除共享语义）；机制跑通。**不是组件全部视觉值**——全量在 Phase 2 补齐。

### Phase 2 — 高价值组件覆盖（2–3 周）

> **状态：已完成（2026-12-05）。** 落地内容：
> `Theme` 新增 `line_width` / `line_width_bold` / `font_weight_normal` / `medium` /
> `strong` / `bold`，组件内 1 / 2 / 400 / 600 / 700 字面量已清零（光学常量 1.2 / 0.5
> 与文档示例除外）；新增 16 个组件的静态颜色 schema（Menu / Tabs / Modal / Drawer /
> Message / Notification / Steps / Timeline / Pagination / Tree / Upload / Transfer /
> Chart / Image / PreviewGroup / Fullscreen），Table 扩展字号 / 圆角 / 行高 key；
> Form / FormItem / FormList / Image / PreviewGroup / Fullscreen 补组件级 metrics
> schema（移出 `COMPONENT_METRICS_PENDING`）；`resolve_component_tokens()` 按
> `(theme identity, component, size)` 缓存；逐组件 token 表与覆盖示例见
> [GUIDE_implementation_patterns.md §6.4.2](GUIDE_implementation_patterns.md#642-phase-2高价值组件-token-与公开子集)，
> 回归矩阵见 [tests/theme/test_component_tokens_phase2.py](../tests/theme/test_component_tokens_phase2.py)
> （238 例，含 3 例无颜色 token 的组件跳过颜色覆盖）。任务 2.5 的
> 「key / 类型 / 默认来源 / public」以 §6.4.2 表格为准。

| # | 任务 | 范围 |
|:--|:---|:---|
| 2.1 | 扩颜色 schema | Card / Input / Table / Menu / Tabs / Modal / Drawer / Message / Notification / Steps / Timeline / Pagination / Tree / Upload / Transfer |
| 2.2 | 补全局 token | `line_width` / `line_width_bold` / `font_weight_strong`；替换 1/2/600 字面量 |
| 2.3 | 迁移高频直读 Alias | Message / Notification / Steps / Timeline / Menu / Table / Card / Chart 的字号/圆角/间距 → schema key + 派生默认 |
| 2.4 | 补 missing schema | Form / FormItem / FormList、Image / PreviewGroup、Fullscreen |
| 2.5 | 公开 token 文档 | 每组件一张表：key / 类型 / 默认来源 / 状态 / public |
| 2.6 | 测试矩阵 | token × 组件 × 主题 × size × 状态 |

**验收**：高价值组件不再有“布局有 key、颜色/字号无 key”的明显缺口；`components` 覆盖可用；无新增死 key。

### Phase 3 — 全量铺开与治理（3–5 周）

> **状态：已完成（2026-12-05）。** 落地内容：`TOKEN_META` 全组件覆盖（显式登记 +
> `_fill_missing_meta()` 自动补缺），`COMPONENT_METRICS_PENDING` 清空
> （`Svg` / `Spin` / `SimpleLoading` / `DotLoading` / `ModalMask` 补真实 schema）；
> 26 个剩余组件补齐颜色 / 尺寸 / 字号 token 并改为读 `resolve_component_tokens()`
> （form 状态控件 / display / navigation / feedback / layout）；新增
> `resolve_style_color()` 让 Table `cell_style` / `row_classes` /
> `RowSeriesNumber.style` 接受语义色名；新增
> `tests/theme/antd_component_token_map.py`（21 组件 / 183 token，锁 antd 6.6.8）
> 与 `test_antd_component_token_map.py`（覆盖率 70%，下限 60%）；直读 Alias
> 预算棘轮；文档见 GUIDE §6.4.3 / §6.4.4、AGENTS §6、README、CHANGELOG、
> [MIGRATION_0.21.md](MIGRATION_0.21.md)；回归见
> [tests/theme/test_component_tokens_phase3.py](../tests/theme/test_component_tokens_phase3.py)
> （621 例）。视觉回归以 headless 组件级矩阵 + 真实后端清单承载（3.5 见下）；
> 另做过一次性新旧树绘制调用差分（22 组件 × light/dark/compact，0 差异），
> 确认默认视觉零迁移。

| # | 任务 | 说明 |
|:--|:---|:---|
| 3.1 | 剩余组件迁移 | 按域（display / form / navigation / feedback）分批 |
| 3.2 | raw style 统一 | Table `cell_style`/`row_classes`/`row_series`、Descriptions style：至少接受语义色名；或文档标注 raw-only |
| 3.3 | antd parity | 锁定版本；逐组件 token 映射；N/A / 派生 / 缺失分类 |
| 3.4 | 文档/迁移 | AGENTS、GUIDE、README、MIGRATION |
| 3.5 | 视觉回归 | 真实后端截图；light/dark/compact |
| 3.6 | 质量门禁 | ruff 0 / mypy 0 / pytest 全绿 |

> **3.5 说明**：`--windows-gui` / `LYNCUI_REAL_WINDOW_TESTS=1` 真实后端截图
> 依赖 Windows 图形会话，本批只完成 headless 视觉矩阵（组件 × 主题 × size ×
> 状态，见 Phase 3 测试）；真实后端截图与人工验收按
> [MANUAL_VERIFICATION_WINDOWS.md](MANUAL_VERIFICATION_WINDOWS.md) 清单执行，
> 作为 Phase 3 收尾的独立验证步骤。

---

## 4. 试点 token 清单（示例）

### Button

- 颜色：现有 `ButtonColors` 12 key（`bg` / `bg_hover` / `bg_active` / `bg_disabled` / `border*` / `text*`）。
- 尺寸：`height` / `font_size` / `padding_x` / `padding_y` / `icon_gap` / `loading_gap` / `loading_icon_size`。
- 新增（Phase 2）：`font_weight` / `default_shadow` / `primary_shadow` / `danger_shadow` / `only_icon_size`。
- 派生：`bg = theme.bg_container`、`text = theme.text`、`border = theme.border`、`padding_x = control_metrics(...)["padding_x"]`。

### Table

- 现有 27 key（`cell_padding_x` / `header_padding_x` / `row_height` / `header_height` / ...）。
- 新增：`cell_padding_block` / `cell_font_size` / `header_bg` / `header_color` / `row_hover_bg` / `row_selected_bg` / `border_color` / `header_border_radius`。
- 派生：`cell_font_size = theme.font_size_base`、`header_bg = theme.fill_alter`、`row_hover_bg = theme.fill_tertiary`、`row_selected_bg = surface_colors(theme).bg`。

### Card

- 现有 9 key（`padding` / `header_padding` / `header_gap` / `content_gap` / `actions_gap` / `actions_padding` / `loading_size` / `preferred_width` / `preferred_height`）。
- 新增：`header_bg` / `header_font_size` / `header_height` / `actions_bg` / `actions_icon_size` / `border_color` / `border_radius`。
- 派生：`header_font_size = theme.font_size_lg`、`padding = theme.spacing_md`、`border_color = theme.border_secondary`。

### Input

- 现有 control 7（`height` / `font_size` / `padding_x` / `padding_y` / `icon_gap` / `addon_pad_x` / `resize_handle_size`）。
- 新增：`border_radius` / `active_shadow` / `hover_border_color` / `focus_border_color` / `disabled_bg` / `disabled_text` / `placeholder_color`。
- 派生：`border_radius = theme.border_radius`、`hover_border_color = surface_colors(theme).border_hover`、`focus_border_color = theme.primary`。

### Select

- 现有 14 key（`height` / `font_size` / `padding_x` / `padding_y` / `item_height` / `option_padding_x` / ...）。
- 新增：`option_selected_bg` / `option_selected_color` / `option_selected_font_weight` / `option_active_bg` / `selector_bg` / `placeholder_color`。
- 派生：`option_selected_bg = surface_colors(theme).bg`、`option_selected_color = theme.primary`、`option_active_bg = theme.fill_tertiary`。

---

## 5. API 草图

```python
# 1) 常用语义：typed params（首选）
Button("提交", type="primary", color="#722ed1", height=36)

# 2) 子树：ThemeScope（一页/一区）
ThemeScope(theme=brand, child=lambda: Page())

# 3) 全局：theme.components
SeedTokens(components={"Button": {"padding_x": 20, "height": 40}})
```

```python
# token 解析（内部）——先派生、后覆盖，避免重复 merge
def resolve_component_tokens(component: str, size: ComponentSize, *, theme=None) -> Mapping[str, Any]:
    theme = theme or theme_manager.current_theme
    base = build_component_tokens(component, size, theme=theme)       # 纯默认/派生
    merged = apply_component_overrides(base, component, theme=theme)  # theme.components
    return MappingProxyType(merged)
```

---

## 6. 测试矩阵

| 维度 | 用例 |
|:---|:---|
| 覆盖 | 每个 public token：覆盖 → 几何/颜色/状态变化 |
| 优先级 | 显式参数 > theme components > 默认 |
| 主题 | light ↔ dark ↔ light；自定义 seeds；compact |
| 状态 | normal / hover / active / disabled / focus |
| 失效 | layout key → 重排；color key → 重绘；混合 → 重排 |
| 错误 | 未知 key / 类型错误 / 非 public key |
| 快照 | 存活实例在主题/compact/覆盖后更新 |
| 动态探针 | 记录 `_table`/resolver 的实际读取，找半死 key |

---

## 7. 风险与开放问题

### 风险

1. **API 面膨胀**：61 组件 × N token；必须 curated public subset + 稳定性标注。
2. **双入口冲突**：typed params vs `theme.components`；优先级必须写死并测试。
3. **状态矩阵**：组件级只改单状态会造成视觉不一致；用 `color=` 或 full matrix。
4. **性能**：token 按 `(theme identity, component, size)` 缓存；主题切换 / ThemeScope 交替读取不得重复合并。
5. **快照**：构造期缓存的组件必须先修，否则覆盖值改了不生效。
6. **公共契约**：token key 一旦公开就难改；internal/public 分离 + 版本策略。

### 开放问题（需要拍板）

1. 颜色覆盖值允许 raw `Color` 还是只允许语义名？（建议都允许，语义名优先）
2. public token 子集怎么定？（建议按“用户可能单点覆盖”筛选，先 pilot）
3. 缺失组件级 schema 的名字（`Svg` / `SimpleLoading` / `DotLoading` / `ModalMask`）是否值得单独建 schema，还是永久走别名 / 实例参数？
4. antd 版本锁 6.6.8 还是 6.7.2？（建议 6.6.8，和参考数据一致；或更新 GUIDE）

---

## 7.1 工作量粗估

| 阶段 | 粗估 | 说明 |
|:---|:---|:---|
| Phase 0 | 1–2 天 | validator / 快照 / 死 key / 测试（已完成） |
| Phase 1 | 约 1 周 | 5 个 pilot 组件 + 派生 + 覆盖测试（已完成） |
| Phase 2 | 2–3 周 | 15 个高价值组件的颜色/字号/间距 + 全局 token（已完成） |
| Phase 3 | 3–5 周 | 剩余组件、raw style、antd parity、文档、视觉回归 |

> 1–2 名工程师、按现有测试基线估算；不含真实后端截图与 antd parity 的逐 token 对齐。

---

## 8. 推荐决策（TL;DR）

1. **Phase 0–3 已完成**：validator / 快照 / 死 key，全组件 ComponentToken 覆盖、
   覆盖与缓存、raw style 语义色、antd parity 基线均已跑通。
2. **typed params 仍是主 API**：`color` / `size` / `variant` / `height` / `padding` 不退休。
3. **不做实例级 `tokens=`**：单实例差异用 typed params；组件级用 `theme.components`，子树用 `ThemeScope`。
4. **优先级写死**：显式参数 > `theme.components` > 派生默认。
5. **public subset + 稳定性标注**：不要把所有 schema key 都变成永久契约。
6. **antd parity 单独 track**：已锁 6.6.8 并建立逐组件映射；后续按 parity 表补
   `missing` / `partial`（阴影 / status / 分档 padding 等），不阻塞 ComponentToken 基础。
7. **下一步**：真实后端视觉回归（3.5 独立验收）+ antd parity gap 收敛（单独 track）。

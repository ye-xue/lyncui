# 主题令牌契约（src/tiny_gui/theme）

> 上级契约：[根 AGENTS.md](../../../AGENTS.md) §6（通用底线与路由）。本文件承接主题令牌细则；本目录内以 ADR 0006（令牌架构）> 本文（令牌契约）> GUIDE_design（视觉细则）为准，与代码不一致时以代码为准并记录差异。
> 适用：`theme/`（`manager.py` / `theme.py` / `palette.py`）以及所有读取 token 的组件代码。

## 1. 四层模型（ADR 0006）

```
SeedTokens  →  Map  →  Alias  →  Component
（种子）      （派生）  （语义）   （组件级）
```

| 层 | 谁可读 | 说明 |
|:---|:---|:---|
| SeedTokens | 只有 theme 内部 | 种子色 / 圆角 / 字阶基数 |
| Map | **可覆盖，不可读** | 派生调色板；组件**禁止**拼 Map token 名 |
| Alias | ✅ 组件读 | 语义色：`bg_container` / `text_secondary` / `border` … |
| Component | ✅ 组件读 | 组件级 token，经 `resolve_component_tokens()` |

## 2. 消费纪律（组件侧）

- 颜色：走 resolver —— `button_colors` / `tag_colors` / `alert_colors`；**禁止**直接拼 Map token 名字符串。
- 尺寸 / 间距：走 `ui/_metrics.py`；compact 尺寸只读 `theme.*` / `_metrics.py`。
- **禁止硬编码**颜色 / 字号 / 行高 / 间距 / 圆角。
- 语义色命名固定：`X` / `X_bg` / `X_bg_hover` / `X_border` / `X_border_hover` / `X_hover` / `X_active` / `X_text*`。
- 自定义 `color=` 用 `make_variants(...)` 派生整套状态色，**不要**逐个手写 hover / active。
- `disabled` **只禁交互，不覆盖语义色**——不得把主色灰化到不可辨识。

## 3. ComponentToken

- 组件统一经 `resolve_component_tokens()` 读取，**不要**自建 dict 缓存 token。
- `TOKEN_META` 必须覆盖每一个 schema key；**新增 key 必须补测试**（见 `tests/theme/test_component_token_parity.py`）。
- raw style 颜色（内联样式传色）走 `resolve_style_color()`，绕过 schema 但保持语义。
- antd parity 版本锁定，改动需同步 parity 基线。

## 4. 覆盖与切换

- 组装链：`SeedTokens` → `Theme(seeds)` → `theme_manager.register`。
- token 级覆盖用 `overrides`；**未知 key 必须抛 `ValueError`**（静默忽略 = 拼写错误永不被发现）。
- 切换主题**一律** `set_theme(注册名)`；**禁止**手工替换 `current_theme` 对象。
- **优先级**：实例参数 > 组件覆盖 > `size` 档位 / schema 默认 > Alias 默认。
- 尺寸取值必须 `int` / `float`（非 `bool`、有限、≥ 0）。

## 5. 动态读取（最易踩坑）

- **render / layout 时动态读** `current_theme`。
- **禁止**在以下位置缓存主题值：
  - 类属性（`some_color = ...`）
  - 模块常量
  - `__init__` 默认参数（`def __init__(self, color=current_theme.x)`）
- `effective_xxx` 的默认参数一律 `Optional = None`——默认值在调用时解析，不在定义时快照。
- 否则主题切换后组件不更新，且极难定位。

## 6. 实例颜色与子树主题

- 实例颜色支持 `ColorLike`（`Color` / hex / rgb / 元组），经 `color_attr` / `coerce_color` 归一化为 `Color`；**非法值赋值即 `ValueError`**。
- `effective_xxx` 颜色 property **恒返回 `Color`**，不返回 `Optional`。
- `ThemeScope` **只影响子树**；组件仍读 `theme_manager.current_theme`（由作用域解析），**禁止**在组件内快照主题。

> 令牌架构决策见 [ADR 0006](../../../docs/adr/0006-theme-token-layers.md) · 视觉细则见 [docs/GUIDE_design.md](../../../docs/GUIDE_design.md) §2/§3 · 实现模式见 [docs/GUIDE_implementation_patterns.md](../../../docs/GUIDE_implementation_patterns.md) §6。

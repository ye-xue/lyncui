"""
主题类 - 从种子值自动生成 AntD map token + Alias token，扁平属性。

参考 Ant Design v6：默认种子、`generate` 色板与 `darkAlgorithm` 由
``palette.py`` 移植；Theme 持有 Map（``X_bg`` / ``X_hover`` …）与
Alias（中性语义 / 字号 / 圆角 / spacing / 阴影）两类属性。

消费规则（ADR 0006）：组件只读 Alias + Component token；Map 仅供
``ui/_component_tokens.py`` / ``ui/_metrics.py`` 解析与覆盖 API 使用。
"""

from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Dict, Mapping, Optional

from ..core import Color, Curve, curve_from_css
from .palette import alpha, generate_neutral_palette, generate_palette, mix

_GENERIC_FONT_FAMILIES = {
    "sans-serif",
    "serif",
    "monospace",
    "cursive",
    "fantasy",
    "ui-sans-serif",
    "ui-serif",
    "ui-monospace",
}
_SYSTEM_FONT_ALIASES = {"-apple-system", "blinkmacsystemfont", "system-ui"}


def resolve_primary_font_family(font_family: str) -> str:
    """把 ``font_family`` 种子解析为原生渲染可用的主字体族。

    - 单一族名：原样返回；
    - CSS 栈：按顺序取第一个具体族名（忽略通用关键字）；
    - 系统 UI 别名（-apple-system / BlinkMacSystemFont / system-ui）：
      沿用 Windows 中文默认 ``Microsoft YaHei``，保持历史渲染基线。
    """
    raw = (font_family or "").strip()
    if not raw:
        return "Microsoft YaHei"
    for part in raw.split(","):
        name = part.strip().strip("'\"")
        if not name:
            continue
        lower = name.lower()
        if lower in _SYSTEM_FONT_ALIASES:
            return "Microsoft YaHei"
        if lower in _GENERIC_FONT_FAMILIES:
            continue
        return name
    return "Microsoft YaHei"


@dataclass
class SeedTokens:
    """种子值：用户配置入口

    overrides 为派生后的最终覆盖（可选）：key 为派生 token 名，
    value 为普通值 / Color 实例 / "#RRGGBB" 十六进制字符串（自动转 Color）。
    用于表达种子表达不了的定制，如 overrides={"font_size_sm": 13}。

    **语义（方案 B：最终覆盖，不重算派生 token）**：overrides 在 ``_derive()``
    完成后逐 token 赋值。覆盖种子级 token（如 ``primary``）**不会**连带重算
    ``primary_bg`` / ``primary_hover`` 等派生 token；需要一致的一组
    token 时必须显式全部覆盖，或改用种子（``color_primary``）让派生链重算。
    """

    name: str = "light"
    is_dark: bool = False

    # 颜色种子（5 个，默认值对齐 Ant Design v6）
    color_primary: str = "#1677ff"
    color_success: str = "#52c41a"
    color_warning: str = "#faad14"
    color_error: str = "#ff4d4f"
    color_info: str = "#1677ff"
    # 预设色板种子（antd ``defaultPresetColors.yellow`` = #FADB14）：
    # Rate 星色 ``starColor: token.yellow6`` 的唯一来源。
    color_yellow: str = "#FADB14"

    # 中性色种子
    color_bg_base: str = "#FFFFFF"
    color_text_base: str = "#000000"

    # 尺寸种子
    border_radius: int = 6
    font_size_base: int = 14
    spacing_unit: int = 4
    font_family: str = (
        "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, "
        "'Helvetica Neue', Arial, 'Noto Sans', sans-serif"
    )
    height_small: int = 24
    height_default: int = 32
    height_large: int = 40

    # 紧凑主题（AntD compactAlgorithm 等价）：字号 10/12/14/16、三档高度 21/28/35
    compact: bool = False

    # 全局动效开关（对应 antd ``theme.token.motion``，None = 跟随系统 / 环境变量）：
    # False 关闭过渡 / 入场 / 离场与装饰循环（reduced 档位），True 强制全量动效。
    motion: Optional[bool] = None

    # 派生后的最终覆盖（key 为派生 token 名，未知 token 抛 ValueError）
    overrides: Optional[Dict[str, Any]] = None

    # 组件级覆盖：组件名 → {颜色 / 尺寸 token: 值}
    # 校验由 theme_manager 注册的 validator（ui 层）或 resolver 兜底完成。
    components: Optional[Dict[str, Dict[str, Any]]] = None

    def __post_init__(self):
        # 暗色主题未显式给出中性基色时，沿用 AntD darkAlgorithm 默认基色
        # （#000000 / #FFFFFF）；否则会得到"白色底 + 深色 primary"的混合色板。
        if not self.is_dark:
            return
        if self.color_bg_base.strip().upper() == "#FFFFFF":
            self.color_bg_base = "#000000"
        if self.color_text_base.strip().upper() == "#000000":
            self.color_text_base = "#FFFFFF"


class Theme:
    """主题：从 seeds 生成 AntD map token + Alias token，扁平属性。"""

    # === 语义 map token（_derive 赋值；注解供 mypy 与 IDE）===
    primary: Color
    primary_bg: Color
    primary_bg_hover: Color
    primary_border: Color
    primary_border_hover: Color
    primary_hover: Color
    primary_active: Color
    primary_text_hover: Color
    primary_text: Color
    primary_text_active: Color

    success: Color
    success_bg: Color
    success_bg_hover: Color
    success_border: Color
    success_border_hover: Color
    success_hover: Color
    success_active: Color
    success_text_hover: Color
    success_text: Color
    success_text_active: Color

    warning: Color
    warning_bg: Color
    warning_bg_hover: Color
    warning_border: Color
    warning_border_hover: Color
    warning_hover: Color
    warning_active: Color
    warning_text_hover: Color
    warning_text: Color
    warning_text_active: Color

    info: Color
    info_bg: Color
    info_bg_hover: Color
    info_border: Color
    info_border_hover: Color
    info_hover: Color
    info_active: Color
    info_text_hover: Color
    info_text: Color
    info_text_active: Color

    error: Color
    error_bg: Color
    error_bg_hover: Color
    error_border: Color
    error_border_hover: Color
    error_hover: Color
    error_active: Color
    error_text_hover: Color
    error_text: Color
    error_text_active: Color

    # 预设色板（antd ``defaultPresetColors``）：当前只暴露 Rate 需要的 yellow
    yellow: Color
    yellow_hover: Color
    yellow_active: Color
    yellow_bg: Color

    def __init__(self, seeds: SeedTokens):
        self.name = seeds.name
        self.is_dark = seeds.is_dark
        self.compact = seeds.compact
        self._seeds = seeds
        self._components: Dict[str, Dict[str, Any]] = seeds.components or {}
        self._derive()
        self._apply_overrides(seeds.overrides)

    @property
    def components(self) -> Mapping[str, Mapping[str, Any]]:
        """组件级覆盖的只读视图（原始 dict 由 SeedTokens 提供）。"""
        return MappingProxyType(self._components)

    def _apply_overrides(self, overrides: Optional[Dict[str, Any]]):
        """在全部派生完成后应用 token 级覆盖，保证覆盖值最终生效。

        key 必须是派生 token 名（防拼写错误静默失败）；
        "#RRGGBB" 字符串自动转为 Color，其余值原样赋给 token。

        注意：这是**最终覆盖**，不会反向重算其他派生 token（例如覆盖
        ``primary`` 不影响 ``primary_bg``）。需要整组一致时请同时覆盖
        相关 token，或通过种子（``color_primary``）触发完整派生。
        """
        if not overrides:
            return
        known_tokens = {k for k in vars(self) if not k.startswith("_")}
        for key, value in overrides.items():
            if key == "compact":
                raise ValueError("Theme token 'compact' 不允许通过 overrides 修改（请设置 SeedTokens(compact=True)）")
            if key.startswith("_") or key not in known_tokens:
                raise ValueError(
                    f"Unknown theme token '{key}' in overrides. "
                    f"Available tokens: {sorted(known_tokens)}"
                )
            if isinstance(value, str) and value.startswith("#"):
                value = Color.from_hex(value)
            setattr(self, key, value)

    def _assign_semantic(self, prefix: str, palette, *, hover_index: int = 4) -> None:
        """赋值同构 AntD map token 组（success / warning / info 共用布局）。"""
        setattr(self, f"{prefix}_bg", palette[1])
        setattr(self, f"{prefix}_bg_hover", palette[2])
        setattr(self, f"{prefix}_border", palette[3])
        setattr(self, f"{prefix}_border_hover", palette[4])
        setattr(self, f"{prefix}_hover", palette[hover_index])
        setattr(self, prefix, palette[6])
        setattr(self, f"{prefix}_active", palette[7])
        setattr(self, f"{prefix}_text_hover", palette[8])
        setattr(self, f"{prefix}_text", palette[9])
        setattr(self, f"{prefix}_text_active", palette[10])

    def _derive(self):
        seeds = self._seeds

        # === 颜色色板生成（AntD generate / darkAlgorithm）===
        primary = generate_palette(seeds.color_primary, is_dark=seeds.is_dark)
        success = generate_palette(seeds.color_success, is_dark=seeds.is_dark)
        warning = generate_palette(seeds.color_warning, is_dark=seeds.is_dark)
        error = generate_palette(seeds.color_error, is_dark=seeds.is_dark)
        info = generate_palette(seeds.color_info, is_dark=seeds.is_dark)
        # 预设色板 yellow：antd ``defaultPresetColors.yellow``（Rate starColor）
        yellow = generate_palette(seeds.color_yellow, is_dark=seeds.is_dark)
        neutral = generate_neutral_palette(
            seeds.color_bg_base,
            seeds.color_text_base,
            is_dark=seeds.is_dark,
        )

        # === Primary 系列（AntD colorPrimary* map tokens）===
        self.primary_bg = primary[1]
        self.primary_bg_hover = primary[2]
        self.primary_border = primary[3]
        self.primary_border_hover = primary[4]
        self.primary_hover = primary[5]
        self.primary = primary[6]
        self.primary_active = primary[7]
        self.primary_text_hover = primary[8]
        self.primary_text = primary[9]
        self.primary_text_active = primary[10]
        if seeds.is_dark:
            # AntD darkAlgorithm：选中面使用 primaryBorder 系列
            self.primary_bg = self.primary_border
            self.primary_bg_hover = self.primary_border_hover

        # === Success / Warning / Info 系列（同构 token 布局）===
        self._assign_semantic("success", success)
        self._assign_semantic("warning", warning)
        self._assign_semantic("info", info)

        # === Error 系列（hover 使用 palette[5]，与 AntD colorErrorHover 一致）===
        self._assign_semantic("error", error, hover_index=5)

        # === 预设色板（antd defaultPresetColors；Rate starColor = yellow6）===
        # 与 primary / success / warning 同构：``yellow`` 即色板 6 档（基色）。
        self.yellow = yellow[6]
        self.yellow_hover = yellow[5]
        self.yellow_active = yellow[7]
        self.yellow_bg = yellow[1]

        # === 中性色（AntD generateNeutralColorPalettes）===
        self.text = neutral["text"]
        self.text_secondary = neutral["text_secondary"]
        self.text_tertiary = neutral["text_tertiary"]
        self.text_quaternary = neutral["text_quaternary"]
        self.text_placeholder = neutral["text_quaternary"]
        # antd 的 colorTextPlaceholder 语义独立（默认值与 colorTextQuaternary 相同）
        self.text_disabled = neutral["text_quaternary"]

        self.fill = neutral["fill"]
        self.fill_secondary = neutral["fill_secondary"]
        self.fill_tertiary = neutral["fill_tertiary"]
        self.fill_quaternary = neutral["fill_quaternary"]

        self.bg_layout = neutral["bg_layout"]
        self.bg_container = neutral["bg_container"]
        self.bg_elevated = neutral["bg_elevated"]
        self.bg_spotlight = neutral["bg_spotlight"]
        self.bg_mask = alpha("#000000", 0.45)
        # 代码/终端表面（Console、代码块等消费）：两个主题下均为深色表面
        # 亮色主题 = 背景基色混入 88% 文字色（≈ #1F1F1F）；
        # 暗色主题 = 背景基色再压暗（比页面底色更深一档）
        if seeds.is_dark:
            self.bg_code = mix(seeds.color_bg_base, "#000000", 0.4)
        else:
            self.bg_code = mix(seeds.color_bg_base, seeds.color_text_base, 0.88)

        self.border = neutral["border"]
        self.border_secondary = neutral["border_secondary"]
        self.border_disabled = neutral["border_disabled"]

        self.white = Color.from_hex("#FFFFFF")
        self.black = Color.from_hex("#000000")
        # AntD colorTextLightSolid：实心暗色表面（tooltip / 终端 / 代码块）上的文字色
        self.text_light_solid = self.white

        # 文本/区间选区强调色：半透明 primary，兼容亮/暗两套底色的文字可读性
        self.text_selection_bg = self.primary.with_alpha(60)

        # === 非颜色 token ===
        self.border_radius = seeds.border_radius
        self.border_radius_sm = max(1, seeds.border_radius - 2)
        self.border_radius_xs = max(0, seeds.border_radius - 4)
        self.border_radius_full = 9999

        self.font_family = seeds.font_family
        # === 字重 / 描边宽度（对齐 antd fontWeightStrong / lineWidth / lineWidthBold）===
        # 全局排版与描边 token：组件不再写字面量 400 / 600 / 700 / 1 / 2。
        self.font_weight_normal = 400
        self.font_weight_medium = 500
        self.font_weight_strong = 600
        self.font_weight_bold = 700
        self.line_width = 1
        self.line_width_bold = 2
        if seeds.compact:
            # AntD compactAlgorithm：以默认 fontSizeSM 作为新基准字号
            compact_base = seeds.font_size_base - 2
            self.font_size_base = compact_base
            self.font_size_sm = compact_base - 2
            self.font_size_xs = max(10, compact_base - 4)
            self.font_size_lg = compact_base + 2
            self.font_size_xl = compact_base + 4
            self.font_size_xxl = self.font_size_xl + 6
            # 行高 = 字号 + 8（对齐 compact 字号阶梯）
            self.line_height_sm = self.font_size_sm + 8
            self.line_height_base = self.font_size_base + 8
            self.line_height_lg = self.font_size_lg + 8
            self.line_height_xl = self.font_size_xl + 8
            self.line_height_xxl = self.font_size_xxl + 8
            # controlHeight - 4；小/大档按 0.75x / 1.25x 派生
            compact_height = seeds.height_default - 4
            self.height_default = compact_height
            self.height_small = int(round(compact_height * 0.75))
            self.height_large = int(round(compact_height * 1.25))
        else:
            self.font_size_base = seeds.font_size_base
            self.font_size_sm = seeds.font_size_base - 2
            self.font_size_xs = seeds.font_size_base - 4
            self.font_size_lg = seeds.font_size_base + 2
            self.font_size_xl = seeds.font_size_base + 4
            # 大数字 / 大标题（Statistic 值、Result 标题）：xl + 6（默认 24）
            self.font_size_xxl = self.font_size_xl + 6

            # 行高令牌（与 font_size_* 配对；比例对齐 antd lineHeight / lineHeightSM / lineHeightLG）
            # 默认值（base=14）：sm 20 / base 22 / lg 24 / xl 26 / xxl 32
            self.line_height_sm = round(self.font_size_sm * 1.67)
            self.line_height_base = round(self.font_size_base * 1.57)
            self.line_height_lg = round(self.font_size_lg * 1.5)
            self.line_height_xl = round(self.font_size_xl * 1.44)
            self.line_height_xxl = round(self.font_size_xxl * 1.33)

            self.height_small = seeds.height_small
            self.height_default = seeds.height_default
            self.height_large = seeds.height_large

        # === 阴影（从 bg/text 基色派生，可直接被组件消费）===
        self.shadow_light_color = alpha(seeds.color_text_base, 0.12)
        self.shadow_medium_color = alpha(seeds.color_text_base, 0.16)
        self.shadow_heavy_color = alpha(seeds.color_text_base, 0.20)
        self.shadow_light_offset_y = 2
        self.shadow_medium_offset_y = 4
        self.shadow_heavy_offset_y = 8
        self.shadow_light_blur = 4
        self.shadow_medium_blur = 8
        self.shadow_heavy_blur = 16
        # 浮层次级阴影（antd boxShadowSecondary 的单层近似）
        self.shadow_secondary_color = alpha(seeds.color_text_base, 0.10)
        self.shadow_secondary_offset_y = 6
        self.shadow_secondary_blur = 16

        # === 间距 token（全局 spacing scale；组件专属间距走 ui/_metrics.py）===
        self.spacing_xxs = seeds.spacing_unit
        self.spacing_xs = seeds.spacing_unit * 2
        self.spacing_sm = seeds.spacing_unit * 3
        self.spacing_md = seeds.spacing_unit * 4
        self.spacing_lg = seeds.spacing_unit * 6
        self.spacing_xl = seeds.spacing_unit * 8

        self.control_padding_horizontal = 12
        self.control_padding_horizontal_sm = 8
        self.control_padding_horizontal_lg = 16
        self.control_padding_vertical = 4

        # === 不透明度 Alias（antd ``theme/util/alias.js``）===
        # ``opacityLoading: 0.65``：Button loading 整体 / Switch disabled+loading 共用。
        self.opacity_loading = 0.65

        # 组件专属尺寸/间距已全部归位 ui/_metrics.py（T12c–T12d）

        # === 修正 radius 派生（对齐 antd 默认：base 6 → sm 4 / xs 2 / lg 8 / xl 16）===
        # lg/xl 随种子平移而非硬编码，避免自定义 border_radius 时大小档倒挂
        self.border_radius_lg = seeds.border_radius + 2
        self.border_radius_xl = seeds.border_radius + 10

        # === 色板缓存（供 Chart 动态派生默认色）===
        self._primary_palette = primary
        self._success_palette = success
        self._warning_palette = warning
        self._error_palette = error
        self._info_palette = info

        # === 动画（时长单位：秒，与 AnimationController 一致）===
        # 消费入口：``ui/motion.py`` 的 motion_duration()/motion_curve()（动态读取，
        # 不在构造器快照；动效策略关闭时返回 0 秒直接跳变终值）。
        self.duration_fast = 0.1
        self.duration_base = 0.2
        self.duration_slow = 0.3
        self.duration_slower = 0.4
        # easing_* 为 CSS 声明（可被 overrides 覆盖）；曲线实例经
        # ``easing_*_curve`` 属性由 core.curve_from_css 转换（带缓存）。
        # antd ``motionEaseInOut``：默认过渡曲线（GUIDE_design §2.5）。
        self.easing_default = "cubic-bezier(0.645, 0.045, 0.355, 1)"
        self.easing_enter = "cubic-bezier(0, 0, 0.2, 1)"
        self.easing_leave = "cubic-bezier(0.4, 0, 1, 1)"
        # 全局动效开关（None = 跟随系统；False = reduced 档位；True = 强制全量）
        self.motion = seeds.motion

        # === 断点（静态）===
        self.breakpoint_xs = 0
        self.breakpoint_sm = 768
        self.breakpoint_md = 992
        self.breakpoint_lg = 1200
        self.breakpoint_xl = 1920

    # === 色板属性（供 Chart 等动态派生默认色）===
    @property
    def primary_palette(self):
        """Primary 色板（索引 1-10）"""
        return self._primary_palette

    @property
    def easing_default_curve(self) -> Curve:
        """``easing_default`` 的 Curve 实例（CSS 声明 → CubicBezierCurve）。"""
        return curve_from_css(self.easing_default)

    @property
    def easing_enter_curve(self) -> Curve:
        """``easing_enter`` 的 Curve 实例（入场缓动）。"""
        return curve_from_css(self.easing_enter)

    @property
    def easing_leave_curve(self) -> Curve:
        """``easing_leave`` 的 Curve 实例（退场缓动）。"""
        return curve_from_css(self.easing_leave)

    @property
    def success_palette(self):
        return self._success_palette

    @property
    def warning_palette(self):
        return self._warning_palette

    @property
    def error_palette(self):
        return self._error_palette

    @property
    def info_palette(self):
        return self._info_palette

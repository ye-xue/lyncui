"""
Shadow 阴影包装组件

在子组件后方绘制阴影（默认矩形直角；``radius`` > 0 时贴合圆角表面），再渲染子组件。

阴影令牌**按档成组**读取（``light`` / ``medium`` / ``secondary``）：颜色、
下移偏移、模糊半径必须来自同一档（GUIDE_design §2.4 / AGENTS §6），禁止跨档
拼装（审计 F-GT-05 / F-PRIM-04）。

使用边界（F-PRIM-16「边框 vs 阴影」/ 透明度可访问性）：
- 阴影只表达**抬升层级**，不是状态信息通道——禁用/错误/选中必须用颜色 + 文案/图标
  表达，不得只靠阴影深浅区分（GUIDE_design §3.2 状态契约）。
- 同一元素不要同时用边框与阴影表达同一语义；浮层抬升用 ``secondary`` 档，
  卡片 hover 用 ``light`` 档（见 ``feedback/_shadow.py`` 成组实现）。
- 对比度不足时优先调整表面/文字 token，而不是加大阴影 alpha（阴影叠加会降低
  「压暗」可读性，暗色主题尤甚）。

用法：
    Shadow(child=card)                       # light 档（默认，color/offset_y/blur 同档）
    Shadow(shadow="medium", child=card)      # 语义档位切换
    Shadow(child=card, radius=8)             # 圆角阴影：贴合圆角表面（分层圆角矩形近似）
    Shadow(child=card, blur_radius=6)        # 高级覆盖：只覆盖模糊半径，其余仍取 light 档
"""

from typing import Dict, Optional, Tuple

from ...core import Color, Rect
from ...platform.rendering import IGraphicsContext
from ...theme import theme_manager
from .._color import ColorLike
from ..attributes import color_attr, reactive_attr
from ..core import Component
from ..feedback._shadow import BLUR_SPREAD_RATIO as CSS_BLUR_SPREAD_RATIO
from ._base import _SingleChildEffectBase

#: 圆角阴影分层数（同心圆角矩形叠出柔和边缘，与 ``ui/feedback/_shadow.py`` 做法一致）。
#: 渲染接口 ``IGraphicsContext.draw_shadow`` 只支持矩形，圆角阴影需组件侧分层绘制。
_ROUNDED_SHADOW_LAYERS = 8

#: 阴影档位 → (颜色 token, 下移偏移 token, 模糊半径 token)。同档成组读取。
_SHADOW_TIERS: Dict[str, Tuple[str, str, str]] = {
    "light": ("shadow_light_color", "shadow_light_offset_y", "shadow_light_blur"),
    "medium": ("shadow_medium_color", "shadow_medium_offset_y", "shadow_medium_blur"),
    "secondary": (
        "shadow_secondary_color",
        "shadow_secondary_offset_y",
        "shadow_secondary_blur",
    ),
}


class Shadow(_SingleChildEffectBase):
    """
    阴影包装组件

    在子组件矩形位置后方绘制阴影（支持偏移与模糊半径），
    阴影绘制不受组件自身边界裁剪，可超出到外部。

    阴影的 ``color`` / ``offset_y`` / ``blur_radius`` 默认**成组**取自
    ``shadow`` 档位令牌（light / medium / secondary），不再跨档拼装。

    用法：
        Shadow(child=card)                   # light 档
        Shadow(shadow="secondary", child=card)
        Shadow(child=card, radius=8)         # 圆角表面阴影（F-PRIM-06）
        Shadow(child=card, color=Color(0, 0, 0, 40))  # 高级覆盖：只改颜色

    Args:
        child: 子组件
        shadow: 阴影档位 ``"light"`` / ``"medium"`` / ``"secondary"``（默认 light）
        color: **高级覆盖**——阴影颜色；None 时取档位颜色令牌（主题切换安全）
        offset_x: **高级覆盖**——阴影水平偏移（默认 0，主题无横向 offset token）
        offset_y: **高级覆盖**——阴影垂直偏移；None 时取档位偏移令牌
        blur_radius: **高级覆盖**——阴影模糊半径；None 时取档位模糊令牌
        radius: 阴影贴合表面的圆角半径；None（默认）为直角（旧行为），>0 时按
            圆角矩形分层近似（渲染接口 ``draw_shadow`` 只支持矩形）

    注意：显式覆盖项与档位令牌可能来自不同档（“高级覆盖”由调用方负责一致性）；
    未覆盖的项始终与 ``shadow`` 档位保持一致。
    """

    # ── 声明式属性（reactive_attr）──
    shadow_color: Optional[Color] = color_attr(default=None)
    shadow_offset_x: Optional[float] = reactive_attr(default=None, invalidates="repaint")
    shadow_offset_y: Optional[float] = reactive_attr(default=None, invalidates="repaint")
    blur_radius: Optional[float] = reactive_attr(default=None, invalidates="repaint")
    radius: Optional[float] = reactive_attr(default=None, invalidates="repaint")

    def __init__(
        self,
        child: Optional[Component] = None,
        shadow: str = "light",
        color: Optional[ColorLike] = None,
        offset_x: Optional[float] = None,
        offset_y: Optional[float] = None,
        blur_radius: Optional[float] = None,
        radius: Optional[float] = None,
        **kwargs,
    ):
        """
        Args:
            child: 子组件
            shadow: 阴影档位 ``"light"`` / ``"medium"`` / ``"secondary"``（默认 light）
            color: 高级覆盖——阴影颜色（None 取档位颜色；支持 Signal/Memo getter）
            offset_x: 高级覆盖——阴影水平偏移（支持 Signal/Memo getter）
            offset_y: 高级覆盖——阴影垂直偏移（None 取档位偏移；支持 Signal/Memo getter）
            blur_radius: 高级覆盖——阴影模糊半径（None 取档位模糊；支持 Signal/Memo getter）
            radius: 表面圆角半径（None 默认直角；>0 分层圆角近似；支持 Signal/Memo getter）
        """
        super().__init__(child=child, **kwargs)
        # 手写 property 的私有字段先于 setter 初始化（相等守卫会读取）
        self._shadow: str = "light"
        self.shadow = shadow
        self.shadow_color = color  # type: ignore[assignment]
        self.shadow_offset_x = offset_x
        self.shadow_offset_y = offset_y
        self.blur_radius = blur_radius
        self.radius = radius

    @property
    def shadow(self) -> str:
        """阴影语义档位（``"light"`` / ``"medium"`` / ``"secondary"``）。"""
        return self._shadow

    @shadow.setter
    def shadow(self, value: str):
        normalized = str(value).lower()
        if normalized not in _SHADOW_TIERS:
            raise ValueError(
                f"未知阴影档位 {value!r}，可用: {sorted(_SHADOW_TIERS)}"
            )
        if self._shadow == normalized:
            return
        self._shadow = normalized
        self.request_repaint()

    def _tier_tokens(self) -> Tuple[Color, float, float]:
        """读取当前档位的 ``(color, offset_y, blur)``——同档成组，禁止跨档。"""
        color_name, offset_name, blur_name = _SHADOW_TIERS[self._shadow]
        theme = theme_manager.current_theme
        return (
            getattr(theme, color_name),
            float(getattr(theme, offset_name)),
            max(0.0, float(getattr(theme, blur_name))),
        )

    @property
    def effective_shadow_color(self) -> Color:
        """最终生效的阴影颜色（未覆盖时取当前档位颜色令牌）。"""
        if self.shadow_color is not None:
            return self.shadow_color
        return self._tier_tokens()[0]

    @property
    def effective_blur_radius(self) -> float:
        """最终模糊半径（未覆盖时取当前档位模糊令牌）。"""
        if self.blur_radius is not None:
            return float(self.blur_radius)
        return self._tier_tokens()[2]

    @property
    def effective_offset_x(self) -> float:
        """最终水平偏移（未覆盖时 0，主题无横向 offset token）。"""
        return 0.0 if self.shadow_offset_x is None else float(self.shadow_offset_x)

    @property
    def effective_offset_y(self) -> float:
        """最终垂直偏移（未覆盖时取当前档位偏移令牌）。"""
        if self.shadow_offset_y is not None:
            return float(self.shadow_offset_y)
        return self._tier_tokens()[1]

    @property
    def effective_radius(self) -> float:
        """最终生效的表面圆角（``None`` 默认直角以保持旧绘制；显式 0 同为直角）。

        与 Background / Border 不同，Shadow 默认**不**继承主题 ``border_radius``：
        圆角阴影是新增能力（F-PRIM-06），默认 None 必须与旧直角阴影绘制完全一致。
        """
        if self.radius is None:
            return 0.0
        return max(0.0, float(self.radius))

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：布局矩形 ∪ 阴影矩形，供视口剔除使用。

        圆角路径（``radius > 0``）的分层外扩是 ``spread = blur / 2``（CSS 语义），
        直角路径交给平台 ``draw_shadow``，其外扩量是全量 ``blur``——两条路径边界
        不同，这里按实际将要走的分支取，避免多算或漏算。
        """
        blur = max(0.0, self.effective_blur_radius)
        # 圆角走组件侧分层阴影（spread 语义），直角走平台 draw_shadow（全量 blur）
        extent = blur * CSS_BLUR_SPREAD_RATIO if self.effective_radius > 0 else blur
        ox = self.effective_offset_x
        oy = self.effective_offset_y
        x0 = min(0.0, ox - extent)
        y0 = min(0.0, oy - extent)
        x1 = max(self.width, ox + self.width + extent)
        y1 = max(self.height, oy + self.height + extent)
        return (x0, y0, x1 - x0, y1 - y0)

    def _render_rounded_shadow(self, ctx: IGraphicsContext, radius: float):
        """圆角表面阴影：同心圆角矩形分层近似（F-PRIM-06）。

        渲染接口 ``IGraphicsContext.draw_shadow`` 只支持矩形，无法表达圆角；
        这里沿用浮层阴影（``ui/feedback/_shadow.py``）的做法：由外向内绘制
        ``_ROUNDED_SHADOW_LAYERS`` 层同心圆角矩形，每层外扩 ``spread / N``、圆角
        同步增大，alpha 均分后叠加成柔和衰减。几何范围与 ``paint_bounds`` 一致
        （各层最大外扩 ``spread``，offset 按层比例施加）。

        ``spread`` 按 CSS ``box-shadow`` blur 语义折算为 ``blur / 2``：模糊半径以
        阴影边缘为中心过渡，不是全量外扩（见 ``ui/feedback/_shadow.py``）。
        """
        color = self.effective_shadow_color
        if color.a <= 0:
            return
        ox = self.effective_offset_x
        oy = self.effective_offset_y
        blur = max(0.0, self.effective_blur_radius)
        spread = blur * CSS_BLUR_SPREAD_RATIO
        layer_color = color.with_alpha(max(1, int(round(color.a / _ROUNDED_SHADOW_LAYERS))))
        for i in range(_ROUNDED_SHADOW_LAYERS, 0, -1):
            ratio = i / _ROUNDED_SHADOW_LAYERS
            grow = spread * ratio
            ctx.draw_rectangle(
                Rect(
                    ox * ratio - grow,
                    oy * ratio - grow,
                    self.width + grow * 2,
                    self.height + grow * 2,
                ),
                fill_color=layer_color,
                radius=radius + grow,
            )

    def render(self, ctx: IGraphicsContext):
        if not self._child:
            return

        radius = self.effective_radius
        if radius > 0:
            # 圆角表面：分层圆角矩形近似（渲染器 draw_shadow 不支持圆角）
            self._render_rounded_shadow(ctx, radius)
        else:
            # 直角（默认 / 显式 0）：保持旧行为与旧调用，向后兼容
            ctx.draw_shadow(
                Rect(0, 0, self.width, self.height),
                self.effective_shadow_color,
                self.effective_offset_x,
                self.effective_offset_y,
                self.effective_blur_radius,
            )
        self._child.paint(ctx)

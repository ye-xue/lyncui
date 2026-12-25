"""选择器触发器内的只读多选标签（TreeSelect / Cascader）。

配色复用 Select 组件 token（``chip_bg`` / ``chip_text`` / ``disabled_text`` /
``chip_radius``），与 Select 多选 chip 同一套视觉语言；标签不可关闭。
"""

from ...core import Font, Rect
from ...platform.rendering import IGraphicsContext
from ...theme import theme_manager
from .._metrics import resolve_component_tokens
from ..display.tag import Tag


class SelectionChip(Tag):
    """只读多选标签：布局沿用 Tag small 档，配色读取 Select chip token。"""

    def __init__(self, text: str):
        super().__init__(text=text, size="small")

    def render(self, context: IGraphicsContext):
        tokens = resolve_component_tokens("Select")
        theme = theme_manager.current_theme
        parent = self.parent
        enabled = self.enabled and not bool(getattr(parent, "disabled", False))
        text_color = tokens["chip_text"] if enabled else tokens["disabled_text"]
        context.draw_rectangle(
            Rect(0, 0, self.width, self.height),
            fill_color=tokens["chip_bg"],
            radius=float(tokens["chip_radius"]),
        )
        font_size = self.effective_font_size
        font = Font(size=font_size, weight=theme.font_weight_normal)
        text = str(self.text)
        if hasattr(context, "measure_text"):
            _, text_height = context.measure_text(text, font)
        else:
            text_height = float(font_size)
        padding_x = float(self.effective_padding_x)
        context.draw_text(
            text,
            Rect(
                padding_x,
                (self.height - text_height) / 2.0,
                max(0.0, self.width - padding_x * 2.0),
                text_height,
            ),
            font,
            text_color,
        )


__all__ = ["SelectionChip"]

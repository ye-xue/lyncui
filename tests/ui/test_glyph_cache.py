"""字形缓存绘制助手（paint_glyph）的绝对坐标刷新回归测试。

字形实例不在宿主 ``_children`` 中，树级 ``update_absolute_position(force=True)``
永远到不了它们，而槽位 offset 恒定又会让 ``set_bounds_internal`` 不标脏。宿主
滚动/移动后若沿用旧的绝对坐标，``Svg`` 的视口剔除会把图标误判为不可见——
表现是按钮底框正常绘制但中间的箭头图标消失（Transfer 第 3/4 节滚动后选中项）。
"""

from lyncui.core import Color
from lyncui.platform.headless import HeadlessGraphicsContext
from lyncui.ui import Column, Container, SizedBox, Transfer, Window
from lyncui.ui._glyph_cache import paint_glyph_cached
from lyncui.ui.display.icons import Right
from lyncui.ui.form.transfer import TransferItem

_WHITE = Color(255, 255, 255)


class TestGlyphAbsolutePositionRefresh:
    def test_position_follows_owner_after_move(self):
        owner = Container()
        owner.x, owner.y = 0.0, 0.0
        ctx = HeadlessGraphicsContext()

        def paint():
            paint_glyph_cached(
                ctx, owner, "arrow", lambda: Right(size=14, color=_WHITE), 10, 20, 14, color=_WHITE
            )

        paint()
        glyph = owner._glyph_cache._glyphs["arrow"]
        svg = glyph._children[0]
        assert (glyph.x, glyph.y) == (10, 20)
        assert (svg.x, svg.y) == (10, 20)

        # 宿主已布局（position_dirty=False）：字形 offset 恒定不会标脏
        owner._position_dirty = False
        owner.y = 300.0  # 模拟宿主滚动：绝对坐标变化，字形 offset 不变
        paint()
        assert (glyph.x, glyph.y) == (10, 320)
        assert (svg.x, svg.y) == (10, 320)


class TestTransferGlyphCullingAfterScroll:
    def test_arrows_repainted_after_scrolling_into_view(self, headless_runner):
        spacer = SizedBox(height=280)
        transfer = Transfer(
            data_source=[
                TransferItem("1", "可用选项"),
                TransferItem("2", "禁用选项", disabled=True),
                TransferItem("3", "可用选项"),
            ],
            target_keys=["1"],
        )
        win = Window(title="T", width=400, height=300, child=Column(children=[spacer, transfer]))
        runner = headless_runner(win)

        # Transfer 高度 200（antd listHeight），用更长的 spacer 把它推出视口
        spacer.preferred_height = 320
        transfer.request_repaint()
        ctx = runner.pump_frame()
        assert ctx.method_count("draw_path") == 0

        # 模拟滚动让按钮完整进入视口后选中左栏一项
        spacer.preferred_height = 20
        transfer._left_checked = {"3"}
        transfer.request_repaint()
        ctx = runner.pump_frame()
        assert ctx.method_count("draw_path") == 2  # 两枚箭头（白色 + 灰色）都重新绘制

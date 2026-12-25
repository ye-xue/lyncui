from lyncui.ui import BoxConstraints, Button, Tooltip


class TestTooltip:
    def test_default(self):
        t = Tooltip()
        assert t.title == ""

    def test_with_content(self):
        target = Button(text="悬停")
        t = Tooltip(title="提示文字", child=target)
        assert t.title == "提示文字"

    def test_position(self):
        t = Tooltip(title="提示", placement="top")
        assert t.placement is not None

    def test_layout(self):
        target = Button(text="悬停")
        t = Tooltip(title="提示文字", child=target)
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = t.layout(constraints)
        assert w >= 0
        assert h >= 0

    def test_show_hide(self):
        t = Tooltip(title="提示")
        assert t._visible_tooltip is False
        t.show(100, 100)
        assert t._visible_tooltip is True
        assert t._arrow_target_x == 100
        assert t._arrow_target_y == 100
        t.hide()
        assert t._visible_tooltip is False

    def test_show_without_position(self):
        t = Tooltip(title="提示")
        t.show()
        assert t._visible_tooltip is True
        assert t._arrow_target_x is None
        assert t._arrow_target_y is None
        t.hide()

    def test_close(self):
        t = Tooltip(title="提示")
        t.show()
        assert t._visible_tooltip is True
        t.hide()
        assert t._visible_tooltip is False

    def test_without_child(self):
        t = Tooltip(title="纯文字提示")
        assert t._child is None
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = t.layout(constraints)
        assert w == 0
        assert h == 0

    def test_manual_line_breaks(self):
        t = Tooltip(title="第一行\n第二行\n第三行")
        t.font_size = 14
        t.padding_h = 11
        t.padding_v = 5
        t._measure_tooltip()
        assert len(t._tooltip_lines) == 3
        assert t._tooltip_lines[0] == "第一行"
        assert t._tooltip_lines[1] == "第二行"
        assert t._tooltip_lines[2] == "第三行"

    def test_manual_line_breaks_blank_line(self):
        t = Tooltip(title="第一行\n\n第三行")
        t.font_size = 14
        t.padding_h = 11
        t.padding_v = 5
        t._measure_tooltip()
        assert len(t._tooltip_lines) == 3
        assert t._tooltip_lines[0] == "第一行"
        assert t._tooltip_lines[1] == ""
        assert t._tooltip_lines[2] == "第三行"

    def test_manual_line_breaks_crlf(self):
        t = Tooltip(title="第一行\r\n第二行")
        t.font_size = 14
        t.padding_h = 11
        t.padding_v = 5
        t._measure_tooltip()
        assert len(t._tooltip_lines) == 2
        assert t._tooltip_lines[0] == "第一行"
        assert t._tooltip_lines[1] == "第二行"


class TestTooltipRenderLocalCoordinates:
    """局部坐标模型回归：Tooltip.paint 必须 translate(offset) 到自身位置

    否则触发子组件（Button，offset 相对 Tooltip 为 0,0）会丢失 Tooltip 所在层的位置偏移。
    """

    def test_render_translates_offset(self):
        from unittest.mock import MagicMock

        t = Tooltip(title="提示文字", child=Button(text="悬停"))
        t.offset_x = 30.0
        t.offset_y = 40.0
        t.layout(BoxConstraints(0, 500, 0, 500))

        ctx = MagicMock()
        ctx.measure_text = lambda text, font: (len(str(text)) * 7, 12)
        t.paint(ctx)

        assert any(
            args == (30.0, 40.0) for args, _ in ctx.translate.call_args_list
        ), "Tooltip.paint 必须 translate(offset_x, offset_y)"


class TestTooltipHoverOverlay:
    """局部坐标模型回归：HOVER 触发的气泡必须经由 overlay（窗口原点绝对坐标）渲染

    若内联在已 translate 的树上下文中绘制，气泡绝对坐标会叠加祖先偏移导致错位。
    """

    def test_hover_show_pushes_overlay(self):
        from unittest.mock import MagicMock

        root = MagicMock()
        root.width = 800
        root.height = 600

        t = Tooltip(title="悬停提示", child=Button(text="悬停"))
        t._is_mounted = True
        t.mount()
        t.get_root_window = lambda: root

        t.mouse_enter_delay = 0.0
        t._on_show_timer()

        assert t._visible_tooltip is True
        assert t._overlay is not None
        kwargs = root.overlay_host.adopt.call_args.kwargs
        assert root.overlay_host.adopt.call_args.args == (t._overlay,)
        assert kwargs["layer"] == "tooltip"
        assert kwargs["owner"] is t
        assert kwargs["placement"] is t._overlay.overlay_placement

    def test_hover_leave_pops_overlay(self):
        from unittest.mock import MagicMock

        root = MagicMock()
        root.width = 800
        root.height = 600

        t = Tooltip(title="悬停提示", child=Button(text="悬停"))
        t._is_mounted = True
        t.mount()
        t.get_root_window = lambda: root

        t.mouse_enter_delay = 0.0
        t._on_show_timer()
        t._handle_mouse_leave(MagicMock())

        assert t._visible_tooltip is False
        root.overlay_host.release.assert_called_with(t._overlay)

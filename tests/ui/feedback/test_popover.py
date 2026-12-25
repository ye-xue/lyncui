from lyncui.ui import BoxConstraints, Button, Popover


class TestPopover:
    def test_default(self):
        p = Popover()
        assert p.content == ""

    def test_with_content(self):
        target = Button(text="点击")
        p = Popover(content="弹出内容", child=target)
        assert p.content == "弹出内容"

    def test_position(self):
        p = Popover(content="弹出", placement="bottom")
        assert p.placement is not None

    def test_layout(self):
        target = Button(text="点击")
        p = Popover(content="弹出内容", child=target)
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = p.layout(constraints)
        assert w >= 0
        assert h >= 0


class TestPopoverRenderLocalCoordinates:
    """局部坐标模型回归：Popover.paint 必须 translate(offset) 到自身位置

    否则触发子组件（Button，offset 相对 Popover 为 0,0）会丢失 Popover 所在层的位置偏移。
    """

    def test_render_translates_offset(self):
        from unittest.mock import MagicMock

        p = Popover(content="弹出内容", child=Button(text="点击"))
        p.offset_x = 30.0
        p.offset_y = 40.0
        p.layout(BoxConstraints(0, 500, 0, 500))

        ctx = MagicMock()
        ctx.measure_text = lambda text, font: (len(str(text)) * 7, 12)
        p.paint(ctx)

        assert any(
            args == (30.0, 40.0) for args, _ in ctx.translate.call_args_list
        ), "Popover.paint 必须 translate(offset_x, offset_y)"

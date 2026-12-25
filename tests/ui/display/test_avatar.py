from lyncui.ui import Avatar, BoxConstraints, SizedBox


class TestAvatar:
    def test_default(self):
        a = Avatar()
        assert a.text == ""
        assert a.shape.value == "circle"

    def test_with_text(self):
        a = Avatar(text="U")
        assert a.text == "U"

    def test_custom_size(self):
        a = Avatar(text="S", size=48)
        assert a.size == 48

    def test_default_size_value(self):
        from lyncui.ui._metrics import avatar_metrics
        from lyncui.ui.enums import ComponentSize

        a = Avatar(text="U")
        assert a.size is None  # size is None by default, effective_avatar_size uses metrics
        assert a.effective_avatar_size == avatar_metrics(ComponentSize.MEDIUM)["size"]

    def test_circle(self):
        a = Avatar(text="U", shape="circle")
        assert a.shape.value == "circle"

    def test_square(self):
        a = Avatar(text="U", shape="square")
        assert a.shape.value == "square"

    def test_layout(self):
        a = Avatar(text="U")
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = a.layout(constraints)
        assert w > 0
        assert h > 0
        assert w == h

    def test_layout_with_size_param(self):
        a = Avatar(text="L", size=48)
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = a.layout(constraints)
        assert w == 48
        assert h == 48

    def test_layout_with_sized_box(self):
        a = SizedBox(width=48, height=48, child=Avatar(text="L"))
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = a.layout(constraints)
        assert w == 48
        assert h == 48

    def test_text_setter(self):
        a = Avatar(text="A")
        a.text = "B"
        assert a.text == "B"

    def test_size_setter(self):
        a = Avatar(text="U")
        a.size = 48
        assert a.size == 48

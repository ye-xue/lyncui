from lyncui.ui import BoxConstraints, Slider


class TestSlider:
    def test_default(self):
        s = Slider()
        assert s.value == 0
        assert s.min == 0
        assert s.max == 100
        assert s.step == 1
        assert s.show_value is False
        assert s.enabled is True

    def test_with_value(self):
        s = Slider(value=50)
        assert s.value == 50

    def test_range(self):
        s = Slider(min=10, max=200)
        assert s.min == 10
        assert s.max == 200

    def test_step(self):
        s = Slider(step=5)
        assert s.step == 5

    def test_show_value(self):
        s = Slider(show_value=True)
        assert s.show_value is True

    def test_disabled(self):
        s = Slider(disabled=True)
        assert s.enabled is False

    def test_default_height(self):
        s = Slider()
        # None = 使用 size 档位默认值（antd：rail 固定 4、handle 固定 10）
        assert s.track_height is None
        assert s.effective_track_height == 4
        assert s.effective_thumb_size == 10

    def test_size_tiers(self):
        # antd：rail / handle 不随 size 档变化
        assert Slider(size="small").get_preferred_size()[1] == 10 + 10
        assert Slider().get_preferred_size()[1] == 10 + 10
        assert Slider(size="large").get_preferred_size()[1] == 10 + 10

    def test_concrete_overrides_size(self):
        s = Slider(size="large", track_height=8, thumb_size=22)
        assert s.effective_track_height == 8
        assert s.effective_thumb_size == 22

    def test_layout(self):
        s = Slider()
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = s.layout(constraints)
        assert w > 0
        assert h > 0

    def test_layout_with_value(self):
        s = Slider(value=75, show_value=True)
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = s.layout(constraints)
        assert w > 0
        assert h > 0

    def test_clamp_value(self):
        s = Slider(min=0, max=100, step=1)
        assert s._clamp_value(150) == 100
        assert s._clamp_value(-10) == 0
        assert s._clamp_value(50) == 50

    def test_clamp_value_step(self):
        s = Slider(min=0, max=100, step=10)
        assert s._clamp_value(25) == 20
        assert s._clamp_value(35) == 30

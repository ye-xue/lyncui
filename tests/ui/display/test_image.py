from lyncui.ui import BoxConstraints, Image
from lyncui.ui.enums import ImageFit


class TestImage:
    def test_default(self):
        img = Image()
        assert img.src is None
        assert img.fit == ImageFit.CONTAIN
        assert img.opacity == 1.0
        assert img.radius == 0

    def test_with_src(self):
        img = Image(src="test.png")
        assert img.src == "test.png"

    def test_fit_enum(self):
        img = Image(fit=ImageFit.COVER)
        assert img.fit == ImageFit.COVER

    def test_fit_string(self):
        img = Image(fit="fill")
        assert img.fit == ImageFit.FILL

    def test_opacity(self):
        img = Image(opacity=0.5)
        assert img.opacity == 0.5

    def test_opacity_clamped(self):
        img = Image(opacity=2.0)
        assert img.opacity == 1.0
        img2 = Image(opacity=-0.5)
        assert img2.opacity == 0.0

    def test_radius(self):
        img = Image(radius=10)
        assert img.radius == 10

    def test_layout_without_src(self):
        img = Image()
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = img.layout(constraints)
        assert w > 0
        assert h > 0

    def test_layout_with_dimensions(self):
        img = Image(width=200, height=150)
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = img.layout(constraints)
        assert w == 200
        assert h == 150

    def test_fit_setter(self):
        img = Image()
        img.fit = ImageFit.COVER
        assert img.fit == ImageFit.COVER

    def test_opacity_setter(self):
        img = Image()
        img.opacity = 0.7
        assert img.opacity == 0.7

    def test_radius_setter(self):
        img = Image()
        img.radius = 15
        assert img.radius == 15

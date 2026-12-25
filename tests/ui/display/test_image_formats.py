"""Image 多格式与自然尺寸测试（headless 后端）

覆盖：
- ``HeadlessRenderer.measure_image`` 的 PNG / JPEG / BMP / GIF 文件头解析
- ``Image`` 组件无显式尺寸时使用自然尺寸；显式尺寸优先且保持宽高比
- 渲染输出 ``draw_image`` 的矩形与布局尺寸一致

图像数据由纯 Python 构造（zlib 压缩的合法 PNG / 手写 BMP / GIF / JPEG 头），
不依赖任何二进制测试素材。
"""

from lyncui.platform.headless import HeadlessRenderer
from lyncui.ui import Image, Window
from tests._image_data import make_bmp, make_gif, make_jpeg_header, make_png


class TestHeadlessMeasureImage:
    def test_png_size(self):
        assert HeadlessRenderer().measure_image(make_png(37, 23)) == (37.0, 23.0)

    def test_bmp_size(self):
        assert HeadlessRenderer().measure_image(make_bmp(12, 7)) == (12.0, 7.0)

    def test_gif_size(self):
        assert HeadlessRenderer().measure_image(make_gif(31, 17)) == (31.0, 17.0)

    def test_jpeg_size(self):
        assert HeadlessRenderer().measure_image(make_jpeg_header(400, 300)) == (400.0, 300.0)

    def test_unknown_bytes(self):
        assert HeadlessRenderer().measure_image(b"not an image") == (0.0, 0.0)

    def test_invalid_input(self):
        renderer = HeadlessRenderer()
        assert renderer.measure_image(None) == (0.0, 0.0)
        assert renderer.measure_image("") == (0.0, 0.0)
        assert renderer.measure_image(b"") == (0.0, 0.0)

    def test_missing_file(self):
        assert HeadlessRenderer().measure_image("Z:/definitely/not/here.png") == (0.0, 0.0)

    def test_file_path(self, tmp_path):
        path = tmp_path / "img.png"
        path.write_bytes(make_png(64, 32))
        assert HeadlessRenderer().measure_image(str(path)) == (64.0, 32.0)

    def test_returns_floats(self):
        size = HeadlessRenderer().measure_image(make_png(5, 5))
        assert all(isinstance(v, float) for v in size)


class TestImageNaturalSize:
    def test_uses_natural_size(self, headless_runner):
        png = make_png(37, 23)
        img = Image(src=png)
        win = Window(title="t", width=400, height=300, child=img)
        ctx = headless_runner(win).pump_frame()

        assert (img.width, img.height) == (37, 23)
        draws = ctx.find_calls("draw_image")
        assert len(draws) == 1
        assert draws[0]["rect"].width == 37
        assert draws[0]["rect"].height == 23

    def test_explicit_size_wins(self, headless_runner):
        img = Image(src=make_png(37, 23), width=80, height=20)
        win = Window(title="t", width=400, height=300, child=img)
        headless_runner(win).pump_frame()
        assert (img.width, img.height) == (80, 20)

    def test_partial_explicit_width_keeps_ratio(self, headless_runner):
        img = Image(src=make_png(40, 20), width=100)  # 2:1
        win = Window(title="t", width=400, height=300, child=img)
        headless_runner(win).pump_frame()
        assert (img.width, img.height) == (100, 50)

    def test_natural_size_clamped_to_constraints(self, headless_runner):
        img = Image(src=make_png(500, 100))
        win = Window(title="t", width=400, height=300, child=img)
        headless_runner(win).pump_frame()
        assert (img.width, img.height) == (400, 100)

    def test_src_change_remeasures(self, headless_runner):
        img = Image(src=make_png(10, 10))
        win = Window(title="t", width=400, height=300, child=img)
        runner = headless_runner(win)
        runner.pump_frame()
        assert (img.width, img.height) == (10, 10)

        img.src = make_png(30, 40)
        runner.pump_frame()
        assert (img.width, img.height) == (30, 40)

    def test_no_src_placeholder_fallback(self, headless_runner):
        img = Image()
        win = Window(title="t", width=400, height=300, child=img)
        headless_runner(win).pump_frame()
        assert (img.width, img.height) == (100, 100)

    def test_render_uses_natural_rect(self, headless_runner):
        img = Image(src=make_png(24, 12), radius=4)
        win = Window(title="t", width=400, height=300, child=img)
        ctx = headless_runner(win).pump_frame()
        # radius > 0 走 clip_path 路径，draw_image 仍以自然尺寸绘制
        draws = ctx.find_calls("draw_image")
        assert draws and draws[-1]["rect"].width == 24

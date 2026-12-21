"""值对象不可变契约（T4.4）

Color / Rect / Font 为纯值类型：构造后字段不可赋值/删除；派生方法返回新实例；
Color.from_hex 的 LRU 缓存共享同一不可变实例。
"""

import pytest

from tiny_gui.core import Color, Font, Rect


class TestValueObjectsImmutable:
    @pytest.mark.parametrize(
        "obj, attr, value",
        [
            (Color(1, 2, 3), "r", 9),
            (Color(1, 2, 3), "a", 0),
            (Rect(0, 0, 10, 10), "x", 5),
            (Rect(0, 0, 10, 10), "width", 20),
            (Font(), "size", 20),
            (Font(), "family", "Arial"),
        ],
    )
    def test_field_assignment_raises(self, obj, attr, value):
        with pytest.raises(AttributeError, match="immutable"):
            setattr(obj, attr, value)

    def test_field_deletion_raises(self):
        with pytest.raises(AttributeError, match="immutable"):
            del Color(1, 2, 3).r

    def test_derived_values_are_new_instances(self):
        c = Color(10, 20, 30)
        assert c.with_alpha(128) is not c
        assert c.mix(Color(0, 0, 0)) is not c
        assert c.to_rgb() == (10, 20, 30)

    def test_hex_cache_returns_shared_immutable_instance(self):
        a = Color.from_hex("#409EFF")
        b = Color.from_hex("#409EFF")
        assert a is b
        with pytest.raises(AttributeError):
            a.r = 0

    def test_constructed_from_color_copies_channels(self):
        a = Color(1, 2, 3, 4)
        b = Color(a)
        assert b == a
        assert b is not a

    def test_rect_edges_are_precomputed(self):
        r = Rect(10.5, 20.5, 100, 50)
        assert (r.left, r.top, r.right, r.bottom) == (10.5, 20.5, 110.5, 70.5)


class TestColorLerp:
    """``Color.lerp``：样式过渡的唯一插值算法（预乘 alpha，对齐 CSS Color 4）。"""

    def test_endpoints_are_exact(self):
        begin, end = Color(10, 20, 30, 40), Color(200, 210, 220, 230)
        assert Color.lerp(begin, end, 0.0) == begin
        assert Color.lerp(begin, end, 1.0) == end

    def test_progress_is_clamped(self):
        begin, end = Color(10, 20, 30, 255), Color(200, 210, 220, 255)
        assert Color.lerp(begin, end, -0.5) == begin
        assert Color.lerp(begin, end, 1.5) == end

    def test_opaque_pairs_match_straight_channel_lerp(self):
        """两端都不透明时与逐分量插值逐位相同（无回归）。"""
        pairs = [
            (Color(0, 0, 0), Color(255, 100, 50)),
            (Color(64, 128, 255), Color(240, 240, 240)),
            (Color(10, 20, 30), Color(200, 210, 220)),
        ]
        for begin, end in pairs:
            for step in range(21):
                t = step / 20.0
                expected = Color(
                    int(begin.r + (end.r - begin.r) * t),
                    int(begin.g + (end.g - begin.g) * t),
                    int(begin.b + (end.b - begin.b) * t),
                    int(begin.a + (end.a - begin.a) * t),
                )
                assert Color.lerp(begin, end, t) == expected

    def test_single_transparent_endpoint_does_not_divide_by_zero(self):
        """回归：单侧 alpha=0 时端点插值后的 alpha 为 0，预乘还原不得除零。"""
        transparent, opaque = Color(10, 20, 30, 0), Color(200, 100, 50, 255)
        assert Color.lerp(transparent, opaque, 0.0) == transparent
        assert Color.lerp(transparent, opaque, 1.0) == opaque
        assert Color.lerp(opaque, transparent, 0.0) == opaque
        assert Color.lerp(opaque, transparent, 1.0) == transparent
        # 端点之间的进度仍走预乘插值（不得因端点短路整体退化）
        mid = Color.lerp(transparent, opaque, 0.5)
        assert (mid.r, mid.g, mid.b) == (200, 100, 50)
        assert mid.a == 127

    def test_transparent_endpoint_is_monotonic_after_compositing(self):
        """回归：不透明 → 半透明不得产生比两端更深的中间色。

        直通插值在「白 a=255 → 4% 黑 a=10」上给出合成亮度 ~189（两端 255/245）。
        """
        begin, end = Color(255, 255, 255, 255), Color(0, 0, 0, 10)

        def composited_luma(color):
            alpha = color.a / 255.0
            return sum(c * alpha + 255.0 * (1.0 - alpha) for c in (color.r, color.g, color.b)) / 3.0

        samples = [composited_luma(Color.lerp(begin, end, i / 50.0)) for i in range(51)]
        for previous, current in zip(samples, samples[1:]):
            assert current <= previous + 1.0, samples
        assert min(samples) >= composited_luma(end) - 1.0

    def test_result_equals_lerp_of_precomposited_colors(self):
        """预乘插值的定义性质：合成后等于「先各自合成、再插值」的视觉结果。"""
        begin, end = Color(30, 144, 255, 255), Color(255, 255, 255, 40)
        backdrop = (17, 34, 51)

        def composite(color):
            alpha = color.a / 255.0
            return [
                c * alpha + b * (1.0 - alpha) for c, b in zip((color.r, color.g, color.b), backdrop)
            ]

        start, stop = composite(begin), composite(end)
        for step in range(21):
            t = step / 20.0
            expected = [s + (e - s) * t for s, e in zip(start, stop)]
            actual = composite(Color.lerp(begin, end, t))
            assert actual == pytest.approx(expected, abs=1.5), t

    def test_both_transparent_returns_fully_transparent(self):
        assert Color.lerp(Color(1, 2, 3, 0), Color(4, 5, 6, 0), 0.5) == Color(0, 0, 0, 0)

    def test_does_not_mutate_operands(self):
        begin, end = Color(10, 20, 30, 255), Color(0, 0, 0, 10)
        Color.lerp(begin, end, 0.5)
        assert begin == Color(10, 20, 30, 255)
        assert end == Color(0, 0, 0, 10)

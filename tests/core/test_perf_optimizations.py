"""测试性能优化相关的缓存机制

覆盖提交 badd37c / e2a0081 中未测试的缓存优化：
- Color.from_hex 字符串→Color LRU 缓存（_parse_color_string，maxsize=512）
- Color 实例 _rgb slot 缓存（to_rgb）
- clear_color_cache 清空字符串解析缓存
- 响应式 effect 快速路径（signal → effect 直接订阅跳过递归收集）
"""

from lyncui.core.graphics import Color, _parse_color_string, clear_color_cache
from lyncui.core.reactive import create_effect, create_memo, create_signal

# ==================== Color 全局 hex 缓存 ====================


class TestColorHexCache:
    """Color.from_hex 的全局缓存：相同字符串返回同一实例"""

    def setup_method(self):
        clear_color_cache()

    def teardown_method(self):
        clear_color_cache()

    def test_same_hex_returns_same_instance(self):
        c1 = Color.from_hex("#409EFF")
        c2 = Color.from_hex("#409EFF")
        assert c1 is c2

    def test_different_hex_returns_different_instance(self):
        c1 = Color.from_hex("#409EFF")
        c2 = Color.from_hex("#FF0000")
        assert c1 is not c2

    def test_cache_populated_after_call(self):
        assert _parse_color_string.cache_info().currsize == 0
        Color.from_hex("#409EFF")
        assert _parse_color_string.cache_info().currsize >= 1

    def test_clear_color_cache_empties_cache(self):
        Color.from_hex("#409EFF")
        assert _parse_color_string.cache_info().currsize > 0
        clear_color_cache()
        assert _parse_color_string.cache_info().currsize == 0

    def test_clear_color_cache_forces_reparse(self):
        """清空缓存后再次解析应返回新实例"""
        c1 = Color.from_hex("#409EFF")
        clear_color_cache()
        c2 = Color.from_hex("#409EFF")
        assert c1 is not c2
        # 但值相等
        assert (c1.r, c1.g, c1.b, c1.a) == (c2.r, c2.g, c2.b, c2.a)

    def test_rgb_func_cached_separately(self):
        """rgb() 函数格式与 hex 格式独立缓存"""
        c_hex = Color.from_hex("#409EFF")
        c_rgb = Color.from_hex("rgb(64, 158, 255)")
        # 不同字符串 key，不同实例
        assert c_hex is not c_rgb
        # 但值相等
        assert (c_hex.r, c_hex.g, c_hex.b) == (c_rgb.r, c_rgb.g, c_rgb.b)

    def test_rgba_func_cached(self):
        c1 = Color.from_hex("rgba(64, 158, 255, 128)")
        c2 = Color.from_hex("rgba(64, 158, 255, 128)")
        assert c1 is c2

    def test_short_hex_cached(self):
        c1 = Color.from_hex("#fff")
        c2 = Color.from_hex("#fff")
        assert c1 is c2

    def test_no_prefix_hex_cached(self):
        c1 = Color.from_hex("409EFF")
        c2 = Color.from_hex("409EFF")
        assert c1 is c2

    def test_color_instance_passthrough_not_cached(self):
        """Color 实例透传不应进入字符串缓存"""
        original = Color(1, 2, 3)
        result = Color.from_hex(original)
        assert result is original
        assert _parse_color_string.cache_info().currsize == 0


# ==================== Color _rgb slot 缓存 ====================


class TestColorRgbSlotCache:
    """Color.to_rgb 使用构造期预计算的 _rgb slot（不可变值对象）"""

    def test_to_rgb_uses_eager_slot(self):
        c = Color(64, 158, 255)
        assert c._rgb == (64, 158, 255)  # 构造期已缓存（不可变，无法惰性写回）
        rgb1 = c.to_rgb()
        rgb2 = c.to_rgb()
        assert rgb1 is rgb2  # 同一元组对象

    def test_to_rgb_returns_rgb_tuple(self):
        c = Color(64, 158, 255, 128)
        assert c._rgb == (64, 158, 255)
        t = c.to_rgb()
        t2 = c.to_rgb()
        assert t == t2 == (64, 158, 255)

    def test_new_color_rgb_slot_is_eagerly_filled(self):
        c = Color(1, 2, 3)
        assert c._rgb == (1, 2, 3)

    def test_rgb_slot_holds_rgb_only(self):
        """_rgb 缓存仅含 RGB 三元组（不含 alpha）"""
        c = Color(10, 20, 30, 40)
        assert c._rgb == (10, 20, 30)
        assert len(c._rgb) == 3


# ==================== 响应式 effect 快速路径 ====================


class TestReactiveEffectFastPath:
    """signal → effect 直接订阅应走快速路径（无 MemoNode 中间层）

    快速路径优化：当所有订阅者都是 EffectNode 时，直接执行，
    跳过 _collect_effects 的递归收集 + set 分配。
    """

    def test_signal_to_effect_direct_subscription(self):
        """signal 直接被 effect 订阅，set 后 effect 立即执行"""
        count, set_count = create_signal(0)
        values = []
        create_effect(lambda: values.append(count()))

        assert values == [0]  # 初始执行
        set_count(1)
        assert values == [0, 1]
        set_count(2)
        assert values == [0, 1, 2]

    def test_multiple_effects_on_same_signal(self):
        """多个 effect 订阅同一 signal，set 后全部执行"""
        s, set_s = create_signal(10)
        calls_a = []
        calls_b = []
        create_effect(lambda: calls_a.append(s()))
        create_effect(lambda: calls_b.append(s()))
        set_s(20)
        assert calls_a[-1] == 20
        assert calls_b[-1] == 20

    def test_signal_with_memo_uses_slow_path(self):
        """有 MemoNode 中间层时走慢速路径，但结果应正确"""
        base, set_base = create_signal(10)
        doubled = create_memo(lambda: base() * 2)
        results = []
        create_effect(lambda: results.append(doubled()))

        assert results == [20]
        set_base(5)
        assert results == [20, 10]

    def test_fast_path_correctness_after_cleanup(self):
        """effect cleanup 后不应再被触发"""
        s, set_s = create_signal(0)
        calls = []
        cleanup = create_effect(lambda: calls.append(s()))
        set_s(1)
        cleanup()
        set_s(2)
        assert calls == [0, 1]

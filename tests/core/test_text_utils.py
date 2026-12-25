"""测试跨平台文本簇处理工具 (text_utils)

覆盖：
1. is_emoji_base - emoji 基础字符判断
2. split_into_clusters - 文本簇拆分（keycap/flag/ZWJ/变体选择符/肤色修饰）
3. get_cluster_boundaries - 光标边界计算
4. snap_to_cluster_boundary - 光标对齐到簇边界
5. find_prev_cluster_boundary / find_next_cluster_boundary - 前后簇边界查找
6. find_emoji_font - emoji 字体查找
7. 边界条件与组合场景
"""

import pytest

from lyncui.core.text_utils import (
    EMOJI_CAPABLE_FONTS,
    expand_cluster_widths,
    find_emoji_font,
    find_next_cluster_boundary,
    find_prev_cluster_boundary,
    get_cluster_boundaries,
    is_emoji_base,
    snap_to_cluster_boundary,
    split_into_clusters,
)

# ==================== is_emoji_base ====================

_EMOJI_TRUE = [
    # (codepoint, description)
    (0x1F600, "Emoticons start 😀"),
    (0x1F64F, "Emoticons end 🙏"),
    (0x1F300, "Misc Symbols Pictographs start 🌀"),
    (0x1F5FF, "Misc Symbols Pictographs end 🗿"),
    (0x1F680, "Transport Map start 🚀"),
    (0x1F6FF, "Transport Map end"),
    (0x1F900, "Supplemental Symbols start 🤠"),
    (0x1F9FF, "Supplemental Symbols end"),
    (0x1F1E6, "Regional Indicators start 🇦"),
    (0x1F1FF, "Regional Indicators end 🇿"),
    (0x2600, "Misc Symbols start ☀"),
    (0x26FF, "Misc Symbols end"),
    (0x2700, "Dingbats start"),
    (0x27BF, "Dingbats end"),
    (0x00A9, "Copyright ©"),
    (0x00AE, "Registered ®"),
    (0x1F3FB, "Skin tone light"),
    (0x1F3FF, "Skin tone dark"),
    (0x1FA00, "Chess Symbols start"),
    (0x1FA6F, "Chess Symbols end"),
    (0x1FA70, "Symbols Extended-A start 🩰"),
    (0x1FAFF, "Symbols Extended-A end"),
    (0x1F000, "Mahjong Tiles start"),
    (0x1F02F, "Mahjong Tiles end"),
    (0x1F0A0, "Playing Cards start"),
    (0x1F0FF, "Playing Cards end"),
    (0x1F100, "Enclosed Alphanumeric start"),
    (0x1F1AD, "Enclosed Alphanumeric end"),
    (0x203C, "Other emoji ‼"),
    (0x3299, "Other emoji ㊙"),
    (0x2B50, "Other emoji ⭐"),
    (0x3030, "Other emoji 〰"),
    (0x3297, "Other emoji ㊗"),
]

_EMOJI_FALSE = [
    (ord("A"), "ASCII 'A'"),
    (ord("0"), "ASCII '0'"),
    (ord(" "), "ASCII space"),
    (0x4E2D, "CJK 中"),
    (0x597D, "CJK 好"),
    (0xFE0F, "Variation Selector FE0F"),
    (0xFE0E, "Variation Selector FE0E"),
    (0x200D, "ZWJ"),
    (0x1F030, "Gap: Mahjong-PlayingCards"),
    (0x1F09F, "Gap: before Playing Cards"),
    (0x1F1AE, "Gap: EnclosedAlpha-Regional"),
    (0x1F1E5, "Gap: before Regional Indicators"),
    (0x1F200, "Gap: after Regional Indicators"),
    (0x1F2FF, "Gap: Regional-MiscPictographs"),
    (0x1F650, "Gap: Transport-Supplemental"),
    (0x1F700, "Gap: Transport-Supplemental"),
    (0x1FB00, "Gap: after Extended-A"),
    (0x00AF, "Gap: after ©®"),
    (0x00A8, "Gap: before ©"),
    (0x203B, "Gap: before other emoji range"),
    (0x329A, "Gap: after other emoji range"),
]


class TestIsEmojiBase:
    @pytest.mark.parametrize("cp,desc", _EMOJI_TRUE, ids=[d for _, d in _EMOJI_TRUE])
    def test_emoji_base_true(self, cp, desc):
        assert is_emoji_base(cp) is True

    @pytest.mark.parametrize("cp,desc", _EMOJI_FALSE, ids=[d for _, d in _EMOJI_FALSE])
    def test_emoji_base_false(self, cp, desc):
        assert is_emoji_base(cp) is False


# ==================== split_into_clusters ====================


class TestSplitIntoClusters:
    # --- 基础 ---

    def test_empty_text(self):
        assert split_into_clusters("") == []

    def test_single_ascii_char(self):
        result = split_into_clusters("A")
        assert result == [("text", "A")]

    def test_pure_ascii(self):
        # 每个普通字符独立成簇
        result = split_into_clusters("Hello")
        assert len(result) == 5
        assert all(t == "text" for t, _ in result)
        assert "".join(s for _, s in result) == "Hello"

    def test_pure_cjk(self):
        # 每个普通字符独立成簇
        result = split_into_clusters("你好世界")
        assert len(result) == 4
        assert all(t == "text" for t, _ in result)
        assert "".join(s for _, s in result) == "你好世界"

    def test_mixed_text_no_emoji(self):
        result = split_into_clusters("Hello你好")
        assert all(t == "text" for t, _ in result)
        assert "".join(s for _, s in result) == "Hello你好"

    # --- Keycap 序列 ---

    def test_keycap_1(self):
        # 1️⃣ = '1' + FE0F + 20E3
        text = "1\ufe0f\u20e3"
        result = split_into_clusters(text)
        assert len(result) == 1
        assert result[0] == ("emoji", text)

    def test_keycap_hash(self):
        # #️⃣ = '#' + FE0F + 20E3
        text = "#\ufe0f\u20e3"
        result = split_into_clusters(text)
        assert len(result) == 1
        assert result[0] == ("emoji", text)

    def test_keycap_asterisk(self):
        # *️⃣ = '*' + FE0F + 20E3
        text = "*\ufe0f\u20e3"
        result = split_into_clusters(text)
        assert len(result) == 1
        assert result[0] == ("emoji", text)

    def test_keycap_without_fe0f(self):
        # 1 + 20E3 (无 FE0F)
        text = "1\u20e3"
        result = split_into_clusters(text)
        assert len(result) == 1
        assert result[0] == ("emoji", text)

    def test_keycap_with_surrounding_text(self):
        # "A1️⃣B" → [('text','A'), ('emoji','1️⃣'), ('text','B')]
        keycap = "1\ufe0f\u20e3"
        text = f"A{keycap}B"
        result = split_into_clusters(text)
        assert result == [("text", "A"), ("emoji", keycap), ("text", "B")]

    def test_keycap_0_to_9(self):
        for d in "0123456789":
            keycap = d + "\ufe0f\u20e3"
            result = split_into_clusters(keycap)
            assert len(result) == 1, f"Keycap {d}️⃣ should be one cluster"
            assert result[0][0] == "emoji"

    # --- Flag 序列 ---

    def test_flag_china(self):
        # 🇨🇳 = regional_indicator_C + regional_indicator_N
        text = "\U0001f1e8\U0001f1f3"
        result = split_into_clusters(text)
        assert len(result) == 1
        assert result[0] == ("emoji", text)

    def test_flag_us(self):
        text = "\U0001f1fa\U0001f1f8"
        result = split_into_clusters(text)
        assert len(result) == 1
        assert result[0] == ("emoji", text)

    def test_single_regional_indicator(self):
        text = "\U0001f1e8"
        result = split_into_clusters(text)
        assert len(result) == 1
        assert result[0][0] == "emoji"

    # --- 变体选择符 ---

    def test_emoji_with_fe0f(self):
        # ❤️ = ❤ + FE0F
        text = "\u2764\ufe0f"
        result = split_into_clusters(text)
        assert len(result) == 1
        assert result[0] == ("emoji", text)

    def test_emoji_base_alone(self):
        # ❤ without FE0F is still an emoji
        text = "\u2764"
        result = split_into_clusters(text)
        assert len(result) == 1
        assert result[0][0] == "emoji"

    # --- 肤色修饰 ---

    def test_skin_tone_modifier(self):
        # 👋🏻 = 👋 + FE0F + skin_tone_light
        text = "\U0001f44b\ufe0f\U0001f3fb"
        result = split_into_clusters(text)
        assert len(result) == 1
        assert result[0] == ("emoji", text)

    def test_skin_tone_without_fe0f(self):
        # 👋 + skin_tone (no FE0F)
        text = "\U0001f44b\U0001f3fb"
        result = split_into_clusters(text)
        assert len(result) == 1
        assert result[0][0] == "emoji"

    # --- ZWJ 序列 ---

    def test_zwj_family(self):
        # 👨‍👩‍👧 = 👨 + ZWJ + 👩 + ZWJ + 👧
        text = "\U0001f468\u200d\U0001f469\u200d\U0001f467"
        result = split_into_clusters(text)
        assert len(result) == 1
        assert result[0] == ("emoji", text)

    def test_zwj_with_skin_tone(self):
        # 👩🏻‍❤️‍👨🏼 = complex ZWJ with skin tones
        text = "\U0001f469\U0001f3fb\u200d\u2764\ufe0f\u200d\U0001f468\U0001f3fc"
        result = split_into_clusters(text)
        assert len(result) == 1
        assert result[0][0] == "emoji"

    # --- 普通字符后跟 FE0F ---

    def test_regular_char_with_fe0f(self):
        # A + FE0F → emoji cluster
        text = "A\ufe0f"
        result = split_into_clusters(text)
        assert len(result) == 1
        assert result[0] == ("emoji", text)

    # --- 孤立控制字符 ---

    def test_isolated_fe0f(self):
        result = split_into_clusters("\ufe0f")
        assert len(result) == 1
        assert result[0] == ("text", "\ufe0f")

    def test_isolated_zwj(self):
        result = split_into_clusters("\u200d")
        assert len(result) == 1
        assert result[0] == ("text", "\u200d")

    def test_isolated_combining_keycap(self):
        # U+20E3 在 0x203C-0x3299 范围内，is_emoji_base 返回 True
        result = split_into_clusters("\u20e3")
        assert len(result) == 1
        assert result[0] == ("emoji", "\u20e3")

    # --- 混合场景 ---

    def test_mixed_emoji_and_text(self):
        # "1️⃣你好" → keycap + 每个CJK字符独立成簇
        keycap = "1\ufe0f\u20e3"
        text = f"{keycap}你好"
        result = split_into_clusters(text)
        assert result[0] == ("emoji", keycap)
        assert all(t == "text" for t, _ in result[1:])
        assert "".join(s for _, s in result) == text

    def test_multiple_emojis_with_text(self):
        # "Hi😀Bye🎉Ok" → 每个普通字符独立成簇
        text = "Hi\U0001f600Bye\U0001f389Ok"
        result = split_into_clusters(text)
        # 找到 emoji 簇
        emoji_indices = [i for i, (t, _) in enumerate(result) if t == "emoji"]
        assert result[emoji_indices[0]] == ("emoji", "\U0001f600")
        assert result[emoji_indices[1]] == ("emoji", "\U0001f389")
        assert "".join(s for _, s in result) == text

    def test_reconstruction(self):
        """所有簇拼接后应等于原文"""
        texts = [
            "",
            "Hello",
            "1\ufe0f\u20e3",
            "\U0001f1e8\U0001f1f3",
            "\U0001f468\u200d\U0001f469\u200d\U0001f467",
            "测试1\ufe0f\u20e3emoji\U0001f600结束",
            "A\ufe0fB",
        ]
        for text in texts:
            result = split_into_clusters(text)
            reconstructed = "".join(seg[1] for seg in result)
            assert reconstructed == text, f"Reconstruction failed for: {text!r}"

    def test_demo_text_keycaps(self):
        """测试 demo_text.py 中实际使用的 keycap 序列"""
        for i in range(1, 10):
            keycap = f"{i}\ufe0f\u20e3"
            result = split_into_clusters(keycap)
            assert len(result) == 1, f"Keycap {keycap} should be one cluster"
            assert result[0][0] == "emoji"


# ==================== get_cluster_boundaries ====================


class TestGetClusterBoundaries:
    def test_empty_text(self):
        assert get_cluster_boundaries("") == (0,)

    def test_single_char(self):
        assert get_cluster_boundaries("A") == (0, 1)

    def test_pure_text(self):
        assert get_cluster_boundaries("ABC") == (0, 1, 2, 3)

    def test_keycap_emoji(self):
        # "1️⃣" = 3 code points, one cluster
        text = "1\ufe0f\u20e3"
        assert get_cluster_boundaries(text) == (0, 3)

    def test_keycap_with_text(self):
        # "1️⃣AB" → [0, 3, 4, 5]
        text = "1\ufe0f\u20e3AB"
        assert get_cluster_boundaries(text) == (0, 3, 4, 5)

    def test_flag_emoji(self):
        # 🇨🇳 = 2 code points, one cluster
        text = "\U0001f1e8\U0001f1f3"
        assert get_cluster_boundaries(text) == (0, 2)

    def test_zwj_sequence(self):
        # 👨‍👩‍👧 = 5 code points, one cluster
        text = "\U0001f468\u200d\U0001f469\u200d\U0001f467"
        assert get_cluster_boundaries(text) == (0, 5)

    def test_mixed_keycap_and_cjk(self):
        # "1️⃣你好" → [0, 3, 4, 5]
        text = "1\ufe0f\u20e3你好"
        assert get_cluster_boundaries(text) == (0, 3, 4, 5)

    def test_multiple_emojis(self):
        # "😀😁" → [0, 1, 2]
        text = "\U0001f600\U0001f601"
        assert get_cluster_boundaries(text) == (0, 1, 2)

    def test_boundaries_always_start_with_zero(self):
        for text in ["", "A", "1\ufe0f\u20e3", "\U0001f1e8\U0001f1f3你好"]:
            boundaries = get_cluster_boundaries(text)
            assert boundaries[0] == 0

    def test_boundaries_end_with_text_length(self):
        for text in ["", "A", "1\ufe0f\u20e3", "\U0001f1e8\U0001f1f3你好"]:
            boundaries = get_cluster_boundaries(text)
            assert boundaries[-1] == len(text)


# ==================== snap_to_cluster_boundary ====================


class TestSnapToClusterBoundary:
    def test_exact_boundary(self):
        boundaries = [0, 3, 4, 5]
        assert snap_to_cluster_boundary(0, boundaries) == 0
        assert snap_to_cluster_boundary(3, boundaries) == 3
        assert snap_to_cluster_boundary(5, boundaries) == 5

    def test_snap_to_nearest_before(self):
        boundaries = [0, 3, 4, 5]
        # pos=1 is closer to 0 than to 3
        assert snap_to_cluster_boundary(1, boundaries) == 0

    def test_snap_to_nearest_after(self):
        boundaries = [0, 3, 4, 5]
        # pos=2 is closer to 3 than to 0
        assert snap_to_cluster_boundary(2, boundaries) == 3

    def test_snap_midpoint_rounds_to_lower(self):
        boundaries = [0, 4]
        # midpoint=2, equal distance, snaps to lower (0)
        assert snap_to_cluster_boundary(2, boundaries) == 0

    def test_empty_boundaries(self):
        assert snap_to_cluster_boundary(5, []) == 5

    def test_single_boundary(self):
        assert snap_to_cluster_boundary(0, [0]) == 0

    def test_keycap_emoji_snap(self):
        # "1️⃣你好" boundaries: [0, 3, 4, 5]
        text = "1\ufe0f\u20e3你好"
        boundaries = get_cluster_boundaries(text)
        # pos=1 (inside keycap) → snap to 0 or 3
        assert snap_to_cluster_boundary(1, boundaries) == 0
        # pos=2 (inside keycap) → snap to 3
        assert snap_to_cluster_boundary(2, boundaries) == 3


# ==================== expand_cluster_widths ====================


class TestExpandClusterWidths:
    """簇级 (width, utf16_length) → 字符级累积宽度展开"""

    def test_ascii_identity(self):
        # 每个字符一个簇：等价于逐字符累积
        result = expand_cluster_widths("abc", [(10, 1), (20, 1), (30, 1)])
        assert result == [0.0, 10.0, 30.0, 60.0]
        assert len(result) == len("abc") + 1

    def test_keycap_cluster_expands_to_code_points(self):
        # "1️⃣" = 3 码点（'1' + FE0F + 20E3），1 簇，宽度 25
        text = "1\ufe0f\u20e3"
        result = expand_cluster_widths(text, [(25.0, 3)])
        # 宽度增量只加在簇的最后一个码点上，簇内位置沿用 0
        assert result == [0.0, 0.0, 0.0, 25.0]
        assert len(result) == 4

    def test_keycap_in_line(self):
        # "1️⃣A" → 簇边界 [0, 3, 4]，keycap 宽 25，A 宽 10
        text = "1\ufe0f\u20e3A"
        result = expand_cluster_widths(text, [(25.0, 3), (10.0, 1)])
        assert result == [0.0, 0.0, 0.0, 25.0, 35.0]

    def test_surrogate_pair_utf16_length(self):
        # 旗帜 emoji 🇨🇳 = 2 码点、4 个 UTF-16 单元，1 簇宽 20
        text = "\U0001f1e8\U0001f1f3"
        result = expand_cluster_widths(text, [(20.0, 4)])
        # DWrite length 按 UTF-16 单元计（4），但展开后只有 2 个码点位置
        assert result == [0.0, 0.0, 20.0]
        assert len(result) == len(text) + 1

    def test_surrogate_pair_followed_by_char(self):
        text = "\U0001f1e8\U0001f1f3A"
        result = expand_cluster_widths(text, [(20.0, 4), (10.0, 1)])
        assert result == [0.0, 0.0, 20.0, 30.0]

    def test_real_world_text(self):
        # 真实场景："1️⃣  基础文本类型"
        text = "1\ufe0f\u20e3  基础文本类型"
        # 与 get_cluster_boundaries 的簇划分一致：keycap + 空格 + 空格 + 6 个汉字
        metrics = [(20.0, 3), (5.0, 1), (5.0, 1)]
        metrics += [(10.0, 1)] * 6
        result = expand_cluster_widths(text, metrics)
        assert len(result) == len(text) + 1
        # keycap 簇内位置沿用 0，簇尾累计 20
        assert result[0:4] == [0.0, 0.0, 0.0, 20.0]
        # 末尾累积到总宽
        assert result[-1] == 20.0 + 5.0 + 5.0 + 10.0 * 6

    def test_short_metrics_padded(self):
        # 防御：度量缺失时用最后一个宽度补齐，长度仍为 len(text) + 1
        result = expand_cluster_widths("abcd", [(10.0, 1)])
        assert result == [0.0, 10.0, 10.0, 10.0, 10.0]
        assert len(result) == 5

    def test_empty_text(self):
        assert expand_cluster_widths("", []) == [0.0]

    def test_widths_monotonic(self):
        # 展开结果必须单调不减（光标定位依赖该性质）
        text = "1\ufe0f\u20e3A"
        result = expand_cluster_widths(text, [(25.0, 3), (10.0, 1)])
        assert all(result[i] <= result[i + 1] for i in range(len(result) - 1))


# ==================== find_prev/next_cluster_boundary ====================


class TestFindPrevClusterBoundary:
    def test_at_start(self):
        assert find_prev_cluster_boundary("ABC", 0) == 0

    def test_at_end(self):
        assert find_prev_cluster_boundary("ABC", 3) == 2

    def test_middle_of_text(self):
        assert find_prev_cluster_boundary("ABC", 2) == 1

    def test_inside_keycap(self):
        # "1️⃣A" → cursor at pos 2 (inside keycap) → prev boundary is 0
        text = "1\ufe0f\u20e3A"
        assert find_prev_cluster_boundary(text, 2) == 0

    def test_after_keycap(self):
        # "1️⃣A" → cursor at pos 3 (after keycap) → prev boundary is 0 (keycap start)
        text = "1\ufe0f\u20e3A"
        assert find_prev_cluster_boundary(text, 3) == 0

    def test_empty_text(self):
        assert find_prev_cluster_boundary("", 0) == 0

    def test_negative_pos(self):
        assert find_prev_cluster_boundary("ABC", -1) == 0


class TestFindNextClusterBoundary:
    def test_at_end(self):
        assert find_next_cluster_boundary("ABC", 3) == 3

    def test_at_start(self):
        assert find_next_cluster_boundary("ABC", 0) == 1

    def test_middle_of_text(self):
        assert find_next_cluster_boundary("ABC", 1) == 2

    def test_inside_keycap(self):
        # "A1️⃣B" → cursor at pos 1 (inside keycap) → next boundary is 4
        text = "A1\ufe0f\u20e3B"
        assert find_next_cluster_boundary(text, 1) == 4

    def test_before_keycap(self):
        # "1️⃣A" → cursor at pos 0 → next boundary is 3
        text = "1\ufe0f\u20e3A"
        assert find_next_cluster_boundary(text, 0) == 3

    def test_empty_text(self):
        assert find_next_cluster_boundary("", 0) == 0

    def test_beyond_end(self):
        assert find_next_cluster_boundary("ABC", 10) == 3


# ==================== find_emoji_font ====================


class TestFindEmojiFont:
    def test_finds_emoji_font_in_chain(self):
        chain = ("Microsoft YaHei", "Segoe UI Emoji", "Arial")
        assert find_emoji_font(chain, "Consolas") == "Segoe UI Emoji"

    def test_primary_is_emoji_font(self):
        chain = ("Arial",)
        assert find_emoji_font(chain, "Segoe UI Emoji") == "Segoe UI Emoji"

    def test_no_emoji_font_falls_back(self):
        chain = ("Arial", "SimSun")
        assert find_emoji_font(chain, "Consolas") == "Arial"

    def test_empty_chain_with_emoji_primary(self):
        assert find_emoji_font((), "Segoe UI Emoji") == "Segoe UI Emoji"

    def test_empty_chain_no_emoji_primary(self):
        assert find_emoji_font((), "Consolas") == "Consolas"

    def test_emoji_capable_fonts_set(self):
        assert "Segoe UI Emoji" in EMOJI_CAPABLE_FONTS
        assert "Apple Color Emoji" in EMOJI_CAPABLE_FONTS
        assert "Noto Color Emoji" in EMOJI_CAPABLE_FONTS
        assert "Segoe UI Symbol" in EMOJI_CAPABLE_FONTS

    def test_cache_hit_returns_same_result(self):
        """lru_cache 缓存命中时返回相同结果"""
        chain = ("Microsoft YaHei", "Segoe UI Emoji")
        result1 = find_emoji_font(chain, "Consolas")
        result2 = find_emoji_font(chain, "Consolas")
        assert result1 == result2 == "Segoe UI Emoji"

    def test_cache_info_available(self):
        """lru_cache 提供 cache_info"""
        assert hasattr(find_emoji_font, "cache_info")


# ==================== 集成/端到端场景 ====================


class TestIntegrationScenarios:
    def test_cursor_navigation_through_keycap(self):
        """模拟光标在 keycap 文本中左右移动"""
        text = "A1\ufe0f\u20e3B"
        # 光标在开头
        pos = 0
        # 右移一个簇 → 跳过 'A'
        pos = find_next_cluster_boundary(text, pos)
        assert pos == 1
        # 再右移 → 跳过整个 keycap (3 code points)
        pos = find_next_cluster_boundary(text, pos)
        assert pos == 4
        # 再右移 → 跳过 'B'
        pos = find_next_cluster_boundary(text, pos)
        assert pos == 5
        # 左移 → 回到 keycap 之前
        pos = find_prev_cluster_boundary(text, pos)
        assert pos == 4
        # 左移 → 回到 keycap 开头
        pos = find_prev_cluster_boundary(text, pos)
        assert pos == 1

    def test_backspace_deletes_whole_keycap(self):
        """模拟退格删除整个 keycap"""
        text = "1\ufe0f\u20e3AB"
        cursor = 3  # 光标在 keycap 之后
        prev = find_prev_cluster_boundary(text, cursor)
        assert prev == 0
        # 删除后文本应为 "AB"
        new_text = text[:prev] + text[cursor:]
        assert new_text == "AB"

    def test_delete_key_deletes_whole_keycap(self):
        """模拟 Delete 删除整个 keycap"""
        text = "A1\ufe0f\u20e3B"
        cursor = 1  # 光标在 keycap 之前
        next_b = find_next_cluster_boundary(text, cursor)
        assert next_b == 4
        # 删除后文本应为 "AB"
        new_text = text[:cursor] + text[next_b:]
        assert new_text == "AB"

    def test_selection_cannot_split_emoji(self):
        """选择范围不会落在 emoji 中间"""
        text = "1\ufe0f\u20e3你好"
        boundaries = get_cluster_boundaries(text)
        # 模拟点击 pos=1 (keycap 内部)
        start = snap_to_cluster_boundary(1, boundaries)
        assert start == 0  # 对齐到 keycap 开头
        # 模拟拖拽到 pos=2 (仍在 keycap 内部)
        end = snap_to_cluster_boundary(2, boundaries)
        assert end == 3  # 对齐到 keycap 结尾

    def test_zwj_sequence_as_single_unit(self):
        """ZWJ 序列作为整体"""
        text = "\U0001f468\u200d\U0001f469\u200d\U0001f467"
        boundaries = get_cluster_boundaries(text)
        assert boundaries == (0, 5)
        # 光标只能在 0 或 5
        assert snap_to_cluster_boundary(2, boundaries) == 0
        assert snap_to_cluster_boundary(3, boundaries) == 5

    def test_flag_as_single_unit(self):
        """Flag 序列作为整体"""
        text = "\U0001f1e8\U0001f1f3"
        boundaries = get_cluster_boundaries(text)
        assert boundaries == (0, 2)
        # pos=1 等距，snap 到较低的 0
        assert snap_to_cluster_boundary(1, boundaries) == 0

    def test_real_world_text(self):
        """真实场景：demo_text.py 中的标题文本"""
        # "1️⃣  基础文本类型"
        text = "1\ufe0f\u20e3  基础文本类型"
        result = split_into_clusters(text)
        # 第一个簇是 keycap
        assert result[0][0] == "emoji"
        assert result[0][1] == "1\ufe0f\u20e3"
        # 拼接还原
        reconstructed = "".join(seg[1] for seg in result)
        assert reconstructed == text
        # 光标边界
        boundaries = get_cluster_boundaries(text)
        assert boundaries[0] == 0
        assert boundaries[1] == 3  # keycap 后


# ==================== lru_cache 测试 ====================


class TestClusterBoundariesCache:
    """测试 get_cluster_boundaries 的 lru_cache 行为"""

    def test_same_text_returns_same_object(self):
        """缓存命中时返回同一个 tuple 对象"""
        text = "Hello世界"
        result1 = get_cluster_boundaries(text)
        result2 = get_cluster_boundaries(text)
        assert result1 is result2  # 同一对象引用

    def test_different_text_returns_different_result(self):
        """不同文本返回不同结果"""
        r1 = get_cluster_boundaries("ABC")
        r2 = get_cluster_boundaries("AB")
        assert r1 != r2

    def test_result_is_tuple(self):
        """返回类型为 tuple"""
        result = get_cluster_boundaries("test")
        assert isinstance(result, tuple)

    def test_cache_info_available(self):
        """lru_cache 提供 cache_info"""
        assert hasattr(get_cluster_boundaries, "cache_info")


# ==================== bisect 替换后的边界测试 ====================


class TestBisectEdgeCases:
    """测试 bisect 替换手写二分查找后的边界情况"""

    def test_snap_position_exactly_on_boundary(self):
        """位置恰好在边界上"""
        boundaries = (0, 3, 5, 8)
        assert snap_to_cluster_boundary(3, boundaries) == 3
        assert snap_to_cluster_boundary(0, boundaries) == 0
        assert snap_to_cluster_boundary(8, boundaries) == 8

    def test_snap_position_between_two_boundaries(self):
        """位置在两个边界正中间，snap 到较低的"""
        boundaries = (0, 10)
        assert snap_to_cluster_boundary(5, boundaries) == 0

    def test_snap_position_just_past_boundary(self):
        """位置刚过边界，snap 到较高边界"""
        boundaries = (0, 10)
        assert snap_to_cluster_boundary(6, boundaries) == 10

    def test_find_prev_at_start(self):
        """在文本开头无法再往前"""
        assert find_prev_cluster_boundary("ABC", 0) == 0

    def test_find_next_at_end(self):
        """在文本末尾无法再往后"""
        assert find_next_cluster_boundary("ABC", 3) == 3

    def test_find_prev_normal(self):
        """正常向前移动一个簇"""
        assert find_prev_cluster_boundary("ABC", 2) == 1

    def test_find_next_normal(self):
        """正常向后移动一个簇"""
        assert find_next_cluster_boundary("ABC", 1) == 2

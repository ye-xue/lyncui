"""可移植键（Key / HotkeyModifiers）与全局快捷键注册契约测试。"""

from lyncui.platform import HotkeyModifiers, HotkeySpec, Key


class TestKeyEnum:
    def test_win32_alignment(self):
        """数值为 Win32 VK（实现细节：保证 Windows 后端零转换）。"""
        assert int(Key.A) == 0x41
        assert int(Key.F9) == 0x78
        assert int(Key.ENTER) == 0x0D

    def test_int_lookup(self):
        assert Key(0x78) is Key.F9

    def test_members_cover_common_keys(self):
        for name in ("A", "Z", "DIGIT_0", "DIGIT_9", "F1", "F24", "ARROW_LEFT", "ESCAPE", "SPACE"):
            assert hasattr(Key, name), name


class TestHotkeyModifiers:
    def test_win32_alignment(self):
        assert int(HotkeyModifiers.ALT) == 0x1
        assert int(HotkeyModifiers.CONTROL) == 0x2
        assert int(HotkeyModifiers.SHIFT) == 0x4
        assert int(HotkeyModifiers.WIN) == 0x8

    def test_combination(self):
        combo = HotkeyModifiers.CONTROL | HotkeyModifiers.SHIFT
        assert int(combo) == 0x6

    def test_none_is_zero(self):
        assert int(HotkeyModifiers.NONE) == 0


class TestHotkeySpec:
    def test_portable_key_and_vk_alias(self):
        spec = HotkeySpec(id=1, modifiers=int(HotkeyModifiers.CONTROL), key=Key.F9)
        assert spec.key == Key.F9
        assert isinstance(spec.key, Key)
        assert spec.vk == 0x78

    def test_int_key_normalized_via_vk(self):
        spec = HotkeySpec(id=1, modifiers=0, key=0x78)
        assert spec.vk == 0x78


class TestHeadlessHotkeyRegistration:
    def test_register_with_portable_key(self):
        from lyncui.platform.headless import HeadlessHotkeys

        hotkeys = HeadlessHotkeys()
        triggered = []
        registered = hotkeys.register(
            1,
            HotkeyModifiers.CONTROL | HotkeyModifiers.SHIFT,
            Key.F9,
            lambda: triggered.append(1),
        )
        assert registered is True
        assert hotkeys.is_registered(1) is True
        assert hotkeys.trigger(1) is True
        assert triggered == [1]
        assert hotkeys._hotkeys[1].key == Key.F9

    def test_register_accepts_int_key(self):
        from lyncui.platform.headless import HeadlessHotkeys

        hotkeys = HeadlessHotkeys()
        assert hotkeys.register(2, 0, 0x78, lambda: None) is True
        assert hotkeys._hotkeys[2].vk == 0x78

    def test_unregister_unknown_id(self):
        from lyncui.platform.headless import HeadlessHotkeys

        hotkeys = HeadlessHotkeys()
        assert hotkeys.unregister(999) is False

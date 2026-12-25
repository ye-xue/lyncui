"""平台 hints 读取语义测试（程序化覆盖 > 环境变量 > 默认值）。"""

import pytest

from lyncui.platform import hints


@pytest.fixture(autouse=True)
def _clean_hints():
    hints.reset_hints()
    yield
    hints.reset_hints()


def test_env_fallback(monkeypatch):
    monkeypatch.setenv(hints.BACKEND, "headless")
    assert hints.get_hint(hints.BACKEND) == "headless"


def test_programmatic_override(monkeypatch):
    monkeypatch.setenv(hints.BACKEND, "headless")
    hints.set_hint(hints.BACKEND, "windows")
    assert hints.get_hint(hints.BACKEND) == "windows"


def test_clear_override_falls_back_to_env(monkeypatch):
    monkeypatch.setenv(hints.BACKEND, "headless")
    hints.set_hint(hints.BACKEND, "windows")
    hints.set_hint(hints.BACKEND, None)
    assert hints.get_hint(hints.BACKEND) == "headless"


def test_missing_hint_is_none(monkeypatch):
    monkeypatch.delenv(hints.BACKEND, raising=False)
    assert hints.get_hint(hints.BACKEND) is None
    assert hints.get_normalized_hint(hints.BACKEND) == ""


def test_normalized_hint(monkeypatch):
    monkeypatch.setenv(hints.BACKEND, "  HEADLESS , Windows ")
    assert hints.get_normalized_hint(hints.BACKEND) == "headless , windows"


def test_choice_default():
    assert hints.get_choice(hints.RENDERER, ("auto", "dcomp", "d2d"), "auto") == "auto"


def test_choice_valid(monkeypatch):
    monkeypatch.setenv(hints.RENDERER, " D2D ")
    assert hints.get_choice(hints.RENDERER, ("auto", "d2d"), "auto") == "d2d"


def test_choice_invalid(monkeypatch):
    monkeypatch.setenv(hints.RENDERER, "bogus")
    with pytest.raises(ValueError, match="Unknown LYNCUI_RENDERER"):
        hints.get_choice(hints.RENDERER, ("auto", "d2d"), "auto")


def test_reset_hints(monkeypatch):
    monkeypatch.delenv(hints.RENDERER, raising=False)
    hints.set_hint(hints.RENDERER, "d2d")
    hints.reset_hints()
    assert hints.get_hint(hints.RENDERER) is None


def test_bitmap_cache_default_enabled(monkeypatch):
    monkeypatch.delenv(hints.BITMAP_CACHE, raising=False)
    assert hints.bitmap_cache_enabled() is True


@pytest.mark.parametrize("value, expected", [("1", True), ("0", False)])
def test_bitmap_cache_switch(monkeypatch, value, expected):
    monkeypatch.setenv(hints.BITMAP_CACHE, value)
    assert hints.bitmap_cache_enabled() is expected


def test_bitmap_cache_programmatic_override(monkeypatch):
    monkeypatch.setenv(hints.BITMAP_CACHE, "1")
    hints.set_hint(hints.BITMAP_CACHE, "0")
    assert hints.bitmap_cache_enabled() is False


def test_bitmap_cache_invalid_value(monkeypatch):
    monkeypatch.setenv(hints.BITMAP_CACHE, "yes")
    with pytest.raises(ValueError, match="Unknown LYNCUI_BITMAP_CACHE"):
        hints.bitmap_cache_enabled()

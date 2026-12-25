"""Statistic / StatisticCountdown 测试。"""

import time
from datetime import datetime, timedelta
from unittest.mock import MagicMock

import pytest

from lyncui.core import Color
from lyncui.ui import BoxConstraints, Statistic, StatisticCountdown, Text
from lyncui.ui._metrics import statistic_metrics
from lyncui.ui.display.statistic import format_countdown, format_statistic_value


class _MockRoot:
    _is_window = True

    def __init__(self):
        self.animation_manager = MagicMock()
        self.timer_manager = MagicMock()
        self.timer_manager.set_interval.return_value = 42
        self.focus_manager = MagicMock()
        self.wm = MagicMock()
        self.hwnd = 12345

    def __bool__(self):
        return True


class TestFormatValue:
    def test_default_precision(self):
        assert format_statistic_value(1234.567) == "1,235"

    def test_precision(self):
        assert format_statistic_value(1234.567, 2) == "1,234.57"
        assert format_statistic_value(1234, 2) == "1,234.00"

    def test_negative_and_zero(self):
        assert format_statistic_value(-1234.5, 0) == "-1,235"
        assert format_statistic_value(0) == "0"
        assert format_statistic_value(-0.1, 0) == "0"

    def test_custom_separators(self):
        assert format_statistic_value(1234567.89, 2, " ", ",") == "1 234 567,89"

    def test_no_grouping(self):
        assert format_statistic_value(1234567, 0, "") == "1234567"

    def test_huge_number(self):
        assert format_statistic_value(1234567890123) == "1,234,567,890,123"

    def test_string_value(self):
        assert format_statistic_value("89.5%") == "90"
        assert format_statistic_value("abc") == "abc"

    def test_precision_none_keeps(self):
        assert format_statistic_value(12.3456, None) == "12.3456"

    def test_bool_passthrough(self):
        assert format_statistic_value(True) == "True"


class TestFormatCountdown:
    def test_default(self):
        assert format_countdown(3661) == "01:01:01"

    def test_zero(self):
        assert format_countdown(0) == "00:00:00"
        assert format_countdown(-5) == "00:00:00"

    def test_days(self):
        assert format_countdown(90061, "D 天 H:mm:ss") == "1 天 1:01:01"

    def test_millis(self):
        assert format_countdown(1.234, "s.SSS") == "1.234"

    def test_unpadded(self):
        assert format_countdown(65.0, "H:m:s") == "0:1:5"


class TestStatistic:
    def test_defaults(self):
        s = Statistic()
        assert s.title == ""
        assert s.value == 0
        assert s.precision == 0
        assert s.loading is False
        assert s.prefix is None and s.suffix is None

    def test_value_text(self):
        s = Statistic(title="销售额", value=126560, prefix="¥", suffix="元")
        texts = [w for w in s._managed if isinstance(w, Text)]
        assert any(w.text == "¥" for w in texts)
        assert any(w.text == "126,560" for w in texts)
        assert any(w.text == "元" for w in texts)

    def test_value_update(self):
        s = Statistic(value=1)
        s.value = 1000
        assert s._value_widget.text == "1,000"

    def test_formatter(self):
        s = Statistic(value=42, formatter=lambda v: f"#{v}")
        assert s._value_widget.text == "#42"

    def test_precision_validation(self):
        with pytest.raises(ValueError):
            Statistic(precision=-1)
        with pytest.raises(ValueError):
            Statistic(precision=True)

    def test_component_prefix(self):
        icon = Text(text="♦")
        s = Statistic(prefix=icon, value=5)
        assert icon.parent is s

    def test_affix_font_matches_value(self):
        s = Statistic(value=126560.5, precision=2, prefix="¥", suffix="%")
        assert s._prefix_widget.font_size == s._value_widget.font_size
        assert s._suffix_widget.font_size == s._value_widget.font_size

    def test_affix_follows_value_font_size_override(self):
        s = Statistic(value=1, prefix="¥", suffix="%", value_font_size=40)
        assert s._prefix_widget.font_size == 40
        assert s._suffix_widget.font_size == 40
        s.value_font_size = 30
        assert s._prefix_widget.font_size == 30
        assert s._suffix_widget.font_size == 30

    def test_affix_aligned_with_value_baseline(self):
        s = Statistic(value=126560.5, precision=2, prefix="¥", suffix="%")
        s.layout(BoxConstraints(0, 600, 0, 600))
        value_bottom = s._value_widget.offset_y + s._value_widget.height
        for widget in (s._prefix_widget, s._suffix_widget):
            assert widget.offset_y + widget.height == pytest.approx(value_bottom)

    def test_user_component_affix_keeps_own_style(self):
        prefix = Text(text="¥", font_size=10)
        s = Statistic(value=1, prefix=prefix, value_font_size=40)
        s.value_font_size = 50
        assert prefix.font_size == 10

    def test_layout(self):
        s = Statistic(title="标题", value=100, prefix="$", suffix="USD")
        w, h = s.layout(BoxConstraints(0, 600, 0, 600))
        assert w > 0 and h > 0
        # 值文本在标题下方
        assert s._value_widget.offset_y > s._title_widget.offset_y

    def test_value_font_size_override(self):
        s = Statistic(value=1, value_font_size=40)
        assert s._value_widget.font_size == 40
        metrics = statistic_metrics()
        assert Statistic(value=1)._value_widget.font_size == metrics["value_font_size"]

    def test_value_color(self):
        s = Statistic(value=1, value_color="#ff0000")
        assert s.value_color == Color.from_hex("#ff0000")

    def test_large_number_metrics(self):
        s = Statistic(title="t", value=1)
        metrics = statistic_metrics()
        assert s._title_widget.font_size == metrics["title_font_size"]


class TestStatisticLoading:
    def test_loading_uses_skeleton(self):
        s = Statistic(loading=True)
        w, h = s.layout(BoxConstraints(0, 600, 0, 600))
        assert s._skeleton is not None
        assert w == 600
        assert h > 0

    def test_loading_toggle(self):
        s = Statistic(value=5)
        s.loading = True
        assert s._skeleton is not None
        assert s._value_widget is None
        s.loading = False
        assert s._skeleton is None
        assert s._value_widget is not None
        assert s._value_widget.text == "5"

    def test_loading_height_preserved(self):
        normal = Statistic(title="t", value=1)
        _, h_normal = normal.layout(BoxConstraints(0, 600, 0, 600))
        loading = Statistic(title="t", value=1, loading=True)
        _, h_loading = loading.layout(BoxConstraints(0, 600, 0, 600))
        assert abs(h_normal - h_loading) < 12


class TestCountdown:
    def test_initial_display(self):
        cd = StatisticCountdown(deadline=time.time() + 65)
        assert cd._display_value() in ("00:01:04", "00:01:05")

    def test_datetime_deadline(self):
        deadline = datetime.now() + timedelta(seconds=3600)
        cd = StatisticCountdown(deadline=deadline)
        assert cd.deadline == pytest.approx(deadline.timestamp())

    def test_invalid_deadline(self):
        with pytest.raises(ValueError):
            StatisticCountdown(deadline="2026-01-01")

    def test_format_property(self):
        cd = StatisticCountdown(deadline=time.time() + 65)
        cd.format = "s"
        assert cd._value_widget.text.isdigit()

    def test_timer_on_mount_and_tick(self):
        root = _MockRoot()
        finished = []
        cd = StatisticCountdown(deadline=time.time() + 100, on_finish=lambda: finished.append(1))
        cd.parent = root
        cd.on_mount()
        root.timer_manager.set_interval.assert_called_once()
        assert cd._interval_id == 42

        cd._deadline = time.time() - 1
        cd._tick()
        assert cd.remaining == 0
        assert cd._value_widget.text == "00:00:00"
        assert finished == [1]
        root.timer_manager.kill_timer.assert_called_with(42)
        # 再次 tick 不重复回调
        cd._tick()
        assert finished == [1]

    def test_unmount_kills_timer(self):
        root = _MockRoot()
        cd = StatisticCountdown(deadline=time.time() + 100)
        cd.parent = root
        cd.on_mount()
        cd.on_unmount()
        root.timer_manager.kill_timer.assert_called_with(42)
        assert cd._interval_id is None

    def test_already_expired_notifies_once(self):
        root = _MockRoot()
        finished = []
        cd = StatisticCountdown(deadline=time.time() - 10, on_finish=lambda: finished.append(1))
        cd.parent = root
        cd.on_mount()
        cd.on_mount()
        assert finished == [1]
        root.timer_manager.set_interval.assert_not_called()

    def test_deadline_change_restarts(self):
        root = _MockRoot()
        cd = StatisticCountdown(deadline=time.time() + 100)
        cd.parent = root
        cd.on_mount()
        cd.deadline = time.time() + 200
        assert root.timer_manager.kill_timer.called
        assert root.timer_manager.set_interval.call_count == 2

    def test_on_finish_replaceable(self):
        cd = StatisticCountdown(deadline=time.time() + 100)
        called = []
        cd.on_finish = lambda: called.append(1)
        cd._deadline = time.time() - 1
        cd._tick()
        assert called == [1]

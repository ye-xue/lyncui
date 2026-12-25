"""P2-4: ClickSynthesizer 独立单测

覆盖：同目标 DOWN/UP 合成 CLICK、跨目标不合成、双击/三击计数、
超过时间/距离阈值重置、空白按下（clear_down）不合成。
"""

from types import SimpleNamespace

from lyncui.core.events import EventType
from lyncui.ui.window.click_synthesizer import ClickSynthesizer


class _Target:
    pass


def _make():
    dispatched = []
    synth = ClickSynthesizer(dispatch=lambda event, target: dispatched.append((event, target)), source=lambda: 99)
    return synth, dispatched


def _mouse(x=10, y=10, button="left"):
    return SimpleNamespace(x=x, y=y, button=button, shift=False, ctrl=False)


class TestClickSynthesis:
    def test_same_target_emits_single_click(self):
        synth, dispatched = _make()
        target = _Target()

        synth.record_down("left", target)
        synth.synthesize(_mouse(), target)

        assert len(dispatched) == 1
        event, et = dispatched[0]
        assert event.type == EventType.MOUSE_CLICK
        assert event.mouse.click_count == 1
        assert event.source == 99
        assert et is target

    def test_cross_target_release_does_not_click(self):
        synth, dispatched = _make()
        a, b = _Target(), _Target()

        synth.record_down("left", a)
        synth.synthesize(_mouse(), b)

        assert dispatched == []

    def test_clear_down_does_not_click(self):
        synth, dispatched = _make()
        target = _Target()

        synth.record_down("left", target)
        synth.clear_down("left")
        synth.synthesize(_mouse(), target)

        assert dispatched == []

    def test_double_click_sequence(self, monkeypatch):
        import time as time_mod

        now = [1000.0]
        monkeypatch.setattr(time_mod, "time", lambda: now[0])

        synth, dispatched = _make()
        target = _Target()

        synth.record_down("left", target)
        synth.synthesize(_mouse(), target)
        now[0] += 0.1
        synth.record_down("left", target)
        synth.synthesize(_mouse(), target)

        types = [e.type for e, _ in dispatched]
        assert types == [EventType.MOUSE_CLICK, EventType.MOUSE_CLICK, EventType.MOUSE_DOUBLE_CLICK]
        assert dispatched[-1][0].mouse.click_count == 2

    def test_triple_click_resets_count(self, monkeypatch):
        import time as time_mod

        now = [1000.0]
        monkeypatch.setattr(time_mod, "time", lambda: now[0])

        synth, dispatched = _make()
        target = _Target()

        for _ in range(3):
            synth.record_down("left", target)
            synth.synthesize(_mouse(), target)
            now[0] += 0.1

        types = [e.type for e, _ in dispatched]
        assert types == [
            EventType.MOUSE_CLICK,
            EventType.MOUSE_CLICK,
            EventType.MOUSE_DOUBLE_CLICK,
            EventType.MOUSE_CLICK,
            EventType.MOUSE_TRIPLE_CLICK,
        ]

    def test_slow_clicks_reset_count(self, monkeypatch):
        import time as time_mod

        now = [1000.0]
        monkeypatch.setattr(time_mod, "time", lambda: now[0])

        synth, dispatched = _make()
        target = _Target()

        synth.record_down("left", target)
        synth.synthesize(_mouse(), target)
        now[0] += 1.0  # 超过 CLICK_INTERVAL
        synth.record_down("left", target)
        synth.synthesize(_mouse(), target)

        types = [e.type for e, _ in dispatched]
        assert types == [EventType.MOUSE_CLICK, EventType.MOUSE_CLICK]

    def test_distance_movement_resets_count(self, monkeypatch):
        import time as time_mod

        now = [1000.0]
        monkeypatch.setattr(time_mod, "time", lambda: now[0])

        synth, dispatched = _make()
        target = _Target()

        synth.record_down("left", target)
        synth.synthesize(_mouse(x=10, y=10), target)
        now[0] += 0.1
        synth.record_down("left", target)
        synth.synthesize(_mouse(x=10 + ClickSynthesizer.CLICK_DISTANCE + 1, y=10), target)

        types = [e.type for e, _ in dispatched]
        assert types == [EventType.MOUSE_CLICK, EventType.MOUSE_CLICK]

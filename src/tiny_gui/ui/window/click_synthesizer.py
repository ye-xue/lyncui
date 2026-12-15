"""鼠标点击合成器（P2-4 从 Window 抽取）

遵循 Web/Flutter 惯例，在 MOUSE_UP 后合成 CLICK / DOUBLE_CLICK / TRIPLE_CLICK：

1. 仅当 MOUSE_DOWN 与 MOUSE_UP 命中同一目标时才合成 CLICK
   （在 A 上按下、拖到 B 上释放 → 不产生点击；空白处按下 → 不产生点击）
2. 同一按钮、同一目标、同一位置（CLICK_DISTANCE 内）、间隔 < CLICK_INTERVAL
   → 累加点击计数
3. 计数到达 2 时额外触发 MOUSE_DOUBLE_CLICK
4. 计数到达 3+ 时额外触发 MOUSE_TRIPLE_CLICK 并重置

合成器不依赖 Window 类型：通过构造注入的 ``dispatch(event, target)`` 回调派发事件。
"""

from typing import Callable, Optional, Tuple

from ...core.events import EventType, MouseEvent, MouseInputEvent


class ClickSynthesizer:
    """点击合成器（有状态；需注入派发回调）"""

    CLICK_INTERVAL = 0.5  # 双击/三击判定间隔（秒）
    CLICK_DISTANCE = 5  # 同一位置判定距离（逻辑像素）

    def __init__(self, dispatch: Callable, source: Optional[Callable] = None):
        """
        Args:
            dispatch: 事件派发回调，签名 (event, target)
            source: 事件 source 获取回调（默认返回 None）
        """
        self._dispatch = dispatch
        self._source = source if source is not None else (lambda: None)
        self._click_count = 0
        self._last_click_time = 0.0
        self._last_click_pos: Tuple[float, float] = (0, 0)
        self._last_click_button = None
        self._last_click_target = None
        self._mouse_down_targets: dict = {}

    def record_down(self, button: str, target) -> None:
        """记录 MOUSE_DOWN 命中的目标（按按键区分，供一致性命中校验）"""
        self._mouse_down_targets[button] = target

    def clear_down(self, button: str) -> None:
        """清除按键的按下目标（空白区域按下）"""
        self._mouse_down_targets[button] = None

    def clear_all_down(self) -> None:
        """清空全部按键的按下目标（捕获丢失 / 窗口失焦）。"""
        self._mouse_down_targets.clear()

    def reset(self) -> None:
        """重置点击计数状态（目标切换/拖拽场景）"""
        self._click_count = 0
        self._last_click_target = None

    def synthesize(self, mouse_data, target) -> None:
        """在 MOUSE_UP 后尝试合成点击事件并派发"""
        from time import time

        # 按下/释放目标一致性校验（Web 语义：click 只在同一目标上产生）
        down_target = self._mouse_down_targets.get(mouse_data.button)
        if down_target is None or down_target is not target:
            # 拖拽/跨组件释放不产生点击；保持点击计数不跨目标累积
            self.reset()
            return

        now = time()
        pos = (mouse_data.x, mouse_data.y)
        button = mouse_data.button

        is_same_click = (
            button == self._last_click_button
            and target == self._last_click_target
            and now - self._last_click_time < self.CLICK_INTERVAL
            and abs(pos[0] - self._last_click_pos[0]) <= self.CLICK_DISTANCE
            and abs(pos[1] - self._last_click_pos[1]) <= self.CLICK_DISTANCE
        )

        self._click_count = self._click_count + 1 if is_same_click else 1

        self._last_click_time = now
        self._last_click_pos = pos
        self._last_click_button = button
        self._last_click_target = target

        # 1. MOUSE_CLICK 总是触发（Web/Flutter 惯例）
        self._emit(EventType.MOUSE_CLICK, mouse_data, target, click_count=1)

        # 一次按下只合成一次点击：消费按下目标，避免后续无配对的 MOUSE_UP
        # （捕获丢失 / 跨窗口拖拽）再次合成幽灵 CLICK。
        self._mouse_down_targets.pop(mouse_data.button, None)

        # 2. 计数到达 2 时额外触发 DOUBLE_CLICK
        if self._click_count == 2:
            self._emit(EventType.MOUSE_DOUBLE_CLICK, mouse_data, target, click_count=2)
        # 3. 计数到达 3+ 时额外触发 TRIPLE_CLICK 并重置计数
        elif self._click_count >= 3:
            self._emit(EventType.MOUSE_TRIPLE_CLICK, mouse_data, target, click_count=3)
            self._click_count = 0

    def _emit(self, event_type: EventType, mouse_data, target, click_count: int) -> None:
        data = MouseEvent(
            x=mouse_data.x,
            y=mouse_data.y,
            button=mouse_data.button,
            click_count=click_count,
            shift=mouse_data.shift,
            ctrl=mouse_data.ctrl,
            alt=bool(getattr(mouse_data, "alt", False)),
        )
        event = MouseInputEvent(event_type, data, source=self._source())
        event.target = target
        self._dispatch(event, target)

"""Transfer 双面板空态测试（审计 F-TR-01，GUIDE_design §3.4）。

覆盖共享基础设施 ``lyncui.ui._empty_state.draw_empty_state`` 在自绘双面板中的接入：
两侧独立判定、自定义主 / 次文案与图形、``show_empty`` opt-out、运行期属性刷新，
以及空态绘制受面板列表 body 裁剪约束（不覆盖表头 / 边框 / 滚动条）。
"""

from lyncui.theme import theme_manager
from lyncui.ui import Transfer, Window
from lyncui.ui._metrics import transfer_metrics
from lyncui.ui.form.transfer import TransferItem

_EMPTY_TEXT = "暂无数据"


def _empty_graphic_count(ctx) -> int:
    """两侧共享矢量空态插画的盒体矩形数（``fill_quaternary`` + ``border_secondary``）。"""
    theme = theme_manager.current_theme
    return sum(
        1
        for call in ctx.find_calls("draw_rectangle")
        if call["fill"] == theme.fill_quaternary and call["border"] == theme.border_secondary
    )


def _items(*keys: str):
    return [TransferItem(key=key, title=f"选项{key}") for key in keys]


def _mount(headless_runner, transfer, width=480, height=300):
    window = Window(title="T", width=width, height=height, child=transfer)
    runner = headless_runner(window)
    ctx = runner.pump_frame()
    return runner, ctx, window


def _clip_ranges(ctx):
    """把 ``ctx.calls`` 中的 ``clip_rect`` / ``restore_clip`` 配对为区间。"""
    ranges = []
    stack = []
    for index, call in enumerate(ctx.calls):
        if call["method"] == "clip_rect":
            stack.append((index, call))
        elif call["method"] == "restore_clip" and stack:
            start, clip = stack.pop()
            ranges.append((start, index, clip))
    return ranges


class TestTransferEmptyState:
    def test_both_panels_empty_show_default_tip(self, headless_runner):
        _runner, ctx, _window = _mount(headless_runner, Transfer(data_source=[], target_keys=[]))
        texts = ctx.texts()
        # 两侧各一份默认空态（主文案 + 默认图形）
        assert texts.count(_EMPTY_TEXT) == 2
        assert _empty_graphic_count(ctx) == 2

    def test_no_empty_tip_when_both_sides_have_items(self, headless_runner):
        transfer = Transfer(data_source=_items("1", "2"), target_keys=["1"])
        _runner, ctx, _window = _mount(headless_runner, transfer)
        texts = ctx.texts()
        assert _EMPTY_TEXT not in texts
        assert _empty_graphic_count(ctx) == 0
        # 条目正常绘制：左侧「选项2」、右侧「选项1」
        assert "选项2" in texts
        assert "选项1" in texts

    def test_custom_empty_tip_text_and_details(self, headless_runner):
        transfer = Transfer(
            data_source=[],
            target_keys=[],
            empty_tip={"text": "没有可选条目", "details": "请先创建数据"},
        )
        _runner, ctx, _window = _mount(headless_runner, transfer)
        texts = ctx.texts()
        assert texts.count("没有可选条目") == 2
        assert texts.count("请先创建数据") == 2
        assert _EMPTY_TEXT not in texts

    def test_custom_empty_tip_icon(self, headless_runner):
        transfer = Transfer(
            data_source=[],
            target_keys=[],
            empty_tip={"text": "没有数据", "icon": "🔍"},
        )
        _runner, ctx, _window = _mount(headless_runner, transfer)
        texts = ctx.texts()
        assert texts.count("🔍") == 2
        assert _empty_graphic_count(ctx) == 0

    def test_empty_tip_icon_none_draws_no_image(self, headless_runner):
        transfer = Transfer(
            data_source=[],
            target_keys=[],
            empty_tip={"text": "没有数据", "icon": None},
        )
        _runner, ctx, _window = _mount(headless_runner, transfer)
        texts = ctx.texts()
        assert texts.count("没有数据") == 2
        assert _empty_graphic_count(ctx) == 0

    def test_string_empty_tip_overrides_default_text(self, headless_runner):
        transfer = Transfer(data_source=[], target_keys=[], empty_tip="空空如也")
        _runner, ctx, _window = _mount(headless_runner, transfer)
        texts = ctx.texts()
        assert texts.count("空空如也") == 2
        assert _EMPTY_TEXT not in texts

    def test_show_empty_false_disables_tip(self, headless_runner):
        transfer = Transfer(data_source=[], target_keys=[], show_empty=False)
        _runner, ctx, _window = _mount(headless_runner, transfer)
        texts = ctx.texts()
        assert _EMPTY_TEXT not in texts
        assert _empty_graphic_count(ctx) == 0
        # 表头仍绘制（opt-out 只关闭空态，不影响面板本身）
        assert any(text.startswith("列表1") for text in texts)
        assert any(text.startswith("列表2") for text in texts)

    def test_empty_tip_drawn_below_header_and_inside_panel(self, headless_runner):
        transfer = Transfer(data_source=[], target_keys=[])
        _runner, ctx, _window = _mount(headless_runner, transfer)
        header_h = float(transfer_metrics()["header_height"])
        gap = float(transfer_metrics()["gap_width"])
        panel_w = (transfer.width - gap) / 2

        ranges = _clip_ranges(ctx)
        empty_calls = [
            (index, call)
            for index, call in enumerate(ctx.calls)
            if call["method"] == "draw_text" and call["text"] == _EMPTY_TEXT
        ]
        assert len(empty_calls) == 2
        for index, call in empty_calls:
            rect = call["rect"]
            # 表头之下：不覆盖面板表头
            assert rect.y >= header_h
            assert rect.y + rect.height <= transfer.height
            # 位于左 / 右某一面板内（不越出面板 / 不落在中间按钮区）
            center_x = rect.x + rect.width / 2
            assert center_x <= panel_w or center_x >= panel_w + gap
            # 绘制发生在列表 body 的裁剪区间内（现有 save_clip/clip_rect 结构）
            enclosing = [clip for start, end, clip in ranges if start < index < end]
            assert enclosing, "空态必须在 clip_rect 裁剪区间内绘制"
            body_clip = enclosing[-1]
            assert body_clip["y"] >= header_h
            assert body_clip["h"] > 0

    def test_right_panel_empty_only(self, headless_runner):
        # data_source 有数据且都未移到右侧：左侧有内容，右侧空
        transfer = Transfer(data_source=_items("1", "2"), target_keys=[])
        _runner, ctx, _window = _mount(headless_runner, transfer)
        texts = ctx.texts()
        assert texts.count(_EMPTY_TEXT) == 1
        assert "选项1" in texts and "选项2" in texts

    def test_left_panel_empty_only(self, headless_runner):
        # 全部条目已移到右侧：左侧空，右侧有内容
        transfer = Transfer(data_source=_items("1", "2"), target_keys=["1", "2"])
        _runner, ctx, _window = _mount(headless_runner, transfer)
        texts = ctx.texts()
        assert texts.count(_EMPTY_TEXT) == 1
        assert "选项1" in texts and "选项2" in texts

    def test_target_keys_without_matching_data_source_keeps_both_panels_empty(self, headless_runner):
        # target_keys 只是右侧键集合；右侧条目仍来自 data_source，故两侧都空
        transfer = Transfer(data_source=[], target_keys=["1"])
        _runner, ctx, _window = _mount(headless_runner, transfer)
        assert ctx.texts().count(_EMPTY_TEXT) == 2


class TestTransferEmptyStateRuntime:
    def test_empty_tip_update_takes_effect_next_frame(self, headless_runner):
        transfer = Transfer(data_source=[], target_keys=[])
        runner, ctx, _window = _mount(headless_runner, transfer)
        assert ctx.texts().count(_EMPTY_TEXT) == 2

        transfer.empty_tip = {"text": "没有可选条目", "details": "请先创建数据"}
        texts = runner.pump_frame().texts()
        assert texts.count("没有可选条目") == 2
        assert texts.count("请先创建数据") == 2
        assert _EMPTY_TEXT not in texts

    def test_show_empty_toggle_takes_effect_next_frame(self, headless_runner):
        transfer = Transfer(data_source=[], target_keys=[])
        runner, ctx, _window = _mount(headless_runner, transfer)
        assert ctx.texts().count(_EMPTY_TEXT) == 2

        transfer.show_empty = False
        assert _EMPTY_TEXT not in runner.pump_frame().texts()

        transfer.show_empty = True
        assert runner.pump_frame().texts().count(_EMPTY_TEXT) == 2

    def test_data_source_and_target_keys_refresh_empty_state(self, headless_runner):
        transfer = Transfer(data_source=[], target_keys=[])
        runner, ctx, _window = _mount(headless_runner, transfer)
        assert ctx.texts().count(_EMPTY_TEXT) == 2

        # 空 → 有数据：左侧出现条目，右侧仍空（1 份空态）
        transfer.data_source = _items("1", "2")
        texts = runner.pump_frame().texts()
        assert texts.count(_EMPTY_TEXT) == 1
        assert "选项1" in texts

        # 右侧也移入条目：两侧都有内容，空态消失
        transfer.target_keys = ["1"]
        texts = runner.pump_frame().texts()
        assert _EMPTY_TEXT not in texts
        assert "选项1" in texts and "选项2" in texts


class TestTransferEmptyTipApi:
    def test_defaults(self):
        transfer = Transfer()
        assert transfer.empty_tip is None
        assert transfer.show_empty is True

    def test_setters_store_value(self):
        transfer = Transfer()
        transfer.empty_tip = {"text": "空", "details": "说明", "icon": None}
        transfer.show_empty = False
        assert transfer.empty_tip == {"text": "空", "details": "说明", "icon": None}
        assert transfer.show_empty is False

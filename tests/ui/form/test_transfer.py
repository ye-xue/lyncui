from lyncui.platform.headless import HeadlessGraphicsContext
from lyncui.theme import theme_manager
from lyncui.ui import BoxConstraints, Transfer
from lyncui.ui.form.transfer import TransferItem


class TestTransferItem:
    def test_default(self):
        item = TransferItem(key="1", title="选项1")
        assert item.key == "1"
        assert item.title == "选项1"
        assert item.disabled is False

    def test_disabled(self):
        item = TransferItem(key="1", title="禁用", disabled=True)
        assert item.disabled is True


class TestTransfer:
    def test_default(self):
        t = Transfer()
        assert t.target_keys == []

    def test_with_data_source(self):
        data = [
            TransferItem(key="1", title="选项1"),
            TransferItem(key="2", title="选项2"),
            TransferItem(key="3", title="选项3"),
        ]
        t = Transfer(data_source=data)
        assert len(t._data) == 3

    def test_with_target_keys(self):
        data = [
            TransferItem(key="1", title="选项1"),
            TransferItem(key="2", title="选项2"),
        ]
        t = Transfer(data_source=data, target_keys=["1"])
        assert "1" in t.target_keys

    def test_titles(self):
        t = Transfer(titles=("源列表", "目标列表"))
        assert t._titles == ("源列表", "目标列表")

    def test_layout(self):
        data = [
            TransferItem(key="1", title="选项1"),
            TransferItem(key="2", title="选项2"),
        ]
        t = Transfer(data_source=data)
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = t.layout(constraints)
        assert w > 0
        assert h > 0

    def test_left_items(self):
        data = [
            TransferItem(key="1", title="选项1"),
            TransferItem(key="2", title="选项2"),
            TransferItem(key="3", title="选项3"),
        ]
        t = Transfer(data_source=data, target_keys=["2"])
        left = t._get_left_items()
        right = t._get_right_items()
        assert len(left) == 2
        assert len(right) == 1

    def test_move_reports_direction_and_ordered_keys(self):
        calls = []
        data = [
            TransferItem(key="1", title="A"),
            TransferItem(key="2", title="B"),
            TransferItem(key="3", title="C"),
        ]
        t = Transfer(data_source=data, on_change=lambda keys, direction, moved: calls.append((keys, direction, moved)))
        t._right_checked = {"3", "1"}
        t._move_to_left()
        assert calls == [([], "left", ["1", "3"])]
        t._right_checked = set()
        t._left_checked = {"2"}
        t._move_to_right()
        assert calls[-1] == (["2"], "right", ["2"])

    def test_programmatic_target_keys_is_silent(self):
        calls = []
        t = Transfer(on_change=lambda *args: calls.append(args))
        t.target_keys = ["1"]
        assert calls == []

    def test_header_and_item_font_size_match_antd_body(self):
        """antd 6.7.2 Transfer 表头/条目继承 fontSize（14），不是 fontSizeLG（16）。"""
        data = [TransferItem(key="1", title="选项1"), TransferItem(key="2", title="选项2")]
        t = Transfer(data_source=data, titles=("源列表", "目标列表"))
        t.layout(BoxConstraints(0, 500, 0, 500))
        ctx = HeadlessGraphicsContext()
        t.render(ctx)
        expected = theme_manager.current_theme.font_size_base
        header_fonts = [
            call["font"]
            for call in ctx.calls
            if call["method"] == "draw_text" and str(call["text"]).startswith("源列表")
        ]
        item_fonts = [
            call["font"]
            for call in ctx.calls
            if call["method"] == "draw_text" and call["text"] == "选项1"
        ]
        assert header_fonts and all(font.size == expected for font in header_fonts)
        assert item_fonts and all(font.size == expected for font in item_fonts)

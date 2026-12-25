"""Result 结果页测试。"""

import pytest

from lyncui.theme import theme_manager
from lyncui.ui import BoxConstraints, Button, Result, Text
from lyncui.ui._component_tokens import result_colors
from lyncui.ui._metrics import result_metrics
from lyncui.ui.enums import ResultStatus


class TestResultStatus:
    def test_all_statuses(self):
        for status in ResultStatus:
            r = Result(status=status, title=str(status.value))
            assert r.status == status

    def test_string_status(self):
        assert Result(status="404").status == ResultStatus.HTTP_404
        assert Result(status="success").status == ResultStatus.SUCCESS

    def test_invalid_status(self):
        with pytest.raises(ValueError):
            Result(status="unknown")

    def test_http_status_code_text(self):
        r = Result(status="403")
        assert isinstance(r._icon_widget, Text)
        assert r._icon_widget.text == "403"
        metrics = result_metrics()
        assert r._icon_widget.font_size == metrics["title_font_size"]

    def test_icon_statuses_use_icon(self):
        for status in (ResultStatus.SUCCESS, ResultStatus.ERROR, ResultStatus.INFO, ResultStatus.WARNING):
            r = Result(status=status)
            assert r._icon_widget is not None
            assert not isinstance(r._icon_widget, Text)


class TestResultContent:
    def test_title_and_sub_title(self):
        r = Result(title="提交成功", sub_title="工单已受理")
        assert isinstance(r._title_widget, Text)
        assert r._title_widget.text == "提交成功"
        assert isinstance(r._sub_title_widget, Text)
        assert r._sub_title_widget.text == "工单已受理"

    def test_component_title(self):
        title = Text(text="自定义标题")
        r = Result(title=title)
        assert r._title_widget is title
        assert title.parent is r

    def test_extra_single(self):
        btn = Button(text="返回")
        r = Result(extra=btn)
        assert r._extra_widget is btn

    def test_extra_sequence(self):
        r = Result(extra=[Button(text="A"), Button(text="B")])
        assert r._extra_widget is not None
        assert len(r._extra_widget.children) == 2

    def test_children_content(self):
        content = Text(text="更多说明")
        r = Result(children=[content])
        assert content.parent is r
        assert r.content_children == [content]

    def test_custom_icon(self):
        r = Result(icon="★")
        assert r._icon_widget is not None
        assert not isinstance(r._icon_widget, Text)

    def test_custom_icon_component(self):
        icon = Text(text="!")
        r = Result(icon=icon)
        assert r._icon_widget is icon

    def test_runtime_changes(self):
        r = Result(title="A")
        r.title = "B"
        assert r._title_widget.text == "B"
        r.sub_title = "副标题"
        assert r._sub_title_widget.text == "副标题"


class TestResultLayout:
    def test_basic_layout(self):
        r = Result(status="success", title="成功", sub_title="完成", extra=Button(text="确定"))
        w, h = r.layout(BoxConstraints(0, 600, 0, 600))
        assert w == 600
        assert h > result_metrics()["padding_v"] * 2

    def test_center_alignment(self):
        r = Result(title="标题")
        r.layout(BoxConstraints(0, 600, 0, 600))
        title = r._title_widget
        assert title.offset_x + title.width / 2 == pytest.approx(300, abs=1)

    def test_children_full_width(self):
        content = Text(text="内容")
        r = Result(children=[content])
        r.layout(BoxConstraints(0, 600, 0, 600))
        metrics = result_metrics()
        pad_h = metrics["padding_h"]
        inner_pad = metrics["content_padding_h"]
        assert content.offset_x == pad_h + inner_pad
        assert content.width == pytest.approx(600 - 2 * pad_h - 2 * inner_pad)
        assert r._content_rect is not None
        assert r._content_rect[3] >= 2 * metrics["content_padding_v"]

    def test_empty_result_height(self):
        r = Result(title="", sub_title="", icon=None)
        r.layout(BoxConstraints(0, 600, 0, 600))
        # 无 icon/title/sub_title（info 默认有 icon，此处置 icon 空自定义 + 空标题 → 仅默认图标）
        assert r.height > 0

    def test_hit_testing_passes_to_buttons(self):
        btn = Button(text="操作")
        r = Result(title="结果", extra=btn)
        r.layout(BoxConstraints(0, 600, 0, 600))
        x = btn.offset_x + btn.width / 2
        y = btn.offset_y + btn.height / 2
        assert r.find_component_at(x, y) is not None

    def test_self_not_hit(self):
        r = Result(title="结果")
        r.layout(BoxConstraints(0, 600, 0, 600))
        # 标题区域点击不返回 Result 自身
        assert r.find_component_at(300, 2) is None


class TestResultTheme:
    def test_result_colors(self):
        theme = theme_manager.current_theme
        success = result_colors(theme, "success")
        assert success.icon_color == theme.success
        assert success.title_color == theme.text
        http = result_colors(theme, "404")
        assert http.icon_color == theme.text_quaternary

    def test_theme_listener_rebuilds(self):
        r = Result(status="success", title="成功")
        r._on_theme_changed("light")
        assert r._icon_widget is not None

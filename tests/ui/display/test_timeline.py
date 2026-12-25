from lyncui.ui import BoxConstraints, Timeline
from lyncui.ui.display.timeline import TimelineItem


class TestTimelineItem:
    def test_default(self):
        item = TimelineItem(title="事件")
        assert item.title == "事件"
        assert item.content == ""
        assert item.timestamp == ""
        assert item.color == "primary"

    def test_with_content(self):
        item = TimelineItem(title="事件", content="详细内容")
        assert item.content == "详细内容"

    def test_with_timestamp(self):
        item = TimelineItem(title="事件", timestamp="2024-01-01")
        assert item.timestamp == "2024-01-01"

    def test_color(self):
        item = TimelineItem(title="事件", color="success")
        assert item.color == "success"


class TestTimeline:
    def test_default(self):
        t = Timeline()
        assert t.show_timestamp is True

    def test_with_items(self):
        items = [
            TimelineItem(title="事件1", timestamp="2024-01-01"),
            TimelineItem(title="事件2", timestamp="2024-01-02"),
        ]
        t = Timeline(items=items)
        assert len(t.items) == 2

    def test_layout(self):
        items = [
            TimelineItem(title="事件1", content="内容1", timestamp="2024-01-01"),
            TimelineItem(title="事件2", content="内容2", timestamp="2024-01-02"),
        ]
        t = Timeline(items=items)
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = t.layout(constraints)
        assert w > 0
        assert h > 0

    def test_layout_empty(self):
        t = Timeline()
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = t.layout(constraints)
        assert w >= 0
        assert h >= 0

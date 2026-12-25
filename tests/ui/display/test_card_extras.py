"""Card P1：extra / actions / cover / hoverable / loading 测试。"""

from lyncui.platform.headless import HeadlessRunner
from lyncui.ui import Button, Card, Text, Window


def _mount(card, width=600, height=420):
    win = Window(title="t", width=width, height=height, children=[card])
    runner = HeadlessRunner(win)
    runner.setup()
    runner.pump_frame()
    return win, runner


class TestCardExtras:
    def test_extra_rendered(self):
        extra = Button(text="更多")
        card = Card(title="标题", child=Text("内容"), extra=extra)
        _, runner = _mount(card)
        try:
            assert card.extra is extra
            assert extra.parent is not None
            ctx = runner.pump_frame()
            assert "更多" in ctx.texts()
        finally:
            runner.teardown()

    def test_cover_top(self):
        cover = Text("封面内容")
        card = Card(title="标题", child=Text("内容"), cover=cover)
        _, runner = _mount(card)
        try:
            assert card.cover is cover
            assert cover.parent is not None
            ctx = runner.pump_frame()
            assert "封面内容" in ctx.texts()
        finally:
            runner.teardown()

    def test_actions(self):
        a, b = Button(text="编辑"), Button(text="删除")
        card = Card(title="标题", child=Text("内容"), actions=[a, b])
        _, runner = _mount(card)
        try:
            assert card.actions == [a, b]
            assert a.parent is not None and b.parent is not None
            ctx = runner.pump_frame()
            assert "编辑" in ctx.texts() and "删除" in ctx.texts()
        finally:
            runner.teardown()

    def test_children_list(self):
        card = Card(title="标题", children=[Text("行1"), Text("行2")])
        _, runner = _mount(card)
        try:
            ctx = runner.pump_frame()
            assert "行1" in ctx.texts() and "行2" in ctx.texts()
        finally:
            runner.teardown()

    def test_hoverable_runtime(self):
        card = Card(title="标题", child=Text("内容"))
        _, runner = _mount(card)
        try:
            card.hoverable = True
            card._handle_hover_enter(None)
            assert card._hovered is True
            card._handle_hover_leave(None)
            assert card._hovered is False
        finally:
            runner.teardown()

    def test_loading_skeleton_placeholder(self):
        # F-DA-20：loading 改为 Skeleton 占位（尺寸不变、真实内容不可命中）
        from lyncui.ui.feedback.skeleton import Skeleton

        content = Text("内容")
        card = Card(title="标题", child=content)
        _, runner = _mount(card)
        try:
            runner.pump_frame()
            size_before = (card.width, card.height)
            card.loading = True
            runner.pump_frame()
            assert card.loading is True
            assert isinstance(card._loading_view, Skeleton)
            assert card._loading_view.loading is True
            assert (card.width, card.height) == size_before
            assert content.width > 0  # 真实内容仍参与布局（保持卡片尺寸）
            # 命中被占位层拦截：命中链中不包含真实内容
            abs_x, abs_y = content.get_absolute_position()
            hit = card.find_component_at(abs_x - card.x + 1, abs_y - card.y + 1)
            assert hit is not None
            node = hit
            while node is not None:
                assert node is not content
                node = node.parent
            card.loading = False
            assert card._loading_overlay is not None
            assert card._loading_overlay.visible is False
        finally:
            runner.teardown()

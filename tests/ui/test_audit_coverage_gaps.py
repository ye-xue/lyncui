"""§10.3 审计覆盖缺口（Descriptions / Shortcuts / Actions）补审回归测试。

2026-11-25 对报告 §9 标注「未审计」的三个组件按同一规则清单补静态审计，
本文件锁定补修项：

- Descriptions：render 裁剪到布局矩形；colon/title 运行期切换不卸载用户内容
  组件；主题监听幂等
- Shortcuts / Actions：layout 出口走 constraints.constrain；child 走
  add_child（挂载传播）；disabled 拦截快捷键；Actions 可沿事件路径解析
"""

from lyncui.theme import theme_manager
from lyncui.ui import (
    Actions,
    BoxConstraints,
    Button,
    Descriptions,
    DescriptionsItem,
    Shortcuts,
)
from lyncui.ui.core import Component


class _RecordingContext:
    """只记录裁剪与绘制几何的最小上下文"""

    def __init__(self):
        self.rects = []
        self.clips = []
        self.clip_saves = 0

    def save_clip(self):
        self.clip_saves += 1

    # 子组件 paint 的坐标变换
    def save(self):
        pass

    def restore(self):
        pass

    def translate(self, x, y):
        pass

    def clip_rect(self, x, y, width, height):
        self.clips.append((x, y, width, height))

    def restore_clip(self):
        pass

    def measure_text(self, text, font):
        return (len(str(text)) * 7.0, font.size)

    def draw_rectangle(self, rect, fill_color=None, border_color=None, border_width=0, radius=0):
        self.rects.append(rect)

    def draw_text(self, text, rect, font, color=None):
        self.rects.append(rect)

    def draw_line(self, *args, **kwargs):
        pass


class _FixedChild(Component):
    """忽略约束、始终返回 10×10 的子组件（验证包装器闭合约束）"""

    def layout(self, constraints: BoxConstraints):
        self.width, self.height = 10, 10
        return (10, 10)


class _AlwaysMatchShortcut:
    def matches(self, event) -> bool:
        return True


class _FakeEvent:
    def __init__(self, target, stopped: bool = False):
        self.target = target
        self.stopped = stopped

    def stop_propagation(self):
        self.stopped = True


# ==================== Descriptions 补审 ====================


class TestDescriptionsAudit:
    def _items(self, count: int = 6):
        return [
            DescriptionsItem(f"k{i}", f"标签{i}", f"内容{i}") for i in range(count)
        ]

    def test_render_clips_to_layout_rect(self):
        desc = Descriptions(items=self._items(), bordered=True)
        desc.mount()
        desc.layout(BoxConstraints.tight(200, 40))

        ctx = _RecordingContext()
        desc.render(ctx)

        assert ctx.clip_saves == 1
        assert ctx.clips == [(0, 0, 200, 40)]
        for rect in ctx.rects:
            assert rect.width >= 0
            assert rect.height >= 0

    def test_colon_toggle_keeps_user_content_mounted(self):
        content = Button(text="编辑")
        desc = Descriptions(items=[DescriptionsItem("name", "姓名", content)])
        desc.mount()
        assert content._is_mounted is True

        desc.colon = False
        assert content._is_mounted is True, "切换冒号不得卸载用户内容组件"
        assert desc._cells[0]["label"].text == "姓名"

        desc.colon = True
        assert desc._cells[0]["label"].text == "姓名:"

    def test_title_toggle_keeps_user_content_mounted(self):
        content = Button(text="编辑")
        desc = Descriptions(items=[DescriptionsItem("name", "姓名", content)])
        desc.mount()

        desc.title = "标题"
        assert content._is_mounted is True
        assert desc._title_text is not None
        assert desc._title_text.text == "标题"

        desc.title = ""
        assert desc._title_text is None
        assert content._is_mounted is True

    def test_theme_listener_is_idempotent(self):
        desc = Descriptions()
        desc.on_mount()
        desc.on_mount()

        assert theme_manager._listeners.count(desc._on_theme_changed) == 1

        desc.on_unmount()
        assert desc._on_theme_changed not in theme_manager._listeners


# ==================== Shortcuts / Actions 补审 ====================


class TestShortcutsAudit:
    def test_layout_constrains_to_parent(self):
        child = _FixedChild()
        shortcuts = Shortcuts(child=child)

        width, height = shortcuts.layout(BoxConstraints.tight(100, 100))

        assert (width, height) == (100, 100)
        assert (shortcuts.width, shortcuts.height) == (100, 100)
        assert (child.width, child.height) == (10, 10), "子组件仍按自身 layout 结果定位"

    def test_child_uses_add_child_semantics(self):
        child = Button(text="x")
        shortcuts = Shortcuts(child=child)

        assert shortcuts.children == [child]
        assert child.parent is shortcuts
        shortcuts.mount()
        assert child._is_mounted is True

    def test_actions_layout_constrains_to_parent(self):
        actions = Actions(actions={}, child=_FixedChild())
        assert actions.layout(BoxConstraints.tight(80, 60)) == (80, 60)

    def test_disabled_blocks_shortcut_action(self):
        calls = []
        button = Button(text="x")
        actions = Actions(actions={"save": lambda: calls.append(1)}, child=button)
        shortcuts = Shortcuts(child=actions)
        shortcuts._shortcuts = {_AlwaysMatchShortcut(): "save"}

        event = _FakeEvent(target=button)
        shortcuts._handle_event(event)
        assert calls == [1]
        assert event.stopped is True

        shortcuts.disabled = True
        shortcuts._handle_event(_FakeEvent(target=button))
        assert calls == [1], "disabled 后不得再执行 action"

    def test_actions_resolved_along_event_path(self):
        """Shortcuts 包裹 Actions 的声明式用法：沿事件 target 向上解析。"""
        calls = []
        button = Button(text="x")
        actions = Actions(actions={"save": lambda: calls.append(1)}, child=button)
        shortcuts = Shortcuts(child=actions)
        shortcuts._shortcuts = {_AlwaysMatchShortcut(): "save"}

        shortcuts._handle_event(_FakeEvent(target=button))

        assert calls == [1]

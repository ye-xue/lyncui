"""Skeleton 骨架屏测试。"""

from unittest.mock import MagicMock

import pytest

from lyncui.core.animation import AnimationFrame
from lyncui.ui import (
    BoxConstraints,
    Skeleton,
    SkeletonAvatar,
    SkeletonAvatarConfig,
    SkeletonButton,
    SkeletonImage,
    SkeletonInput,
    SkeletonNode,
    SkeletonParagraphConfig,
    SkeletonTitleConfig,
    Text,
)
from lyncui.ui._metrics import skeleton_metrics
from lyncui.ui.enums import AvatarShape, ButtonShape, ComponentSize


class _MockRoot:
    _is_window = True

    def __init__(self):
        self.animation_manager = MagicMock()
        self.timer_manager = MagicMock()
        self.focus_manager = MagicMock()
        self.wm = MagicMock()
        self.hwnd = 12345

    def __bool__(self):
        return True


class TestSkeletonDefaults:
    def test_default_structure(self):
        sk = Skeleton()
        assert sk.loading is True
        assert sk.title == SkeletonTitleConfig()
        assert sk.paragraph == SkeletonParagraphConfig()
        assert sk.avatar is None
        assert sk.round is False

        w, h = sk.layout(BoxConstraints(0, 500, 0, 500))
        metrics = skeleton_metrics()
        assert w == 500
        # antd：标题 → 段落首行用 title_gap(controlHeightSM)，段落内部行间用 row_gap(controlHeightXS)
        expected_h = (
            metrics["title_height"]
            + metrics["title_gap"]
            + 3 * metrics["row_height"]
            + 2 * metrics["row_gap"]
        )
        assert h == pytest.approx(expected_h)
        # 标题 + 3 行段落
        assert len(sk._blocks) == 4

    def test_title_only(self):
        sk = Skeleton(paragraph=False)
        sk.layout(BoxConstraints(0, 400, 0, 400))
        assert len(sk._blocks) == 1
        assert sk._blocks[0][3] == skeleton_metrics()["title_height"]
        assert sk._blocks[0][2] == pytest.approx(400 * 0.38)

    def test_paragraph_only(self):
        sk = Skeleton(title=False, paragraph={"rows": 2})
        sk.layout(BoxConstraints(0, 400, 0, 400))
        assert len(sk._blocks) == 2
        assert sk._blocks[-1][2] == pytest.approx(400 * 0.61)

    def test_avatar_layout(self):
        sk = Skeleton(avatar=True)
        w, h = sk.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 500
        assert len(sk._blocks) == 5
        avatar_block = sk._blocks[0]
        # antd：默认 avatar size='large' = controlHeightLG(40)
        avatar_size = skeleton_metrics()["avatar_size"]
        assert avatar_block[2] == avatar_size and avatar_block[3] == avatar_size
        assert avatar_block[5] is True  # circle
        # 文字块从头像右侧开始
        assert sk._blocks[1][0] == pytest.approx(avatar_size + 16)

    def test_title_paragraph_gap_with_avatar(self):
        """antd 有头像时 title→paragraph = paragraphMarginTop(28)。"""
        sk = Skeleton(avatar=True, title=True)
        sk.layout(BoxConstraints(0, 500, 0, 500))
        metrics = skeleton_metrics()
        title, first_row = sk._blocks[1], sk._blocks[2]
        title_bottom = title[1] + title[3]
        assert first_row[1] - title_bottom == pytest.approx(metrics["avatar_title_gap"])
        assert metrics["avatar_title_gap"] == 28

    def test_nothing_enabled(self):
        sk = Skeleton(title=False, paragraph=False)
        w, h = sk.layout(BoxConstraints(0, 500, 0, 500))
        assert (w, h) == (0, 0)

    def test_round_flag(self):
        sk = Skeleton(round=True)
        sk.layout(BoxConstraints(0, 300, 0, 300))
        assert sk.round is True


class TestSkeletonConfigs:
    def test_dict_and_dataclass(self):
        sk = Skeleton(
            title={"width": 0.5, "height": 20},
            paragraph=SkeletonParagraphConfig(rows=2, row_height=10, row_gap=4, last_row_width=0.4),
            avatar=SkeletonAvatarConfig(size=40, shape="square"),
        )
        assert sk.title.width == 0.5
        assert sk.title.height == 20
        assert sk.paragraph.rows == 2
        assert sk.avatar.size == 40
        assert sk.avatar.shape == "square"

    def test_false_disables(self):
        sk = Skeleton(title=False, paragraph=False, avatar=False)
        assert sk.title is None
        assert sk.paragraph is None
        assert sk.avatar is None

    def test_invalid_rows(self):
        with pytest.raises(ValueError):
            Skeleton(paragraph={"rows": -1})
        with pytest.raises(ValueError):
            Skeleton(paragraph={"rows": True})

    def test_invalid_width(self):
        with pytest.raises(ValueError):
            Skeleton(title={"width": -0.2})
        with pytest.raises(ValueError):
            Skeleton(paragraph={"last_row_width": -1})

    def test_unknown_keys(self):
        with pytest.raises(ValueError):
            Skeleton(title={"widht": 0.3})
        with pytest.raises(ValueError):
            Skeleton(paragraph={"rowz": 1})
        with pytest.raises(ValueError):
            Skeleton(avatar={"size": 40, "shape": "triangle"})

    def test_title_gap_is_separate_from_row_gap(self):
        """antd：标题 → 段落首行用 `controlHeightSM`，段落内部行距用 `controlHeightXS`。"""
        metrics = skeleton_metrics()
        assert metrics["title_gap"] != metrics["row_gap"]
        sk = Skeleton(paragraph={"rows": 2})
        _, h, _ = sk._content_plan(400)
        assert h == pytest.approx(
            metrics["title_height"] + metrics["title_gap"] + 2 * metrics["row_height"] + metrics["row_gap"]
        )

    def test_title_gap_override(self):
        sk = Skeleton(paragraph={"rows": 2, "title_gap": 30})
        _, h, _ = sk._content_plan(400)
        metrics = skeleton_metrics()
        assert h == pytest.approx(
            metrics["title_height"] + 30 + 2 * metrics["row_height"] + metrics["row_gap"]
        )

    def test_title_gap_rejects_negative(self):
        with pytest.raises(ValueError):
            Skeleton(paragraph={"title_gap": -1})

    def test_runtime_update(self):
        sk = Skeleton()
        sk.paragraph = False
        sk.layout(BoxConstraints(0, 300, 0, 300))
        assert len(sk._blocks) == 1


class TestSkeletonLoading:
    def test_loading_false_renders_child(self):
        child = Text(text="真实内容")
        sk = Skeleton(loading=False, child=child)
        assert child.visible is True

        w, h = sk.layout(BoxConstraints(0, 500, 0, 500))
        child_w, child_h = child.get_preferred_size()
        assert w == pytest.approx(child_w)
        assert h == pytest.approx(child_h)
        assert sk._blocks == []

    def test_loading_toggle_hides_child(self):
        child = Text(text="内容")
        sk = Skeleton(loading=False, child=child)
        assert child.visible is True
        sk.loading = True
        assert child.visible is False
        sk.loading = False
        assert child.visible is True

    def test_loading_false_without_child(self):
        sk = Skeleton(loading=False)
        assert sk.layout(BoxConstraints(0, 500, 0, 500)) == (0, 0)

    def test_child_hit_testing(self):
        child = Text(text="内容")
        sk = Skeleton(loading=False, child=child)
        sk.layout(BoxConstraints(0, 500, 0, 500))
        assert sk.find_component_at(1, 1) is child

    def test_placeholder_not_hit(self):
        sk = Skeleton()
        sk.layout(BoxConstraints(0, 500, 0, 500))
        assert sk.find_component_at(10, 10) is None


class TestSkeletonScan:
    def test_active_registers_controller(self):
        root = _MockRoot()
        sk = Skeleton(active=True)
        sk.parent = root
        sk.on_mount()
        assert sk._scan_attached is True
        root.animation_manager.register.assert_called_once_with(sk._scan_ctrl)
        # 逐帧 request_repaint
        sk.request_repaint = MagicMock()
        sk._scan_ctrl.on_animation_frame(AnimationFrame(timestamp=0, delta_time=0.1))
        assert sk.request_repaint.called

    def test_active_toggle(self):
        root = _MockRoot()
        sk = Skeleton()
        sk.parent = root
        sk.on_mount()
        assert sk._scan_attached is False
        sk.active = True
        assert sk._scan_attached is True
        sk.active = False
        assert sk._scan_attached is False
        root.animation_manager.unregister.assert_called()

    def test_unmount_stops_animation(self):
        root = _MockRoot()
        sk = Skeleton(active=True)
        sk.parent = root
        sk.on_mount()
        sk.on_unmount()
        assert sk._scan_attached is False
        assert sk._scan_ctrl.is_running is False

    def test_inactive_is_static(self):
        sk = Skeleton()
        assert sk._scan_progress() == 0.0


class TestSkeletonParts:
    def test_button_block(self):
        btn = SkeletonButton(block=True)
        w, h = btn.layout(BoxConstraints(0, 200, 0, 200))
        assert w == 200
        assert h == 32

    def test_button_circle(self):
        btn = SkeletonButton(shape=ButtonShape.CIRCLE)
        w, h = btn.layout(BoxConstraints(0, 200, 0, 200))
        assert w == h == 32

    def test_button_size(self):
        btn = SkeletonButton(size="small")
        _, h = btn.layout(BoxConstraints(0, 200, 0, 200))
        assert h == 24

    def test_avatar_size(self):
        av = SkeletonAvatar(size="large")
        assert av.layout(BoxConstraints(0, 200, 0, 200)) == (40, 40)

    def test_avatar_numeric(self):
        av = SkeletonAvatar(size=50, shape=AvatarShape.SQUARE)
        assert av.layout(BoxConstraints(0, 200, 0, 200)) == (50, 50)
        assert av.shape == AvatarShape.SQUARE

    def test_avatar_invalid_size(self):
        with pytest.raises(ValueError):
            SkeletonAvatar(size=0)

    def test_input_size(self):
        inp = SkeletonInput(size=ComponentSize.LARGE)
        _, h = inp.layout(BoxConstraints(0, 500, 0, 500))
        assert h == 40

    def test_image_fixed(self):
        img = SkeletonImage()
        assert img.layout(BoxConstraints(0, 500, 0, 500)) == (96, 96)

    def test_node_default(self):
        node = SkeletonNode()
        assert node.layout(BoxConstraints(0, 500, 0, 500)) == (100, 100)
        assert node.node_width == 100

    def test_node_with_child(self):
        icon = Text(text="★")
        node = SkeletonNode(child=icon, width=80, height=60)
        node.layout(BoxConstraints(0, 500, 0, 500))
        assert node.width == 80 and node.height == 60
        assert icon.parent is node
        assert icon.width <= 80 and icon.height <= 60

    def test_parts_not_hit(self):
        for part in (SkeletonButton(), SkeletonAvatar(), SkeletonInput(), SkeletonImage()):
            part.layout(BoxConstraints(0, 200, 0, 200))
            assert part.find_component_at(5, 5) is None

    def test_part_active(self):
        root = _MockRoot()
        btn = SkeletonButton(active=True)
        btn.parent = root
        btn.on_mount()
        assert btn._scan_attached is True
        btn.active = False
        assert btn._scan_attached is False

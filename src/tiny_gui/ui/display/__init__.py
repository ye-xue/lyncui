"""
展示组件模块
包含所有用于数据展示的UI组件（不包括表单组件和导航组件）
"""

from . import icons as icons  # 暴露 tiny_gui.ui.display.icons；图标统一从该子模块导入
from .animated_props import AnimatedProps
from .avatar import Avatar
from .badge import Badge
from .button import Button
from .card import Card
from .carousel import Carousel
from .close_button import CloseButton
from .collapse import Collapse, CollapseItem
from .descriptions import Descriptions, DescriptionsItem
from .divider import Divider
from .empty import Empty
from .icon import Icon
from .image import Image, PreviewGroup
from .progress import Progress
from .statistic import Statistic, StatisticCountdown
from .svg import Svg
from .tag import CheckableTag, Tag
from .text import Text
from .timeline import Timeline, TimelineItem
from .tree import Tree, TreeNode
from .upload import Upload, UploadFile
from .virtual_table import Table, TableColumn, TableRowSelection, TableRowSeriesNumber

__all__ = [
    "Button",
    "CloseButton",
    "Text",
    "Descriptions",
    "DescriptionsItem",
    "Divider",
    "Empty",
    "Progress",
    "Statistic",
    "StatisticCountdown",
    "Image",
    "PreviewGroup",
    "Icon",
    "Svg",
    "Tag",
    "CheckableTag",
    "Badge",
    "Avatar",
    "Card",
    "Collapse",
    "CollapseItem",
    "TableColumn",
    "TableRowSelection",
    "TableRowSeriesNumber",
    "Timeline",
    "TimelineItem",
    "Tree",
    "TreeNode",
    "Upload",
    "UploadFile",
    "Carousel",
    "AnimatedProps",
    "Table",
]

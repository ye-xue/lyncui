"""影响测量/首选尺寸的属性必须声明 invalidates="layout"。

回归锚点：2026-11-10 架构审查发现 bold / font_size / show_text / size / only_text
等属性被错标为 repaint，运行期改值只重绘不重布局，测量缓存陈旧。
新增"影响测量"的属性时，把类与属性名加入本表。
"""

import pytest

from lyncui.ui import Button, Checkbox, Pagination, Progress, Radio, Tag
from lyncui.ui.attributes import ReactiveAttr
from lyncui.ui.display.text import Text
from lyncui.ui.feedback._loading_base import _LoadingBase


@pytest.mark.parametrize(
    "cls, attr",
    [
        (Text, "strong"),
        (Text, "bold"),
        (Tag, "font_size"),
        (Checkbox, "font_size"),
        (Radio, "font_size"),
        (Progress, "show_info"),
        (Pagination, "font_size"),
        (_LoadingBase, "size"),
        (Button, "padding_x"),
    ],
)
def test_measured_attr_invalidates_layout(cls, attr):
    descriptor = cls.__dict__[attr]
    assert isinstance(descriptor, ReactiveAttr)
    assert descriptor._invalidates == "layout"

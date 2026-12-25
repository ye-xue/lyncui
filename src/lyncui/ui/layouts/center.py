"""
Center 居中布局组件（Flutter Center 的便捷别名）
"""

from typing import Optional

from ..core import Component
from .align import Align, Alignment


class Center(Align):
    """居中布局容器：``Align(alignment=Alignment.CENTER)`` 的便捷子类。

    将子组件在水平和垂直方向同时居中；布局/尺寸行为完全由 ``Align`` 提供。
    """

    def __init__(self, child: Optional[Component] = None, clip_content: bool = False, key=None):
        """初始化 Center。

        Args:
            child: 要居中的子组件。
            clip_content: 是否裁剪超出自身布局矩形的子组件绘制，默认 False 不裁剪。
            key: 组件标识键。
        """
        super().__init__(child=child, alignment=Alignment.CENTER, clip_content=clip_content, key=key)

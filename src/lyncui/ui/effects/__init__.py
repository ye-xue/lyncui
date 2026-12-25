"""
效果组件模块
提供不改变子组件树结构、仅修改渲染或交互行为的包装组件

与控制流组件的区别：
- 控制流（Show / Switch / Match / For）：决定子组件是否创建/销毁
- 效果组件：始终持有子组件实例，仅在外层套用视觉或行为修改

包含：
- Opacity: 静态透明度包装器
- Transform: 静态变换包装器（translate / rotate / scale）
- ClipRect: 静态矩形裁剪包装器
- ClipPath: 任意形状裁剪包装器
- Shadow: 阴影包装器
- Border: 描边包装器
- Background: 背景填充包装器
- Disabled: 禁用包装组件（灰色遮罩 + 禁止光标 + 拦截事件）
- Visible: 可见性控制组件（隐藏而非销毁，保留状态）
"""

from .background import Background
from .border import Border
from .clip_path import ClipPath
from .clip_rect import ClipRect
from .disabled import Disabled
from .opacity import Opacity
from .shadow import Shadow
from .transform import Transform
from .visible import Visible

__all__ = [
    "Opacity",
    "Transform",
    "ClipRect",
    "ClipPath",
    "Shadow",
    "Border",
    "Background",
    "Disabled",
    "Visible",
]

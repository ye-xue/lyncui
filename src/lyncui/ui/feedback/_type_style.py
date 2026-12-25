"""Message / Notification / Dialog 共享的类型 → 图标映射。"""

from enum import Enum
from typing import Callable, Dict, Optional, Union

from ..display.icon import Icon
from ..display.icons import CheckCircle, CloseCircle, ExclamationCircle, InfoCircle

# 按状态字面值索引：MessageType / AlertType / ModalType 等不同领域枚举的
# 同名状态共享同一图标，不做跨枚举类型转换。
# confirm 与 warning 同用感叹号圆形（对齐 antd Modal.method 默认图标）。
_TYPE_ICONS: Dict[str, Callable[..., Icon]] = {
    "success": CheckCircle,
    "warning": ExclamationCircle,
    "error": CloseCircle,
    "info": InfoCircle,
    "confirm": ExclamationCircle,
}


def icon_for_type(
    component_type: Union[Enum, str],
    *,
    default: Optional[Callable[..., Icon]] = InfoCircle,
) -> Optional[Callable[..., Icon]]:
    """类型 → 图标工厂；未识别类型返回 ``default``（默认 InfoCircle）。"""
    key = component_type.value if isinstance(component_type, Enum) else str(component_type)
    return _TYPE_ICONS.get(key, default)

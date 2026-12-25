"""
UI 组件枚举定义
统一存放所有组件的类型安全枚举参数，支持 IDE 自动补全

枚举值优先对齐 AntD 字面值（因此存在 snake_case / kebab-case / camelCase 三种写法）；
``convert_enum`` 匹配前统一规范化（小写、去 ``_`` / ``-``），传入 snake_case / kebab-case /
camelCase / 全大写均可识别。组件内部只用枚举成员比较。

使用方式：
    直接传 Enum（推荐）：
        Button(text="确认", type=ComponentType.PRIMARY)
        Column(main_axis_align=MainAxisAlignment.CENTER)
    传字符串（自动转换）：
        Button(text="确认", type="primary")
        Column(main_axis_align='center')
"""

from enum import Enum
from typing import Union

# ==================== 校验状态枚举 ====================


class ValidateStatus(Enum):
    """校验状态（对齐 Ant Design ``validateStatus``）。

    控件 ``status`` 只消费 ``warning`` / ``error``（其余回退默认边框）；
    ``FormItem`` 用完整四态控制帮助文本与反馈色。
    """

    SUCCESS = "success"
    WARNING = "warning"
    ERROR = "error"
    VALIDATING = "validating"


# ==================== Radio 外观枚举 ====================


class RadioOptionType(Enum):
    """RadioGroup 外观（对齐 Ant Design ``optionType``）"""

    DEFAULT = "default"
    BUTTON = "button"


class RadioButtonStyle(Enum):
    """RadioGroup 按钮式选中样式（对齐 Ant Design ``buttonStyle``）"""

    OUTLINE = "outline"
    SOLID = "solid"


# ==================== 选择模式枚举 ====================


class SelectMode(Enum):
    """Select 选择模式（对齐 Ant Design ``mode``）"""

    SINGLE = "single"
    MULTIPLE = "multiple"
    TAGS = "tags"


# ==================== Tabs 样式 / 位置枚举 ====================


class TabType(Enum):
    """Tabs 外观（对齐 Ant Design ``type``）"""

    LINE = "line"
    CARD = "card"
    EDITABLE_CARD = "editable-card"


class TabPosition(Enum):
    """Tabs 位置（对齐 Ant Design ``tabPosition``）"""

    TOP = "top"
    BOTTOM = "bottom"
    LEFT = "left"
    RIGHT = "right"


# ==================== Badge 状态枚举 ====================


class BadgeStatus(Enum):
    """Badge 状态点（对齐 Ant Design ``status``）"""

    SUCCESS = "success"
    PROCESSING = "processing"
    DEFAULT = "default"
    ERROR = "error"
    WARNING = "warning"


# ==================== 组件类型枚举 ====================


class ComponentType(Enum):
    """通用状态词（遗留）。

    0.11 起组件改用各自的领域枚举（``ButtonType`` / ``TextType`` / ``AlertType``
    / ``MessageType`` / ``ProgressType`` 等）；本枚举不再作为组件公开参数类型。
    """

    DEFAULT = "default"
    PRIMARY = "primary"
    SUCCESS = "success"
    WARNING = "warning"
    ERROR = "error"
    INFO = "info"
    CONFIRM = "confirm"


class ConsoleType(Enum):
    """Console 输出行的颜色类型（对齐 AntD 颜色名，``danger`` 解析为主题 error 语义色）。"""

    DEFAULT = "default"
    PRIMARY = "primary"
    SUCCESS = "success"
    WARNING = "warning"
    DANGER = "danger"
    INFO = "info"


# ==================== 组件领域枚举 ====================


class ButtonType(Enum):
    """Button 的语义简写（派生 color + variant）。"""

    DEFAULT = "default"
    PRIMARY = "primary"
    TEXT = "text"
    DASHED = "dashed"
    LINK = "link"


class ButtonVariant(Enum):
    """Button 外观变体。"""

    OUTLINED = "outlined"
    SOLID = "solid"
    FILLED = "filled"
    TEXT = "text"
    DASHED = "dashed"
    LINK = "link"


class ButtonColor(Enum):
    """Button 语义颜色（``color=`` 参数；也接受 ``Color`` / 十六进制）。"""

    DEFAULT = "default"
    PRIMARY = "primary"
    DANGER = "danger"
    SUCCESS = "success"
    WARNING = "warning"
    INFO = "info"


class ButtonShape(Enum):
    """Button 形状。"""

    DEFAULT = "default"
    ROUND = "round"
    CIRCLE = "circle"


class CardVariant(Enum):
    """Card 外观变体（对齐 Ant Design ``variant``）"""

    OUTLINED = "outlined"
    BORDERLESS = "borderless"


class AvatarShape(Enum):
    """Avatar 形状。"""

    CIRCLE = "circle"
    SQUARE = "square"


class TagVariant(Enum):
    """Tag 外观变体。"""

    FILLED = "filled"
    OUTLINED = "outlined"
    SOLID = "solid"


class TextType(Enum):
    """Text 语义类型（默认无类型 = 常规正文）。"""

    SECONDARY = "secondary"
    TERTIARY = "tertiary"
    DISABLED = "disabled"
    SUCCESS = "success"
    WARNING = "warning"
    DANGER = "danger"


class AlertType(Enum):
    """Alert 状态类型。"""

    SUCCESS = "success"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class ProgressStatus(Enum):
    """进度状态（对齐 Ant Design ``status``）"""

    NORMAL = "normal"
    SUCCESS = "success"
    EXCEPTION = "exception"


class ProgressType(Enum):
    """Progress 形态。"""

    LINE = "line"
    CIRCLE = "circle"
    DASHBOARD = "dashboard"


# ==================== 图表类型枚举 ====================


class ChartType(Enum):
    """图表类型枚举 - 用于 Chart 组件的类型定义"""

    LINE = "line"
    BAR = "bar"
    PIE = "pie"
    DOUGHNUT = "doughnut"
    RADAR = "radar"
    POLAR_AREA = "polarArea"
    SCATTER = "scatter"
    BUBBLE = "bubble"


class ChartIndexAxis(Enum):
    """图表索引轴方向（柱状图 / 折线图水平或垂直）。"""

    X = "x"
    Y = "y"


# ==================== 组件尺寸枚举 ====================


class ComponentSize(Enum):
    """组件尺寸枚举 - 用于按钮、输入框等组件的尺寸定义

    三档取值对齐 Ant Design：``small`` / ``medium`` / ``large``。
    """

    SMALL = "small"
    MEDIUM = "medium"
    LARGE = "large"


# ==================== 分割线方向枚举 ====================


class DividerOrientation(Enum):
    """分割线方向枚举 - 用于 Divider 组件的方向定义"""

    HORIZONTAL = "horizontal"
    VERTICAL = "vertical"


class DividerVariant(Enum):
    """分割线线型（对齐 antd variant）。"""

    SOLID = "solid"
    DASHED = "dashed"
    DOTTED = "dotted"


class DividerTitlePlacement(Enum):
    """分割线标题位置（对齐 antd titlePlacement）。"""

    START = "start"
    CENTER = "center"
    END = "end"


class SplitterOrientation(Enum):
    """分割面板方向枚举 - 用于 Splitter 组件的面板排列方向

    ``HORIZONTAL``：面板左右排列（分割条竖直）；``VERTICAL``：面板上下排列（分割条水平）。
    """

    HORIZONTAL = "horizontal"
    VERTICAL = "vertical"


# ==================== 消息类型枚举 ====================


class MessageType(Enum):
    """消息提示状态（窗口 message 服务 / Message 视图）。"""

    SUCCESS = "success"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    LOADING = "loading"


class NotificationType(Enum):
    """通知提示状态（窗口 notification 服务 / Notification 视图）。

    对齐 Ant Design ``NotificationArgsProps.type``：无 ``loading``。
    """

    SUCCESS = "success"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


# ==================== 消息位置枚举 ====================


class MessagePosition(Enum):
    """消息位置枚举 - 用于 Message 组件的位置定义"""

    TOP = "top"
    BOTTOM = "bottom"


# ==================== 输入类型枚举 ====================


class InputType(Enum):
    """输入类型枚举 - 用于 Input 组件的类型定义"""

    TEXT = "text"
    PASSWORD = "password"
    TEXTAREA = "textarea"


class InputVariant(Enum):
    """Input 外观变体。"""

    OUTLINED = "outlined"
    BORDERLESS = "borderless"


# ==================== 布局相关枚举 ====================


class MainAxisAlignment(Enum):
    """主轴对齐方式 - Row(水平) / Column(垂直)"""

    START = "start"
    CENTER = "center"
    END = "end"
    SPACE_BETWEEN = "space_between"
    SPACE_AROUND = "space_around"
    SPACE_EVENLY = "space_evenly"


class CrossAxisAlignment(Enum):
    """交叉轴对齐方式 - Row(垂直) / Column(水平)"""

    START = "start"
    CENTER = "center"
    END = "end"
    STRETCH = "stretch"


class MainAxisSize(Enum):
    """主轴尺寸策略"""

    MIN = "min"
    MAX = "max"


class StackFit(Enum):
    """Stack 子组件尺寸策略"""

    LOOSE = "loose"
    EXPAND = "expand"


class StackAlignment(Enum):
    """Stack 非定位子组件对齐方式"""

    TOP_LEFT = "top_left"
    TOP_CENTER = "top_center"
    TOP_RIGHT = "top_right"
    CENTER_LEFT = "center_left"
    CENTER = "center"
    CENTER_RIGHT = "center_right"
    BOTTOM_LEFT = "bottom_left"
    BOTTOM_CENTER = "bottom_center"
    BOTTOM_RIGHT = "bottom_right"


class WrapAlignment(Enum):
    """Wrap 主轴对齐方式"""

    START = "start"
    CENTER = "center"
    END = "end"
    SPACE_BETWEEN = "space_between"
    SPACE_AROUND = "space_around"
    SPACE_EVENLY = "space_evenly"


class WrapCrossAlignment(Enum):
    """Wrap 交叉轴对齐方式（行/列内子组件的对齐）"""

    START = "start"
    CENTER = "center"
    END = "end"


class RunAlignment(Enum):
    """Wrap 行/列对齐方式（多行/列之间的对齐，类似 WrapAlignment 但作用于交叉轴）"""

    START = "start"
    CENTER = "center"
    END = "end"
    SPACE_BETWEEN = "space_between"
    SPACE_AROUND = "space_around"
    SPACE_EVENLY = "space_evenly"


class WrapDirection(Enum):
    """Wrap 排列方向"""

    HORIZONTAL = "horizontal"
    VERTICAL = "vertical"


class FlexFit(Enum):
    """Flexible 适应方式（Flutter FlexFit）"""

    LOOSE = "loose"
    TIGHT = "tight"


class ContainerAlignment(Enum):
    """Container 子组件对齐方式"""

    TOP_LEFT = "top_left"
    TOP_CENTER = "top_center"
    TOP_RIGHT = "top_right"
    CENTER_LEFT = "center_left"
    CENTER = "center"
    CENTER_RIGHT = "center_right"
    BOTTOM_LEFT = "bottom_left"
    BOTTOM_CENTER = "bottom_center"
    BOTTOM_RIGHT = "bottom_right"


class ScrollDirection(Enum):
    """滚动方向

    ``BOTH`` 仅由 ScrollView 支持（两轴同时滚动）；ListView / Scrollbar 只接受单轴。
    """

    VERTICAL = "vertical"
    HORIZONTAL = "horizontal"
    BOTH = "both"


class ScrollPhysics(Enum):
    """滚动物理效果"""

    CLAMPING = "clamping"


class ScrollbarMode(Enum):
    """滚动条显示模式"""

    ALWAYS = "always"
    AUTO = "auto"
    HOVER = "hover"
    THUMB_ONLY = "thumb_only"
    NEVER = "never"


# ==================== 对话框相关枚举 ====================


class ModalType(Enum):
    """反馈模态框语义（Modal 服务 / Modal 组件；对齐 Ant Design ``Modal.method``）。"""

    INFO = "info"
    CONFIRM = "confirm"
    SUCCESS = "success"
    WARNING = "warning"
    ERROR = "error"


# ==================== 抽屉方向枚举 ====================


class DrawerPlacement(Enum):
    """Drawer 放置方向（AntD placement）。"""

    LEFT = "left"
    RIGHT = "right"
    TOP = "top"
    BOTTOM = "bottom"


# ==================== 步骤条方向枚举 ====================


class StepsOrientation(Enum):
    """步骤条方向。"""

    HORIZONTAL = "horizontal"
    VERTICAL = "vertical"


# ==================== 描述列表布局枚举 ====================


class DescriptionsLayout(Enum):
    """Descriptions 布局：标签与内容左右排列 / 上下排列。"""

    HORIZONTAL = "horizontal"
    VERTICAL = "vertical"


# ==================== 结果页状态枚举 ====================


class ResultStatus(Enum):
    """Result 状态（HTTP 状态码不显示图标，显示大字状态码）。"""

    SUCCESS = "success"
    ERROR = "error"
    INFO = "info"
    WARNING = "warning"
    HTTP_403 = "403"
    HTTP_404 = "404"
    HTTP_500 = "500"


# ==================== 图片填充模式枚举 ====================


class ImageFit(Enum):
    """图片填充模式枚举"""

    FILL = "fill"
    CONTAIN = "contain"
    COVER = "cover"
    NONE = "none"


# ==================== 浮层方向枚举 ====================


class OverlaySide(Enum):
    """浮层相对锚点的首选放置方向（Tooltip / Popover / 锚定浮层的统一枚举）。"""

    TOP = "top"
    BOTTOM = "bottom"
    LEFT = "left"
    RIGHT = "right"

    @property
    def opposite(self) -> "OverlaySide":
        return _OPPOSITE_OVERLAY_SIDE[self]

    @classmethod
    def coerce(cls, value: Union["OverlaySide", str]) -> "OverlaySide":
        """把枚举或字符串（大小写不敏感）转换为 ``OverlaySide``。"""
        if isinstance(value, cls):
            return value
        try:
            return cls(str(value).strip().lower())
        except ValueError:
            expected = ", ".join(side.value for side in cls)
            raise ValueError(f"Unknown overlay side {value!r}, expected one of: {expected}")


_OPPOSITE_OVERLAY_SIDE = {
    OverlaySide.TOP: OverlaySide.BOTTOM,
    OverlaySide.BOTTOM: OverlaySide.TOP,
    OverlaySide.LEFT: OverlaySide.RIGHT,
    OverlaySide.RIGHT: OverlaySide.LEFT,
}

# 旧名兼容（A4）：类型身份统一为 OverlaySide，成员值不变
TooltipPosition = OverlaySide
PopoverPosition = OverlaySide


class PerfOverlayCorner(Enum):
    """性能浮层停靠角（窗口客户区四角，随窗口 resize 自动跟随）。"""

    TOP_LEFT = "topLeft"
    TOP_RIGHT = "topRight"
    BOTTOM_LEFT = "bottomLeft"
    BOTTOM_RIGHT = "bottomRight"


# ==================== 菜单模式枚举 ====================


class MenuMode(Enum):
    """菜单模式。

    - ``HORIZONTAL``：水平菜单（子菜单浮层）；
    - ``VERTICAL``：纵向菜单（子菜单右侧浮层，antd vertical 默认模式）；
    - ``INLINE``：纵向内联展开（antd inline；``inline_collapsed`` 时子菜单改浮层）。

    0.11 曾把 vertical 迁移为 inline + open_keys=[]；当前版本按 antd 语义重新提供
    ``VERTICAL``（子菜单浮层、不内联撑高菜单）。
    """

    HORIZONTAL = "horizontal"
    VERTICAL = "vertical"
    INLINE = "inline"


class MenuTriggerAction(Enum):
    """子菜单浮层打开方式（antd Menu triggerSubMenuAction）。"""

    HOVER = "hover"
    CLICK = "click"


# ==================== 级联选择展开方式枚举 ====================


class CascaderExpandTrigger(Enum):
    """Cascader 子级展开方式（click / hover）。"""

    CLICK = "click"
    HOVER = "hover"


# ==================== 触发方式枚举 ====================


class TriggerMode(Enum):
    """触发方式枚举 - 用于 Popover / Tooltip（click / hover / focus）"""

    CLICK = "click"
    HOVER = "hover"
    FOCUS = "focus"


# ==================== 表格列对齐枚举 ====================


class TableColumnAlign(Enum):
    """表格列对齐方式枚举"""

    LEFT = "left"
    CENTER = "center"
    RIGHT = "right"


# ==================== 表格单元格类型枚举 ====================


class TableCellType(Enum):
    """表格单元格类型枚举"""

    TEXT = "text"
    LINK = "link"
    PROGRESS = "progress"
    CHECKBOX = "checkbox"
    RADIO = "radio"  # 单选
    IMAGE = "image"  # 图片


# ==================== 表格列宽模式枚举 ====================


class TableWidthMode(Enum):
    """表格列宽模式枚举（容器级）"""

    FIXED = "fixed"  # 按指定宽度，剩余均分
    ADAPTIVE = "adaptive"  # 适应容器宽度，按比例分配
    AUTO = "auto"  # 按内容自动计算宽度


class TableColumnWidthMode(Enum):
    """单列宽度模式枚举（参考 VTable）

    - FIXED: 使用 width 指定的固定值（默认）
    - AUTO: 按内容自适应（受 min_width/max_width 约束）
    - MIN: 最小宽度，剩余空间由该列吸收（width 作为最小值）
    - MAX: 最大宽度，按内容计算但不超过 width
    """

    FIXED = "fixed"
    AUTO = "auto"
    MIN = "min"
    MAX = "max"


# ==================== 表格选择模式枚举 ====================


# ==================== 通知位置枚举 ====================


class NotificationPosition(Enum):
    """通知位置枚举（取值对齐 Ant Design ``placement``）"""

    TOP = "top"
    TOP_LEFT = "topLeft"
    TOP_RIGHT = "topRight"
    BOTTOM = "bottom"
    BOTTOM_LEFT = "bottomLeft"
    BOTTOM_RIGHT = "bottomRight"


# ==================== 排序方向枚举 ====================


class SortOrder(Enum):
    """排序方向枚举（取值对齐 Ant Design sorter order）"""

    ASCEND = "ascend"
    DESCEND = "descend"


# ==================== 路由切换过渡枚举 ====================


class RouteTransition(Enum):
    """RouterView 页面切换过渡（默认 ``NONE`` = 立即替换，保持旧行为）。

    ``SLIDE_LEFT`` 表示前进时页面整体向左移动：旧页向左退出、新页从右侧进入；
    ``SLIDE_RIGHT`` / ``SLIDE_UP`` / ``SLIDE_DOWN`` 同理。方向性过渡在
    ``router.back()`` 时自动反向。字符串参数经 ``convert_enum`` 统一归一化
    （``"slide-left"`` / ``"slideLeft"`` / ``"SLIDE_LEFT"`` 等价）。
    """

    NONE = "none"
    FADE = "fade"
    SLIDE_LEFT = "slide_left"
    SLIDE_RIGHT = "slide_right"
    SLIDE_UP = "slide_up"
    SLIDE_DOWN = "slide_down"

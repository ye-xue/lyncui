"""
GUI框架核心模块
包含响应式系统、路由系统、焦点管理、Z轴管理、定时器管理、事件循环和动画管理

``__all__`` 只列用户原语（响应式 / store / 动画 / 事件 / 路由等）；
内部机械（``bind`` / ``SchedulerBinding`` / ``EventLoop`` / ``FocusManager`` /
``TimerManager`` / ``AnimationManager`` 等）保留模块属性，按显式路径导入。
"""

from .animation import (
    Animatable as Animatable,
)
from .animation import (
    Animation,
    AnimationController,
    AnimationFrame,
    AnimationGroup,
    ColorTween,
    CubicBezierCurve,
    Curve,
    CurvedAnimation,
    Curves,
    EaseInCurve,
    EaseInOutCurve,
    EaseOutCurve,
    FlippedTweenSequence,
    LinearCurve,
    ParallelAnimationGroup,
    SequentialAnimationGroup,
    Tween,
    TweenSequence,
    curve_from_css,
)
from .animation import (
    AnimationManager as AnimationManager,
)
from .app_context import get_active_window, get_current_app
from .app_context import set_active_window as set_active_window
from .app_context import set_current_app as set_current_app
from .background import BackgroundTask, ProcessTaskHandle, run_in_background
from .binding import bind as bind
from .context import Context, create_context, use_context
from .event_loop import EventLoop as EventLoop
from .event_loop import PriorityTask as PriorityTask
from .event_loop import TaskPriority
from .events import (
    CustomEvent,
    DpiChangedEvent,
    DpiChangedInputEvent,
    DragEvent,
    DragInputEvent,
    DropFilesEvent,
    DropFilesInputEvent,
    Event,
    EventType,
    FocusEvent,
    FocusInputEvent,
    ImePurpose,
    KeyEvent,
    KeyInputEvent,
    ModifiersEvent,
    ModifiersInputEvent,
    MonitorChangedEvent,
    MonitorChangedInputEvent,
    MouseEvent,
    MouseInputEvent,
    PaintEvent,
    ScrollEvent,
    ScrollInputEvent,
    WindowEvent,
    WindowInputEvent,
)
from .focus_manager import FocusManager as FocusManager
from .frame_metrics import FrameMetrics as FrameMetrics
from .graphics import DEFAULT_FALLBACK_FAMILIES, Color, Font, Rect
from .logger import logger
from .perf_stats import PerfStats as PerfStats
from .reactive import (
    batch,
    create_effect,
    create_memo,
    create_root,
    create_signal,
    is_reactive,
    on,
    on_cleanup,
    untrack,
)
from .router import RouteConfig, Router, RouteRecord
from .scheduler import SchedulerBinding as SchedulerBinding
from .scheduler import SchedulerPhase as SchedulerPhase
from .selector import Selector, create_selector
from .store import (
    StoreNode,
    create_store,
    is_store,
    produce,
    reconcile,
    unwrap,
)
from .timer_manager import TimerManager as TimerManager

__all__ = [
    # ✅ 图形基础类型（平台无关的纯值类型，统一资源）
    "Rect",  # 矩形区域（浮点数）
    "Color",  # 颜色（框架颜色 API 的唯一权威定义）
    "Font",  # 字体
    "DEFAULT_FALLBACK_FAMILIES",  # 默认字体回退链
    # SolidJS 风格响应式系统
    "create_signal",  # 创建信号，返回 (getter, setter)
    "create_memo",  # 创建计算属性，返回 getter
    "create_effect",  # 创建副作用，返回 cleanup 函数
    "create_root",  # 在独立 owner 下执行，返回 disposer
    "on_cleanup",  # 注册清理函数到当前 owner（effect 重跑/owner dispose 时执行）
    # 批量更新
    "batch",  # 批量更新上下文管理器
    "untrack",  # 读取时不建立依赖追踪
    # ✅ 响应式判断工具
    "is_reactive",  # 判断是否是响应式 getter
    "on",  # 指定依赖的监听包装器（配合 create_effect / create_memo 使用）
    # ✅ 细粒度 store（SolidJS createStore）
    "create_store",  # 创建响应式 store，返回 (store, set_store)
    "produce",  # draft 突变包装（set_store(produce(fn))）
    "reconcile",  # 引用保留式整体替换包装（set_store(reconcile(data))）
    "unwrap",  # 返回 store 原始数据引用
    "is_store",  # store 类型守卫
    "StoreNode",  # store 代理类型（高级用法）
    # ✅ key 化选择（SolidJS createSelector）
    "create_selector",  # 创建 key 化选择器谓词（列表选中态 O(1) 更新）
    "Selector",  # 选择器类型（可调用谓词 + dispose）
    # ✅ 上下文注入（SolidJS createContext / useContext）
    "create_context",  # 创建上下文令牌（跨层级依赖注入）
    "use_context",  # 读取最近 Provider 注入值（setup 阶段调用）
    "Context",  # 上下文令牌类型
    # 路由系统
    "Router",
    "RouteConfig",
    "RouteRecord",
    # ✅ 任务优先级
    "TaskPriority",  # 任务优先级枚举
    # ✅ 动画管理
    "AnimationFrame",  # 动画帧数据
    "AnimationController",  # 动画控制器（forward/reverse/repeat）
    "CurvedAnimation",  # 缓动动画（对父级进度应用曲线）
    "Animation",  # 类型化动画值（Tween + 动画源 → 自动插值）
    "AnimationGroup",  # 动画组基类
    "ParallelAnimationGroup",  # 并行动画组
    "SequentialAnimationGroup",  # 顺序动画组
    # ✅ 缓动曲线
    "Curve",  # 缓动曲线基类
    "LinearCurve",  # 线性曲线
    "EaseInCurve",  # 缓入曲线
    "EaseOutCurve",  # 缓出曲线
    "EaseInOutCurve",  # 缓入缓出曲线
    "CubicBezierCurve",  # 三次贝塞尔曲线
    "Curves",  # 常用缓动曲线预设
    "curve_from_css",  # CSS 缓动声明 → Curve（主题 easing token 消费入口）
    # ✅ 补间动画
    "Tween",  # 值补间（线性插值）
    "ColorTween",  # 颜色补间（RGB 插值）
    "TweenSequence",  # 多段补间串联（Flutter TweenSequence）
    "FlippedTweenSequence",  # 反向多段补间（Flutter FlippedTweenSequence）
    # ✅ 事件系统核心类型
    "EventType",  # 事件类型枚举
    "Event",  # 事件基类
    "MouseEvent",  # 鼠标事件数据
    "KeyEvent",  # 键盘事件数据
    "ModifiersEvent",  # 修饰键状态数据
    "WindowEvent",  # 窗口事件数据
    "FocusEvent",  # 焦点事件数据
    "ScrollEvent",  # 滚动事件数据
    "MouseInputEvent",  # 鼠标事件
    "KeyInputEvent",  # 键盘事件
    "ModifiersInputEvent",  # 修饰键状态变化事件
    "WindowInputEvent",  # 窗口事件
    "FocusInputEvent",  # 焦点事件
    "ScrollInputEvent",  # 滚动事件
    "DropFilesInputEvent",  # 文件拖放事件
    "DragEvent",  # 拖拽悬停事件数据
    "DragInputEvent",  # 拖拽悬停事件
    "DpiChangedInputEvent",  # DPI 变化事件
    "MonitorChangedInputEvent",  # 显示器变化事件
    "DropFilesEvent",  # 文件拖放事件数据
    "DpiChangedEvent",  # DPI 变化事件数据
    "MonitorChangedEvent",  # 显示器变化事件数据
    "PaintEvent",  # 绘制事件
    "CustomEvent",  # 自定义事件
    "ImePurpose",  # IME 输入目的枚举
    # ✅ 日志
    "logger",  # 统一日志实例
    # ✅ 后台任务
    "run_in_background",  # 后台执行耗时函数（线程 / 进程），结果回主线程
    "BackgroundTask",  # 后台任务句柄（取消/状态查询/终止）
    "ProcessTaskHandle",  # 子进程内收到的精简任务句柄（is_cancelled）
    "get_active_window",  # 最近获得焦点的窗口（MRU）
    "get_current_app",  # 当前活动的 App
]

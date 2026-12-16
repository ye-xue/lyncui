"""Window 平台窗口 API 门面（T4.1 拆分）

把大量「转发到 ``IWindow``」的公开方法从 ``Window`` 拆出。这些方法只读写
``_platform_window`` 等窗口状态，不涉及布局/绘制/事件路由逻辑；``Window``
通过继承获得同名公开入口（公开 API 与 MRO 语义保持不变）。

未迁入的方法（``resize`` / ``set_bounds`` / ``set_icon`` /
``_finalize_platform_setup`` 等）依赖 ``Window`` 的 title/width/height/
icon_path 属性或托盘控制器，保留在 ``ui/window.py``。
"""

from typing import Any, Callable, Optional, Tuple

from ...core import Rect
from ...core.events import ImePurpose
from ...platform import CursorType, IWindow, MonitorInfo, TaskbarProgressState, WindowState, get_system


class WindowPlatformFacade:
    """平台窗口能力转发（由 ``Window`` 继承，方法内只使用下列窗口状态）。"""

    # 由 Window.__init__ 提供（仅类型声明，不产生运行时属性）
    _platform_window: Optional[IWindow]
    _renderer: Any
    _close_handler: Optional[Callable[[], bool]]
    _scale_factor: float
    _corner_radius: float
    _title_bar: bool
    _frame: bool
    _size_constraints_spec: Optional[Tuple[int, int, int, int]]

    # ==================== 位置与尺寸 ====================

    def move_to(self, x: int, y: int):
        """
        移动窗口到指定位置（屏幕坐标）

        Args:
            x: 新的 x 坐标（屏幕坐标）
            y: 新的 y 坐标（屏幕坐标）
        """
        if self._platform_window is None:
            return

        self._platform_window.set_position(x, y)

    def get_position(self) -> tuple:
        """
        获取窗口位置

        Returns:
            (x, y) 元组，表示窗口的左上角坐标
        """
        if self._platform_window is None:
            return (0, 0)

        return self._platform_window.get_position()

    def get_cursor_position(self) -> tuple:
        """
        获取鼠标光标的全局屏幕坐标

        Returns:
            (x, y) 元组
        """
        return get_system().get_cursor_position()

    def get_size(self) -> tuple:
        """
        获取窗口客户区大小（逻辑像素）

        Returns:
            (width, height) 元组，表示客户区的逻辑宽度和高度
        """
        if self._platform_window is None:
            return (0, 0)

        physical_width, physical_height = self._platform_window.get_size()

        # 转换为逻辑尺寸（系统 DPI × 自定义缩放；与 _on_paint 的换算口径一致）
        dpi_scale = self._platform_window.get_dpi_scale()
        total_scale = dpi_scale * getattr(self, "_scale_factor", 1.0)
        logical_width = int(physical_width / total_scale)
        logical_height = int(physical_height / total_scale)

        return (logical_width, logical_height)

    # ==================== 透明度 / 置顶 ====================

    def set_opacity(self, opacity: float) -> bool:
        """
        设置窗口透明度

        Args:
            opacity: 透明度 (0.0-1.0)，1.0 为完全不透明

        Returns:
            是否成功
        """
        if self._platform_window is None:
            return False
        return self._platform_window.set_opacity(opacity)

    def get_opacity(self) -> float:
        """获取窗口透明度"""
        if self._platform_window is None:
            return 1.0
        return self._platform_window.get_opacity()

    def set_topmost(self, topmost: bool = True):
        """设置窗口置顶"""
        if self._platform_window is not None:
            self._platform_window.set_topmost(topmost)

    def is_topmost(self) -> bool:
        """检查窗口是否置顶"""
        if self._platform_window is None:
            return False
        return self._platform_window.is_topmost()

    # ==================== 标题栏 / 系统边框 ====================
    #
    # 两个维度正交（对齐 Electron ``frame`` + ``thickFrame``）：标题栏控制
    # 顶部 caption，系统边框控制缩放粗边框 / 投影 / Aero Snap。组合语义由
    # 平台实现负责，窗口层只同步状态并转发。

    def show_title_bar(self):
        """显示系统标题栏（caption）"""
        self._title_bar = True
        if self._platform_window is not None:
            self._platform_window.set_title_bar_visible(True)

    def hide_title_bar(self):
        """隐藏系统标题栏（caption）；系统边框状态保持不变"""
        self._title_bar = False
        if self._platform_window is not None:
            self._platform_window.set_title_bar_visible(False)

    def toggle_title_bar(self):
        """切换系统标题栏（caption）显示/隐藏"""
        if self.is_title_bar_visible():
            self.hide_title_bar()
        else:
            self.show_title_bar()

    def is_title_bar_visible(self) -> bool:
        """检查系统标题栏（caption）是否可见"""
        if self._platform_window is None:
            return bool(self._title_bar)
        return self._platform_window.is_title_bar_visible()

    def set_frame_visible(self, visible: bool):
        """设置系统边框（可缩放粗边框 / 投影 / Aero Snap）是否可见

        与 :meth:`show_title_bar` / :meth:`hide_title_bar` 正交。平台未实现
        该能力时只记录状态（向后兼容旧后端）。

        Args:
            visible: True 保留系统边框，False 移除系统边框
        """
        self._frame = bool(visible)
        if self._platform_window is None:
            return
        setter = getattr(self._platform_window, "set_frame_visible", None)
        if setter is not None:
            setter(self._frame)

    def is_frame_visible(self) -> bool:
        """检查系统边框是否可见"""
        if self._platform_window is None:
            return bool(self._frame)
        getter = getattr(self._platform_window, "is_frame_visible", None)
        if getter is None:
            return bool(self._frame)
        return bool(getter())

    def set_corner_radius(self, radius: float):
        """设置窗口圆角半径（逻辑像素，0 表示直角）

        仅无边框窗口（``title_bar=False``）可见生效；最大化 / 最小化 / 全屏时
        平台会自动取消裁切，恢复普通状态后重新裁切。

        Args:
            radius: 圆角半径（逻辑像素，负数按 0 处理）
        """
        value = max(0.0, float(radius))
        self._corner_radius = value
        if self._platform_window is not None:
            self._platform_window.set_corner_radius(value)

    def get_corner_radius(self) -> float:
        """获取窗口圆角半径（逻辑像素）"""
        return self._corner_radius

    # ==================== 尺寸约束 / 关闭处理器 ====================

    def set_size_constraints(self, min_width: int = 0, min_height: int = 0, max_width: int = 0, max_height: int = 0):
        """
        设置窗口大小约束（逻辑像素客户区尺寸）

        Args:
            min_width: 最小客户区宽度（逻辑像素，0 表示无限制）
            min_height: 最小客户区高度（逻辑像素，0 表示无限制）
            max_width: 最大客户区宽度（逻辑像素，0 表示无限制）
            max_height: 最大客户区高度（逻辑像素，0 表示无限制）
        """
        self._size_constraints_spec = (
            max(0, int(min_width)),
            max(0, int(min_height)),
            max(0, int(max_width)),
            max(0, int(max_height)),
        )
        self._apply_size_constraints()

    def clear_size_constraints(self):
        """清除窗口大小约束"""
        self._size_constraints_spec = None
        self._apply_size_constraints()

    def _apply_size_constraints(self) -> None:
        """把已保存的逻辑约束下发给平台窗口（未附加平台窗口时暂存）。"""
        if self._platform_window is None:
            return
        spec = self._size_constraints_spec
        if spec is None:
            self._platform_window.clear_size_constraints()
        else:
            self._platform_window.set_size_constraints(*spec)

    def on_close(self, handler: Callable[[], bool]):
        """
        设置窗口关闭处理器（返回 False 阻止关闭）

        处理器由 ``handle_event`` 的 WINDOW_CLOSE 分支同步调用。关闭策略归 UI 层，
        平台窗口只负责把 WM_CLOSE 转换为 WINDOW_CLOSE 事件。

        Args:
            handler: 关闭处理函数，返回 True 允许关闭，False 阻止关闭
        """
        self._close_handler = handler

    def remove_close_handler(self):
        """移除窗口关闭处理器（恢复默认关闭行为）"""
        self._close_handler = None

    # ==================== 显示状态 ====================

    def focus(self):
        """将焦点设置到窗口"""
        if self._platform_window is not None:
            self._platform_window.focus()

    def has_focus(self) -> bool:
        """检查窗口是否有焦点"""
        if self._platform_window is None:
            return False
        return self._platform_window.has_focus()

    def minimize(self):
        """
        最小化窗口
        """
        if self._platform_window is not None:
            self._platform_window.minimize()

    def maximize(self):
        """
        最大化窗口
        """
        if self._platform_window is not None:
            self._platform_window.maximize()

    def restore(self):
        """
        恢复窗口（从最小化/最大化状态恢复）
        """
        if self._platform_window is not None:
            self._platform_window.restore()

    def show(self):
        """显示窗口（使其可见），并恢复帧循环（隐藏期间被挂起）。"""
        if self._platform_window is not None:
            self._platform_window.show()
        resume = getattr(self, "_resume_frame_loop", None)
        if callable(resume):
            resume()

    def hide(self):
        """隐藏窗口（不可见但仍存在），并挂起帧循环（不可见窗口不再出帧）。"""
        if self._platform_window is not None:
            self._platform_window.hide()
        suspend = getattr(self, "_suspend_frame_loop", None)
        if callable(suspend):
            suspend()

    def is_visible(self) -> bool:
        """
        检查窗口是否可见

        Returns:
            如果窗口可见返回 True，否则返回 False
        """
        if self._platform_window is None:
            return False
        return self._platform_window.is_visible()

    def is_minimized(self) -> bool:
        """
        检查窗口是否最小化

        Returns:
            如果窗口最小化返回 True，否则返回 False
        """
        if self._platform_window is None:
            return False
        return self._platform_window.is_minimized()

    def is_maximized(self) -> bool:
        """
        检查窗口是否最大化

        Returns:
            如果窗口最大化返回 True，否则返回 False
        """
        if self._platform_window is None:
            return False
        return self._platform_window.is_maximized()

    # ==================== 全屏 ====================

    def enter_fullscreen(self):
        """
        进入全屏模式
        """
        if self._platform_window is not None:
            self._platform_window.enter_fullscreen()

    def exit_fullscreen(self):
        """
        退出全屏模式
        """
        if self._platform_window is not None:
            self._platform_window.exit_fullscreen()

    def toggle_fullscreen(self):
        """
        切换全屏模式（如果全屏则退出，否则进入）
        """
        if self._platform_window is not None:
            if self.is_fullscreen():
                self.exit_fullscreen()
            else:
                self.enter_fullscreen()

    def is_fullscreen(self) -> bool:
        """
        检查窗口是否处于全屏模式

        Returns:
            如果窗口全屏返回 True，否则返回 False
        """
        if self._platform_window is None:
            return False
        return self._platform_window.is_fullscreen()

    # ==================== 任务栏状态控制 ====================
    # 这些方法是 IWindow 任务栏接口的薄包装，
    # 内部自动传入 self.hwnd，避免调用方重复传递窗口句柄。

    def set_taskbar_progress(self, current: int, total: int) -> bool:
        """
        在任务栏按钮上显示进度

        Args:
            current: 当前进度值（>=0）
            total: 总进度值（>0，current/total 为进度比例）

        Returns:
            平台支持且设置成功返回 True，不支持返回 False
        """
        if self._platform_window is None:
            return False
        return self._platform_window.set_taskbar_progress(current, total)

    def set_taskbar_progress_state(self, state: TaskbarProgressState) -> bool:
        """
        设置任务栏进度状态（颜色/动画）

        Args:
            state: 进度状态

        Returns:
            平台支持且设置成功返回 True，不支持返回 False
        """
        if self._platform_window is None:
            return False
        return self._platform_window.set_taskbar_progress_state(state)

    def clear_taskbar_progress(self) -> bool:
        """
        清除任务栏进度显示

        Returns:
            平台支持且清除成功返回 True
        """
        if self._platform_window is None:
            return False
        return self._platform_window.clear_taskbar_progress()

    def flash_taskbar(self, count: int = 3, timeout_ms: int = 0) -> bool:
        """
        闪烁任务栏按钮以请求用户注意

        Args:
            count: 闪烁次数（0 表示持续到窗口获得焦点为止）
            timeout_ms: 闪烁持续时间（ms），0 表示使用系统默认

        Returns:
            平台支持且触发成功返回 True
        """
        if self._platform_window is None:
            return False
        return self._platform_window.flash_taskbar(count, timeout_ms)

    def stop_flash_taskbar(self) -> bool:
        """
        停止任务栏闪烁

        Returns:
            平台支持且停止成功返回 True
        """
        if self._platform_window is None:
            return False
        return self._platform_window.stop_flash_taskbar()

    def supports_taskbar_progress(self) -> bool:
        """当前平台/窗口是否支持任务栏进度显示"""
        if self._platform_window is None:
            return False
        return self._platform_window.supports_taskbar_progress()

    def supports_taskbar_flash(self) -> bool:
        """当前平台/窗口是否支持任务栏闪烁"""
        if self._platform_window is None:
            return False
        return self._platform_window.supports_taskbar_flash()

    # ==================== 绘制与刷新 ====================

    def invalidate(self, rect: Optional[Rect] = None):
        """
        使窗口指定区域无效化，触发异步重绘

        Args:
            rect: 需要重绘的区域（逻辑像素），None 表示整个客户区
        """
        if self._platform_window is not None:
            self._platform_window.invalidate_rect(rect)

    def update(self):
        """立即更新窗口（同步发送 WM_PAINT，绕过帧调度）

        ⚠️ 内部调试/测试用途。常规帧请求：
        - 事件驱动重绘：``invalidate()``
        - 动画帧：由帧调度器（``schedule_repaint``）驱动
        """
        if self._platform_window is not None:
            self._platform_window.update()

    def set_cursor(self, cursor_type: CursorType):
        """设置窗口鼠标光标

        Args:
            cursor_type: 光标类型（CursorType 枚举）
        """
        if self._platform_window is not None:
            self._platform_window.set_cursor(cursor_type)

    def get_client_rect(self) -> Optional[Rect]:
        """
        获取窗口客户区矩形（逻辑像素）

        Returns:
            客户区 Rect，未就绪返回 None
        """
        if self._platform_window is not None:
            return self._platform_window.get_client_rect()
        return None

    def get_refresh_rate(self) -> int:
        """
        获取窗口所在显示器的刷新率

        Returns:
            刷新率（Hz），未就绪返回 0
        """
        if self._platform_window is not None:
            return self._platform_window.get_monitor_refresh_rate()
        return 0

    # ==================== 显示器 ====================

    def get_monitor(self) -> Optional[MonitorInfo]:
        """获取窗口所在显示器信息

        Returns:
            MonitorInfo（物理像素坐标 + dpi_scale + refresh_rate）；未就绪返回 None
        """
        if self._platform_window is None:
            return None
        return self._platform_window.get_monitor()

    def move_to_monitor(self, monitor_id: int) -> bool:
        """将窗口移动到指定显示器

        保持窗口在源工作区的相对位置比例，迁移到目标工作区的对应位置。
        monitor_id 来自 ``get_monitor().id`` 或
        ``get_system().get_monitors()[i].id``。

        Args:
            monitor_id: 目标显示器 ID（``MonitorInfo.id``）

        Returns:
            移动成功返回 True
        """
        if self._platform_window is None:
            return False
        return bool(self._platform_window.move_to_monitor(monitor_id))

    # ==================== 状态持久化 ====================

    def save_state(self) -> Optional[WindowState]:
        """保存窗口状态快照（位置/尺寸/最大化/最小化状态，用于持久化）

        Returns:
            WindowState 快照；未就绪或失败返回 None
        """
        if self._platform_window is None:
            return None
        return self._platform_window.save_state()

    def restore_state(self, state: WindowState) -> bool:
        """恢复 ``save_state()`` 保存的窗口状态

        Args:
            state: 由 ``save_state()`` 返回的状态快照

        Returns:
            恢复成功返回 True
        """
        if self._platform_window is None or state is None:
            return False
        return bool(self._platform_window.restore_state(state))

    # ==================== 文件拖放 ====================

    def enable_file_drop(self, enabled: bool = True):
        """启用/禁用文件拖放（拖入触发悬停事件、落下触发 ``on_drop_files`` 回调）

        构造时已提供 ``on_drop_files`` 的窗口由 ``run()`` 自动启用；
        运行期后赋值回调时需显式调用本方法。禁用后外部拖拽悬停显示
        禁止光标（Windows 后端通过 OLE IDropTarget 拒绝实现）。启用后
        Windows 后端通过 OLE IDropTarget 产出 DRAG_ENTER / DRAG_OVER /
        DRAG_LEAVE 悬停事件与 DROP_FILES 落下事件。

        Args:
            enabled: True 启用，False 禁用
        """
        if self._platform_window is not None:
            self._platform_window.enable_file_drop(enabled)

    # ==================== 无边框拖拽 ====================

    def start_drag(self):
        """启动无边框窗口拖拽（由系统接管，窗口跟随鼠标移动）

        **阻塞**到拖拽结束，期间鼠标事件由系统 move 循环消费，不会再派发给
        UI。优先使用 ``DragArea`` 组件（自动处理阈值 / 子组件守卫 / 双击
        最大化）；手写事件处理时请改用 :meth:`begin_drag` 而不是本方法。
        """
        if self._platform_window is not None:
            self._platform_window.start_drag()

    # ==================== IME 输入法控制 ====================

    def set_ime_allowed(self, allowed: bool):
        """
        启用/禁用 IME 输入法

        Args:
            allowed: True 启用，False 禁用
        """
        if self._platform_window is not None:
            self._platform_window.set_ime_allowed(allowed)

    def set_ime_purpose(self, purpose: ImePurpose):
        """
        设置 IME 输入用途（影响候选词行为）

        Args:
            purpose: 输入用途（ImePurpose 枚举）
        """
        if self._platform_window is not None:
            self._platform_window.set_ime_purpose(purpose)

    def set_ime_cursor_area(self, x: float, y: float, width: float, height: float):
        """
        设置 IME 候选窗口位置（基于组件的插入符位置）

        Args:
            x: 候选窗口左上角 x（逻辑像素）
            y: 候选窗口左上角 y（逻辑像素）
            width: 候选窗口宽度
            height: 候选窗口高度
        """
        if self._platform_window is not None:
            self._platform_window.set_ime_cursor_area(x, y, width, height)

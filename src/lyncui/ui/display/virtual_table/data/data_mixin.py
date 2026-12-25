"""VirtualTable 数据访问 + key 索引 Mixin

从原 __init__.py 拆分而来。负责：
- records 属性访问与 setter
- row_key 索引懒构建与失效
- 显示行索引 → 数据行索引映射（排序）

数据调整统一走响应式信号（create_signal），表格通过 bind() 自动订阅更新。

参考 VTable 的 DataSource/CachedDataSource：数据层管理原始数据，
排序通过索引映射实现，不修改原始数据顺序。

选择态约定（VT13）：``row_key`` 是选择态的编码依据。运行期重排 / 增删行时
**必须提供稳定 ``row_key``**；无 ``row_key`` 时选择按数组下标编码，数据整体
替换会直接清空选择，不会按位置猜测迁移（否则头部插入行会让选择静默漂移）。
"""

from typing import TYPE_CHECKING, Any, Callable, Dict, List, Optional, Tuple, cast

if TYPE_CHECKING:
    from ....core import Component
    from .._typing import VirtualTableHost


class VirtualTableDataMixin:
    """数据访问 + key 索引 mixin for VirtualTable"""

    _columns: List
    _data: List[Dict]
    # 内部生效行高函数（expandable 时叠加展开行）/ 用户传入值
    _row_height_func: Optional[Callable[[Dict, int], float]]
    _user_row_height_func: Optional[Callable[[Dict, int], float]]
    _key_index_cache: Optional[Dict[Any, int]]
    # 焦点单元格按显示行索引存储；数据/排序变化后由 _clamp_focused_cell 钳制（VT12）
    _focused_cell: Optional[Tuple[int, int]]
    scroll_offset: float
    # ===== 空 / 加载 / 错误三态（P0 F-TB-01/02/03）=====
    _empty_tip: Any
    _show_empty: bool
    _loading: bool
    _error: Optional[str]
    _on_retry: Optional[Callable]
    _state_view: Optional["Component"]
    _state_view_key: Optional[Tuple[Any, ...]]

    @property
    def data_source(self: Any) -> List[Dict]:
        """当前表全部数据（底层 list，不拷贝；整体替换请用 setter）。"""
        return cast(List[Dict], self._data)

    @data_source.setter
    def data_source(self: Any, value: List[Dict]):
        self._set_data(value)

    @property
    def row_count(self: "VirtualTableHost") -> int:
        return self._row_count

    @row_count.setter
    def row_count(self: "VirtualTableHost", value: int):
        self._row_count = value
        self._invalidate_content_cache()  # VT9/VT18：行数变化影响内容宽采样
        self._prune_selected_state()
        self._invalidate_sort()
        self._invalidate_key_index()
        self._rebuild_display()
        self.scroll_offset = 0.0
        self.request_layout()

    @property
    def row_builder(self: "VirtualTableHost") -> Optional[Callable[[int], Dict]]:
        return self._row_builder

    @row_builder.setter
    def row_builder(self: "VirtualTableHost", value: Optional[Callable[[int], Dict]]):
        self._row_builder = value
        self._invalidate_content_cache()  # VT9/VT18：行构建器变化影响内容
        self._prune_selected_state()
        self._invalidate_sort()
        self._invalidate_key_index()
        self._rebuild_display()
        self.request_layout()

    @property
    def columns(self: Any) -> List:
        return list(self._visible_user_columns())

    @columns.setter
    def columns(self: Any, value):
        self._columns = list(value or [])
        # 内部列（row_series_number / row_selection）由表格自建：
        # 替换用户列后必须重新插入，否则行号 / 选择列消失。
        if getattr(self, "_row_series_number", None) is not None:
            self._sync_row_series_column()
        if getattr(self, "_row_selection", None) is not None:
            self._sync_selection_column(self._row_selection)
        self._invalidate_content_cache()  # VT9：列定义变化必须重采样 AUTO/MAX 宽度
        self.request_layout()

    @property
    def row_key(self: "VirtualTableHost") -> Optional[str]:
        return self._row_key

    @row_key.setter
    def row_key(self: "VirtualTableHost", value: Optional[str]):
        new_key = value
        if self._row_key != new_key:
            self._row_key = new_key
            # 选择态以旧 key 编码，换 key 后旧值已无法解析：失效懒索引并清空，
            # 避免 get_select_records() 静默返回空 / 错记录（VT13）。
            self._invalidate_key_index()
            self._selected_keys.clear()
        self.request_repaint()

    @property
    def empty_tip(self: "VirtualTableHost"):
        """空数据提示。

        ``None`` 表示使用默认空态文案（「暂无数据」，对齐 antd ``emptyText``）；
        字符串为主文案；dict 支持 ``text``（主文案）/ ``icon``（图形）/ ``details``
        （次级说明）三个键。
        """
        return self._empty_tip

    @empty_tip.setter
    def empty_tip(self: "VirtualTableHost", value):
        if self._empty_tip == value:
            return
        self._empty_tip = value
        self.request_repaint()

    @property
    def show_empty(self: "VirtualTableHost") -> bool:
        """是否显示空态（``False`` 时不绘制空态，保留 opt-out）。"""
        return self._show_empty

    @show_empty.setter
    def show_empty(self: "VirtualTableHost", value: bool):
        normalized = bool(value)
        if self._show_empty == normalized:
            return
        self._show_empty = normalized
        # 空态虽为绘制型（不建子组件），仍统一请求重排 + 重绘，
        # 避免父布局缓存导致状态切换后首帧停留旧画面。
        self.request_layout()
        self.request_repaint()

    @property
    def loading(self: "VirtualTableHost") -> bool:
        """加载态：body 区居中显示 Spin，行保持绘制但交互被阻断。"""
        return self._loading

    @loading.setter
    def loading(self: "VirtualTableHost", value: bool):
        normalized = bool(value)
        if self._loading == normalized:
            return
        self._loading = normalized
        self._sync_state_view()
        self._after_state_changed()

    @property
    def error(self: "VirtualTableHost") -> Optional[str]:
        """错误态文案（含「原因」，None 表示无错误）。

        非空时在 body 区显示 Alert + 可选「重试」按钮，并用容器底色遮住
        陈旧数据行（错误不只靠颜色表达，由 Alert 标题 + 描述承担文本通道）。
        """
        return self._error

    @error.setter
    def error(self: "VirtualTableHost", value: Optional[str]):
        # 空串与 None 等价：既无错误内容，也不应进入阻断态
        normalized = None if value is None or not str(value) else str(value)
        if self._error == normalized:
            return
        self._error = normalized
        self._sync_state_view()
        self._after_state_changed()

    @property
    def on_retry(self: "VirtualTableHost") -> Optional[Callable]:
        """错误态重试回调（接收原生 ``Event``；None 不显示重试按钮）。"""
        return self._on_retry

    @on_retry.setter
    def on_retry(self: "VirtualTableHost", value: Optional[Callable]):
        if self._on_retry is value:
            return
        self._on_retry = value
        # 回调在状态视图构造时已烘焙进重试按钮 → 有错误态时重建状态视图
        if self._error:
            self._sync_state_view()
            self._after_state_changed()

    # ===== 状态子视图（loading / error；空态仍走绘制）=====

    def _state_view_kind(self: "VirtualTableHost") -> Optional[Tuple[Any, ...]]:
        """当前应显示的状态子视图标识（优先级：loading > error > 空态）。"""
        if self._loading:
            return ("loading",)
        if self._error:
            return ("error", self._error, self._on_retry)
        return None

    def _sync_state_view(self: "VirtualTableHost") -> None:
        """按状态惰性创建 / 替换 / 移除 ``_state_view`` 子组件。

        - loading → ``create_loading_view()``（居中 Spin，保持尺寸）；
        - error → ``create_error_view(error, on_retry=...)``（文本 + 可选重试）；
        - 无状态 → 从 children 移除并卸载（避免隐藏的 Spin 继续驱动帧循环）。
        """
        key = self._state_view_kind()
        if key == self._state_view_key:
            return
        current = self._state_view
        self._state_view = None
        self._state_view_key = None
        if current is not None and current.parent is self:
            self.remove_child(current)
        if key is None:
            return
        # 延迟导入共享三态基础设施：避免 ui 包初始化期与 display 组件的循环依赖
        from ...._empty_state import create_error_view, create_loading_view

        view: Component
        if self._loading:
            view = create_loading_view()
        else:
            view = create_error_view(self._error or "", on_retry=self._on_retry)
        self._state_view = view
        self._state_view_key = key
        self.add_child(view)

    def _after_state_changed(self: "VirtualTableHost") -> None:
        """状态切换后的统一收尾：阻断态清理悬停锚点 / 光标并重排重绘。"""
        if self._state_blocking():
            # 进入阻断态：hover / tooltip / 右键菜单锚点全部失效，光标恢复箭头
            self._reset_state_interaction()
            self._on_viewport_changed()
        self.request_layout()
        self.request_repaint()

    @property
    def row_height_func(self: "VirtualTableHost") -> Optional[Callable[[Dict, int], float]]:
        """用户行高函数（不含 expandable 的展开行高度叠加）。"""
        return self._user_row_height_func

    @row_height_func.setter
    def row_height_func(self: "VirtualTableHost", value: Optional[Callable[[Dict, int], float]]):
        self._user_row_height_func = value
        # expandable 时内部行高函数必须保持 _combined_row_height：
        # 直接写入用户函数会让展开行的高度叠加失效（P2）。
        if getattr(self, "_expandable", False):
            self._row_height_func = self._combined_row_height
        else:
            self._row_height_func = value
        self._invalidate_row_heights()
        self.request_layout()

    # ===== 数据访问 =====

    def _set_data(self: "VirtualTableHost", value: List[Dict]):
        """统一的数据设置入口（普通 list / 信号更新）"""
        self._data = value or []
        self._row_count = len(self._data)
        self._row_builder = None
        self._invalidate_content_cache()  # VT9：整体替换 / 行数不变的原地替换
        if not self._row_key:
            # 无稳定 row_key 时选择以数组下标编码，头部插入/删除行会让选择
            # 静默漂移到别的记录；整体替换一律清空（VT13，见模块 docstring）。
            self._selected_keys.clear()
        self._prune_selected_state()
        self._invalidate_sort()
        self._invalidate_key_index()
        self._rebuild_display()
        if self._row_count != getattr(self, "_prev_row_count", 0):
            self._prev_row_count = self._row_count
        # 行数不变的原地替换同样必须重布局：AUTO/MAX 列宽、max_scroll、
        # 动态行高都依赖内容；相关缓存已由 _invalidate_content_cache 失效（VT18）。
        self.request_layout()

    def _prune_selected_state(self: "VirtualTableHost"):
        """修剪已不存在的选中行（数据源删除行后）"""
        if self._selected_keys:
            if self._row_key:
                self._selected_keys = {
                    key for key in self._selected_keys if self._get_data_index_by_key(key) >= 0
                }
            else:
                self._selected_keys = {key for key in self._selected_keys if 0 <= key < len(self._data)}

    def _clamp_focused_cell(self: "VirtualTableHost"):
        """数据 / 排序变化后钳制焦点单元格（VT12）。

        焦点按显示行索引存储，显示行数变小时旧索引会越界；空表时直接清空。
        """
        if self._focused_cell is None:
            return
        row, col = self._focused_cell
        total = self._get_total_row_count()
        if not (0 <= row < total) or not (0 <= col < len(self._columns)):
            self._focused_cell = None

    def _rebuild_display(self: "VirtualTableHost"):
        """显示顺序 / 行数变化后的统一收尾（排序、数据替换后调用）。"""
        self._invalidate_row_heights()
        self._clamp_focused_cell()
        self._on_viewport_changed()

    def _get_row_key(self: "VirtualTableHost", data_index: int) -> Any:
        """获取指定数据索引对应的行 key"""
        if self._row_key:
            if 0 <= data_index < len(self._data):
                return self._data[data_index].get(self._row_key)
            return None
        return data_index

    def _get_data_index_by_key(self: "VirtualTableHost", key: Any) -> int:
        """通过 key 查找数据索引（O(1) 查询，懒构建索引）"""
        if self._row_key:
            # 懒构建索引
            if self._key_index_cache is None:
                self._rebuild_key_index()
            if self._key_index_cache is None:  # 重建失败兜底（不应发生）
                return -1
            idx = self._key_index_cache.get(key, -1)
            # 防御性校验：索引可能因数据变更而过期
            if 0 <= idx < len(self._data) and self._data[idx].get(self._row_key) == key:
                return idx
            # 索引过期，回退重建（兜底）
            self._rebuild_key_index()
            return self._key_index_cache.get(key, -1)
        else:
            if isinstance(key, int) and 0 <= key < len(self._data):
                return key
            return -1

    def _rebuild_key_index(self: "VirtualTableHost"):
        """重建 row_key -> data_index 索引（仅在 _row_key 有效时构建）"""
        if not self._row_key:
            self._key_index_cache = None
            return
        self._key_index_cache = {}
        for i, row in enumerate(self._data):
            k = row.get(self._row_key)
            if k is not None:
                self._key_index_cache[k] = i

    def _invalidate_key_index(self: "VirtualTableHost"):
        """标记 key 索引失效（下次查询时懒重建）"""
        self._key_index_cache = None

    def _get_row_data(self: "VirtualTableHost", index: int) -> Optional[Dict]:
        """获取指定行的数据（考虑排序/筛选映射）"""
        real_index = self._resolve_row_index(index)
        if self._row_builder is not None:
            return self._row_builder(real_index)
        if 0 <= real_index < len(self._data):
            return self._data[real_index]
        return None

    def _resolve_row_index(self: "VirtualTableHost", display_index: int) -> int:
        """将显示行索引转换为实际数据索引（单一映射，只查一次表）

        映射来源：``_sorted_indices``（仅排序时的 ``display -> data`` 映射）；
        无排序时使用恒等映射。
        """
        indices = self._sorted_indices
        if indices is None:
            return display_index
        if 0 <= display_index < len(indices):
            return indices[display_index]
        return -1

    def _get_total_row_count(self: "VirtualTableHost") -> int:
        """获取总行数"""
        return self._row_count

    def get_record_by_key(self: "VirtualTableHost", key: Any) -> Optional[Dict]:
        """获取指定 key 对应的记录"""
        data_idx = self._get_data_index_by_key(key)
        if 0 <= data_idx < len(self._data):
            return self._data[data_idx]
        return None

    def get_select_records(self: "VirtualTableHost") -> List[Dict]:
        """获取选择的记录列表"""
        result = []
        for key in self._selected_keys:
            record = self.get_record_by_key(key)
            if record is not None:
                result.append(record)
        return result

    def get_select_keys(self: "VirtualTableHost") -> List[Any]:
        """获取选择行对应的键列表"""
        return list(self._selected_keys)

"""测试组件绝对位置缓存与剪枝优化

覆盖提交 e2a0081 中未测试的位置缓存优化：
- get_absolute_position 使用 _position_dirty 控制缓存命中
- update_absolute_position 利用 _position_dirty 剪枝跳过未变化子树
- 位置变化时强制子组件重算
- find_component_at 包含 virtual_children
"""


from lyncui.ui.core import Component


class _TrackComponent(Component):
    """追踪实际计算次数的测试组件（仅在 _position_dirty=True 时计数）"""

    def __init__(self, name="t", width=50, height=20):
        super().__init__()
        self.name = name
        self._update_count = 0
        self._fixed_width = width
        self._fixed_height = height

    def layout(self, constraints):
        self.width = self._fixed_width
        self.height = self._fixed_height
        return (self.width, self.height)

    def update_absolute_position(self, force: bool = False):
        # 仅在真正进入计算时计数（dirty 或 force 时才计算）
        was_dirty = self._position_dirty
        super().update_absolute_position(force=force)
        if was_dirty or force:
            self._update_count += 1

    @property
    def update_count(self):
        return self._update_count


class _VirtualChildHolder(_TrackComponent):
    """带可设置 virtual_children 的测试组件"""

    def __init__(self, name="vh", width=200, height=200):
        super().__init__(name, width, height)
        self._virtual = []
        # 直接设置 width/height（_TrackComponent 仅设置 _fixed_*，layout 时才赋值）
        self.width = width
        self.height = height

    @property
    def virtual_children(self):
        return self._virtual


# ==================== get_absolute_position 缓存 ====================


class TestAbsolutePositionCache:
    def test_initial_position_dirty(self):
        c = Component()
        assert c._position_dirty is True

    def test_get_absolute_position_caches_result(self):
        """首次调用计算并缓存，第二次直接返回缓存"""
        c = Component()
        c.offset_x = 10
        c.offset_y = 20
        pos1 = c.get_absolute_position()
        assert pos1 == (10, 20)
        assert c._position_dirty is False
        # 第二次应返回相同坐标
        pos2 = c.get_absolute_position()
        assert pos1 == pos2

    def test_get_absolute_position_with_parent(self):
        parent = Component()
        child = Component()
        child.parent = parent
        parent.offset_x = 100
        parent.offset_y = 200
        child.offset_x = 10
        child.offset_y = 20
        # 父级先缓存
        parent.get_absolute_position()
        # 子级计算应包含父级偏移
        pos = child.get_absolute_position()
        assert pos == (110, 220)

    def test_get_absolute_position_nested(self):
        root = Component()
        mid = Component()
        leaf = Component()
        leaf.parent = mid
        mid.parent = root
        root.offset_x = 1
        mid.offset_x = 10
        leaf.offset_x = 100
        root.offset_y = 2
        mid.offset_y = 20
        leaf.offset_y = 200
        root.get_absolute_position()
        mid.get_absolute_position()
        assert leaf.get_absolute_position() == (111, 222)


# ==================== update_absolute_position 剪枝 ====================


class TestUpdateAbsolutePositionPruning:
    def test_update_skips_clean_subtree(self):
        """_position_dirty=False 时跳过整个子树"""
        root = _TrackComponent("root")
        child = _TrackComponent("child")
        child.parent = root
        root.add_child(child)

        # 模拟布局引擎：先设置 root，再设置 child（child 检查 parent._position_dirty）
        root.set_bounds_internal(0, 0, 100, 100)
        child.set_bounds_internal(10, 10, 50, 20)

        # 第一次更新：两者都 dirty，都计算
        root.update_absolute_position()
        assert root.update_count == 1
        assert child.update_count == 1
        assert root._position_dirty is False
        assert child._position_dirty is False

        # 第二次更新：都未 dirty，应跳过
        root.update_absolute_position()
        assert root.update_count == 1  # 未增加
        assert child.update_count == 1  # 未增加

    def test_position_change_propagates_to_children(self):
        """父组件位置变化时，子组件应被标记 dirty 并重算

        模拟真实布局流程：set_bounds_internal 先调用父再调用子，
        子的 set_bounds_internal 检查 parent._position_dirty 并标记自身。
        """
        root = _TrackComponent("root")
        child = _TrackComponent("child")
        child.parent = root
        root.add_child(child)

        # 第一次布局
        root.set_bounds_internal(0, 0, 100, 100)
        child.set_bounds_internal(10, 10, 50, 20)
        root.update_absolute_position()
        assert child.update_count == 1
        assert root.x == 0 and root.y == 0
        assert child.x == 10 and child.y == 10

        # 第二次布局：root 移动到 (100, 200)
        root.set_bounds_internal(100, 200, 100, 100)  # root._position_dirty=True
        # child.set_bounds_internal 检查 parent._position_dirty → child._position_dirty=True
        # child.x = root.x(100) + offset(10) = 110
        child.set_bounds_internal(10, 10, 50, 20)
        root.update_absolute_position()
        assert root.x == 100 and root.y == 200
        assert child.update_count == 2
        assert child.x == 110 and child.y == 210

    def test_unchanged_position_no_recompute(self):
        """相同 offset 的 set_bounds_internal 不标记 dirty（无父级时）"""
        c = Component()
        c.set_bounds_internal(10, 20, 100, 50)
        c._position_dirty = False
        # 相同 offset 不应标记 dirty
        c.set_bounds_internal(10, 20, 100, 50)
        assert c._position_dirty is False

    def test_changed_offset_marks_dirty(self):
        """offset 变化时 set_bounds_internal 应标记 _position_dirty"""
        c = Component()
        c.set_bounds_internal(10, 20, 100, 50)
        c._position_dirty = False
        # 不同 offset 应标记 dirty
        c.set_bounds_internal(11, 20, 100, 50)
        assert c._position_dirty is True

    def test_child_marked_dirty_when_parent_dirty(self):
        """父级 dirty 时，子的 set_bounds_internal 应标记子 dirty（即使 offset 不变）"""
        root = Component()
        child = Component()
        child.parent = root
        root._position_dirty = True
        child._position_dirty = False
        # 相同 offset，但 parent._position_dirty=True
        child.offset_x = 10
        child.offset_y = 10
        child.set_bounds_internal(10, 10, 50, 20)
        assert child._position_dirty is True

    def test_pruning_skips_unrelated_subtree(self):
        """位置未变化的兄弟子树应被剪枝跳过"""
        root = _TrackComponent("root")
        c1 = _TrackComponent("c1")
        c2 = _TrackComponent("c2")
        c1.parent = root
        c2.parent = root
        root.add_child(c1)
        root.add_child(c2)

        # 第一次布局
        root.set_bounds_internal(0, 0, 100, 100)
        c1.set_bounds_internal(10, 10, 50, 20)
        c2.set_bounds_internal(60, 10, 50, 20)
        root.update_absolute_position()
        assert c1.update_count == 1
        assert c2.update_count == 1

        # 第二次布局：root 不动，c1/c2 也不动
        root.set_bounds_internal(0, 0, 100, 100)
        c1.set_bounds_internal(10, 10, 50, 20)
        c2.set_bounds_internal(60, 10, 50, 20)
        # root._position_dirty=False (offset unchanged, no parent)
        # 但 c1/c2 的 set_bounds_internal 检查 parent._position_dirty
        # root._position_dirty 在 set_bounds_internal 中：offset_changed=False → 不标记
        # 所以 root._position_dirty 保持 False
        root.update_absolute_position()
        # root 未 dirty，直接返回，不递归
        assert c1.update_count == 1
        assert c2.update_count == 1

    def test_force_traverses_clean_root_to_dirty_deep_descendant(self):
        """根节点 clean 但深层后代位置 stale 时，force=True 必须遍历到深层后代

        这是路由切换/滚动重叠两个 bug 的根因回归测试。
        x/y 为惰性缓存：set_bounds_internal 仅写 offset 并标记 dirty，
        绝对坐标需由 update_absolute_position 整树重算。当根节点 clean 时
        （首帧 force 遍历后），不带 force 的 update_absolute_position() 提前返回，
        无法到达 offset 已变化但未被标记的深层子组件。force=True 强制遍历修复之。
        """
        root = _TrackComponent("root")
        mid = _TrackComponent("mid")
        leaf = _TrackComponent("leaf")
        mid.parent = root
        leaf.parent = mid
        root.add_child(mid)
        mid.add_child(leaf)

        # 首帧布局并同步位置：root(0,0) → mid(0,0) → leaf(0,0)
        root.set_bounds_internal(0, 0, 100, 100)
        mid.set_bounds_internal(0, 0, 100, 50)
        leaf.set_bounds_internal(0, 0, 50, 20)
        root.update_absolute_position(force=True)
        assert leaf.x == 0 and leaf.y == 0

        # 模拟第二帧（滚动/路由切换后）：
        # 1. root 不变（clean，首帧后状态）
        root._position_dirty = False
        mid._position_dirty = False
        # 2. mid.layout 先运行 → leaf.set_bounds_internal 用 mid 的旧 y(0) 定位 leaf
        leaf.set_bounds_internal(0, 0, 50, 20)  # offset 未变，mid._position_dirty=False → leaf clean
        assert leaf._position_dirty is False
        assert leaf.y == 0  # 基于 mid 旧 y(0)
        # 3. mid.set_bounds_internal 后运行，offset 更新为 50，但 x/y 惰性缓存未触发更新
        mid.set_bounds_internal(0, 50, 100, 50)  # offset_changed → mid._position_dirty=True
        assert mid.y == 0  # 未触发更新，仍为旧缓存
        # 此时 leaf.y 仍为 0（stale），且 leaf._position_dirty=False
        assert leaf.y == 0

        # 不带 force：root clean → 提前返回，leaf 不会被更新（BUG）
        root.update_absolute_position()
        assert leaf.y == 0  # 仍是 stale 值

        # 带 force=True：强制遍历整棵树，leaf.y 基于 mid 新 y(50) 重算
        root.update_absolute_position(force=True)
        assert leaf.y == 50  # 正确值

    def test_layout_ordering_child_positioned_before_parent_set_bounds(self):
        """布局顺序导致子组件位置 stale 的机制测试

        Flutter 风格布局顺序为：
          parent.layout → child.layout → child.set_bounds_internal → parent.set_bounds_internal

        x/y 为惰性缓存：set_bounds_internal 仅写 offset 并标记 dirty。
        当子组件 offset 未变化而父组件 offset 变化时，子组件不会自动标记 dirty，
        其绝对坐标不会跟随父组件更新 —— 必须由 force=True 的整树遍历重算。
        这是路由切换和滚动重叠两个 bug 的共同机制根因。
        """
        root = _TrackComponent("root")
        mid = _TrackComponent("mid")
        leaf = _TrackComponent("leaf")
        mid.parent = root
        leaf.parent = mid
        root.add_child(mid)
        mid.add_child(leaf)

        # 首帧：root(0,0) → mid(0,0) → leaf(0,0)
        root.set_bounds_internal(0, 0, 100, 100)
        mid.set_bounds_internal(10, 10, 80, 80)
        leaf.set_bounds_internal(5, 5, 50, 20)
        root.update_absolute_position(force=True)
        assert mid.x == 10 and mid.y == 10
        assert leaf.x == 15 and leaf.y == 15  # mid(10,10) + leaf offset(5,5)

        # 第二帧：模拟布局顺序
        root._position_dirty = False
        mid._position_dirty = False
        leaf._position_dirty = False

        # 1. mid.layout 运行 → leaf.set_bounds_internal 先执行（mid.x 仍是旧值 10）
        leaf.set_bounds_internal(5, 5, 50, 20)  # offset 未变, mid._position_dirty=False → leaf clean
        assert leaf.x == 15  # = mid.x(旧=10) + 5，基于旧 mid.x
        assert leaf._position_dirty is False

        # 2. mid.set_bounds_internal 后执行，offset 更新为 20，但 x/y 惰性缓存未触发更新
        mid.set_bounds_internal(20, 20, 80, 80)  # offset_changed → mid._position_dirty=True
        assert mid.x == 10  # 未触发更新，仍为旧缓存 10
        # 但 leaf.x 仍为 15（基于旧 mid.x=10），且 leaf._position_dirty=False
        assert leaf.x == 15  # stale
        assert leaf._position_dirty is False

        # 不带 force：root clean → 提前返回 → leaf.x 不更新
        root.update_absolute_position()
        assert leaf.x == 15  # 仍 stale

        # 带 force=True：leaf.x 基于 mid 新 x(20) 重算
        root.update_absolute_position(force=True)
        assert leaf.x == 25  # = mid.x(20) + 5 = 25，正确

    def test_update_absolute_position_has_force_parameter(self):
        """update_absolute_position 必须接受 force 参数（防止参数被移除导致回归）"""
        import inspect

        sig = inspect.signature(Component.update_absolute_position)
        assert "force" in sig.parameters
        assert sig.parameters["force"].default is False


# ==================== find_component_at 与 virtual_children ====================


class _StubComponent(Component):
    """带固定尺寸的存根组件，用于 find_component_at 测试"""

    def __init__(self, name, width=50, height=50):
        super().__init__()
        self.name = name
        self.width = width
        self.height = height


class TestFindComponentAtVirtualChildren:
    def test_find_component_at_returns_self_when_no_children(self):
        c = _StubComponent("c", 100, 100)
        assert c.find_component_at(50, 50) is c

    def test_find_component_at_returns_none_when_outside(self):
        c = _StubComponent("c", 100, 100)
        assert c.find_component_at(150, 50) is None

    def test_find_component_at_returns_none_when_invisible(self):
        c = _StubComponent("c", 100, 100)
        c.visible = False
        assert c.find_component_at(50, 50) is None

    def test_find_component_at_finds_child(self):
        parent = _StubComponent("p", 200, 200)
        child = _StubComponent("c", 50, 50)
        child.offset_x = 100
        child.offset_y = 100
        parent.add_child(child)
        # 点击位置在 child 内
        result = parent.find_component_at(120, 120)
        assert result is child

    def test_find_component_at_includes_virtual_children(self):
        """virtual_children 应参与命中测试（性能优化分支）"""
        parent = _VirtualChildHolder("p", 200, 200)
        real_child = _StubComponent("real", 50, 50)
        real_child.offset_x = 0
        real_child.offset_y = 0
        parent.add_child(real_child)

        virtual_child = _StubComponent("virtual", 50, 50)
        virtual_child.offset_x = 100
        virtual_child.offset_y = 100
        parent._virtual = [virtual_child]

        # 点击 virtual_child 区域
        result = parent.find_component_at(120, 120)
        assert result is virtual_child

    def test_find_component_at_topmost_wins(self):
        """后添加/列表中靠后的子组件应在顶层（reversed 遍历）"""
        parent = _StubComponent("p", 200, 200)
        bottom = _StubComponent("bottom", 100, 100)
        top = _StubComponent("top", 100, 100)
        parent.add_child(bottom)
        parent.add_child(top)
        # 两子组件重叠区域，top 应胜出
        result = parent.find_component_at(50, 50)
        assert result is top

    def test_virtual_children_empty_by_default(self):
        """默认 virtual_children 为空列表"""
        c = Component()
        assert c.virtual_children == []

    def test_all_children_concatenates_virtual(self):
        """all_children 应包含 virtual_children"""
        parent = _VirtualChildHolder("p", 200, 200)
        real = _StubComponent("real")
        virtual = _StubComponent("virtual")
        parent.add_child(real)
        parent._virtual = [virtual]
        all_kids = parent.all_children
        assert real in all_kids
        assert virtual in all_kids

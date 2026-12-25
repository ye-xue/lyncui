"""reactive_attr 声明式属性测试

覆盖：惰性默认值 / 相等守卫 / enum 转换 / invalidates 路由 /
响应式绑定-解绑-重挂载 / 运行时切换静态值 / Optional 语义 /
property 包装跳过 descriptor。
"""


import pytest

from lyncui import create_memo, create_signal
from lyncui.ui import BoxConstraints
from lyncui.ui.attributes import ReactiveAttr, reactive_attr
from lyncui.ui.core import Component
from lyncui.ui.enums import ComponentType


class Probe(Component):
    """声明式属性探针：无 __init__ 前置字段初始化"""

    text = reactive_attr(default="", invalidates="layout")
    type = reactive_attr(default=ComponentType.DEFAULT, invalidates="repaint", enum=ComponentType)
    count = reactive_attr(default=0, invalidates=None)
    color = reactive_attr(default=None, invalidates="repaint")

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.layout_calls = 0
        self.repaint_calls = 0

    def request_layout(self):
        self.layout_calls += 1
        super().request_layout()

    def request_repaint(self):
        self.repaint_calls += 1
        super().request_repaint()


def test_default_read_before_assignment():
    """惰性存储：未赋值读取返回 default（无前置初始化陷阱）"""
    p = Probe()
    assert p.text == ""
    assert p.type is ComponentType.DEFAULT
    assert p.count == 0
    assert p.color is None


def test_static_write_and_equality_guard():
    """相等守卫：同值重复赋值不触发失效"""
    p = Probe()

    p.text = "hello"
    assert p.text == "hello"
    assert p.layout_calls == 1

    p.text = "hello"
    assert p.layout_calls == 1, "同值赋值应被相等守卫短路"

    p.text = "world"
    assert p.layout_calls == 2


def test_enum_conversion():
    """enum= 参数：字符串/枚举统一转换为枚举值"""
    p = Probe()

    p.type = "primary"
    assert p.type is ComponentType.PRIMARY

    p.type = ComponentType.SUCCESS
    assert p.type is ComponentType.SUCCESS

    p.type = "primary"
    assert p.type is ComponentType.PRIMARY


def test_invalidates_routing():
    """invalidates 路由：layout → request_layout / repaint → request_repaint / None 不触发"""
    p = Probe()

    p.text = "a"
    assert (p.layout_calls, p.repaint_calls) == (1, 0)

    p.type = ComponentType.ERROR
    assert (p.layout_calls, p.repaint_calls) == (1, 1)

    p.count = 5
    assert (p.layout_calls, p.repaint_calls) == (1, 1), "invalidates=None 不应触发失效"
    assert p.count == 5


def test_reactive_binding_and_unmount_remount():
    """响应式 getter 绑定：unmount 清理订阅（保留 getter），mount 重建并同步当前值"""
    label, set_label = create_signal("A")
    p = Probe()

    p.text = label
    assert p.text == "A"
    assert "text" in p._reactive_bindings

    set_label("B")
    assert p.text == "B"

    p.unmount()
    assert "text" not in p._reactive_bindings
    assert "text" in p._detached_bindings

    set_label("C")
    assert p.text == "B", "卸载后订阅应已清理"

    p.mount()
    assert p.text == "C", "重挂载应按保留 getter 重建订阅并同步当前值"

    set_label("D")
    assert p.text == "D"


def test_runtime_switch_reactive_to_static():
    """运行时从响应式切换回静态值：旧绑定清理，不再响应信号"""
    label, set_label = create_signal("A")
    p = Probe()

    p.text = label
    set_label("B")
    assert p.text == "B"

    p.text = "static"
    assert p.text == "static"
    assert "text" not in p._reactive_bindings
    assert "text" not in p._detached_bindings

    set_label("C")
    assert p.text == "static", "切换静态值后不得再被信号覆盖"


def test_memo_binding():
    """memo getter 绑定同样生效（与 signal 一致）"""
    count, set_count = create_signal(1)
    label = create_memo(lambda: f"n={count()}")
    p = Probe()

    p.text = label
    assert p.text == "n=1"

    set_count(2)
    assert p.text == "n=2"


def test_property_wrapping_skips_descriptor():
    """Component.__init_subclass__ 只包装 property；ReactiveAttr 保持原样"""

    class Both(Component):
        text = reactive_attr(default="")
        _label: str = ""

        @property
        def label(self):
            return self._label

        @label.setter
        def label(self, value):
            self._label = value

    assert isinstance(Both.__dict__["text"], ReactiveAttr), "descriptor 不应被 setter 包装替换"
    label_prop = Both.__dict__["label"]
    assert isinstance(label_prop, property)
    assert getattr(label_prop.fset, "_is_reactive_wrapped", False), "property 应被包装"


def test_kwargs_assignment_via_base_init():
    """声明式属性可通过构造 kwargs 传入（与迁移前 property 行为一致）"""

    class KwargsProbe(Component):
        text = reactive_attr(default="", invalidates="layout")
        type = reactive_attr(default=ComponentType.DEFAULT, invalidates="repaint", enum=ComponentType)
        count = reactive_attr(default=0, invalidates=None)

    p = KwargsProbe(text="hi", type="success", count=3)
    assert p.text == "hi"
    assert p.type is ComponentType.SUCCESS
    assert p.count == 3

    with pytest.raises(ValueError, match="未知属性"):
        KwargsProbe(bogus=1)


def test_kwargs_assignment_via_handwritten_property():
    """手写 property 与 reactive_attr 共用同一 kwargs 识别通道（T4.5）"""

    class Mixed(Component):
        text = reactive_attr(default="", invalidates="layout")
        _label: str = ""

        @property
        def label(self):
            return self._label

        @label.setter
        def label(self, value):
            self._label = value

    p = Mixed(text="hi", label="L")
    assert (p.text, p.label) == ("hi", "L")


def test_get_attr_setter_recognizes_both_mechanisms():
    """绑定层与 Component.__init__ 共用 get_attr_setter 识别属性写入通道"""
    from lyncui.core.binding import get_attr_setter

    class Mixed(Component):
        text = reactive_attr(default="")
        _label: str = ""

        @property
        def label(self):
            return self._label

        @label.setter
        def label(self, value):
            self._label = value

    assert get_attr_setter(Mixed, "text") == Mixed.__dict__["text"]._raw_setter
    prop = Mixed.__dict__["label"]
    assert get_attr_setter(Mixed, "label") == getattr(prop.fset, "_original_fset", prop.fset)
    assert get_attr_setter(Mixed, "bogus") is None


def test_enum_descriptor_reactive_getter():
    """enum descriptor 接受响应式 getter：构造器 convert_enum 预转换不破坏绑定"""
    src, set_src = create_signal("primary")

    class EnumProbe(Component):
        type = reactive_attr(default=ComponentType.DEFAULT, invalidates="repaint", enum=ComponentType)

    p = EnumProbe(type=Component.convert_enum(src, ComponentType))
    assert p.type is ComponentType.PRIMARY
    set_src("success")
    assert p.type is ComponentType.SUCCESS


def test_optional_semantics():
    """Optional 属性：default=None 未赋值读取 None；显式 None 与后续值切换正常"""
    p = Probe()
    assert p.color is None

    p.color = None
    assert p.color is None
    assert "color" in p.__dict__

    p.color = "#FF0000"  # type: ignore[assignment]  # 测试裸字符串透传
    assert p.color == "#FF0000"
    p.color = None
    assert p.color is None


def test_invalid_invalidates_raises():
    """invalidates 传非法值时构造即报错"""
    with pytest.raises(ValueError, match="invalidates"):
        reactive_attr(default="", invalidates="bogus")


def test_descriptor_class_access_returns_descriptor():
    """类级访问返回 descriptor 自身（供框架识别）"""
    assert isinstance(Probe.__dict__["text"], ReactiveAttr)


def test_reactive_assignment_before_super_raises():
    """响应式赋值必须在 super().__init__() 之后（明确报错而非静默失败）"""

    class Bad(Component):
        text = reactive_attr(default="")

        def __init__(self):
            self.text = create_signal("x")[0]  # 未 super 初始化
            super().__init__()

    with pytest.raises(RuntimeError, match="super"):
        Bad()


def test_layout_read_after_static_assignment():
    """静态赋值后布局读取正常（不依赖前置字段）"""
    p = Probe()
    p.text = "布局"
    w, h = p.layout(BoxConstraints(0, 500, 0, 500))
    assert w >= 0 and h >= 0
    assert p.text == "布局"

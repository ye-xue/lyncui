"""测试独立的 bind() 函数和组件响应式绑定"""

from lyncui import Component, create_signal
from lyncui.core.binding import bind
from lyncui.ui.display.text import Text


def test_bind_basic():
    count, set_count = create_signal(42)
    comp = Text(text="hello")
    bind(comp, text=count)

    assert comp.text == 42
    set_count(99)
    assert comp.text == 99


def test_unbind():
    count, set_count = create_signal(42)
    comp = Text(text="hello")
    cleanup = bind(comp, text=count)

    assert comp.text == 42
    cleanup()
    set_count(50)
    assert comp.text == 42, "unbind should prevent further updates"


def test_convenience_init():
    name, set_name = create_signal("Alice")
    comp = Text(text=name)
    assert comp.text == "Alice"
    set_name("Bob")
    assert comp.text == "Bob"


def test_static_values():
    comp = Text(text="static")
    assert comp.text == "static"


def test_multiple_reactive_props():
    a, set_a = create_signal("Hello")
    b, set_b = create_signal(200)

    comp = Text(text=a, max_width=b)
    assert comp.text == "Hello"
    assert comp.max_width == 200

    set_a("World")
    set_b(300)
    assert comp.text == "World"
    assert comp.max_width == 300


def test_mixed_reactive_static():
    a, set_a = create_signal("Mixed")
    comp = Text(text=a, font_size=16)
    assert comp.font_size == 16
    set_a("Changed")
    assert comp.text == "Changed"


def test_plain_attr_reactive():
    show, set_show = create_signal(True)
    comp = Component(visible=show)
    assert comp.visible is True
    set_show(False)
    assert comp.visible is False


def test_cleanup_on_unmount():
    size_sig, set_size_sig = create_signal(200)
    comp = Text(max_width=size_sig)
    assert comp.max_width == 200

    comp.unmount()
    set_size_sig(300)
    assert comp.max_width == 200, "should not change after unmount"


def test_bind_static_value():
    comp = Text(text="hello")
    cleanup = bind(comp, text="world")
    assert comp.text == "world"
    cleanup()


def test_bind_multiple_attrs():
    a, set_a = create_signal("Hello")
    b, set_b = create_signal(200)

    comp = Text(text="", max_width=100)
    bind(comp, text=a, max_width=b)

    assert comp.text == "Hello"
    assert comp.max_width == 200

    set_a("World")
    set_b(300)
    assert comp.text == "World"
    assert comp.max_width == 300


def test_bind_runtime_switch():
    sig_a, set_a = create_signal("A")
    sig_b, set_b = create_signal("B")

    comp = Text(text="temp")
    cleanup_a = bind(comp, text=sig_a)
    assert comp.text == "A"

    set_a("A2")
    assert comp.text == "A2"

    cleanup_a()
    bind(comp, text=sig_b)
    assert comp.text == "B"

    set_a("A3")
    assert comp.text == "B", "should follow sig_b, not sig_a"

    set_b("B2")
    assert comp.text == "B2"

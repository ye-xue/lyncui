"""测试 SolidJS 风格 Context：create_context / use_context / 作用域链"""

import pytest

from lyncui.core.context import (
    context_scope,
    create_context,
    provide_context,
    use_context,
)


def test_context_default_when_no_provider():
    """无 Provider：use_context 返回 default"""
    ctx = create_context("light")
    assert use_context(ctx) == "light"


def test_context_scope_lookup_and_restore():
    """作用域内命中节点；退出作用域恢复 default"""
    ctx = create_context("light")
    node = provide_context(ctx, "dark", None)

    with context_scope(node):
        assert use_context(ctx) == "dark"

    assert use_context(ctx) == "light", "作用域退出后应恢复"


def test_context_nested_inner_wins():
    """嵌套作用域：内层节点优先，退出内层回外层"""
    ctx = create_context("default")
    outer = provide_context(ctx, "outer", None)

    with context_scope(outer):
        assert use_context(ctx) == "outer"

        inner = provide_context(ctx, "inner", outer)
        with context_scope(inner):
            assert use_context(ctx) == "inner"

        assert use_context(ctx) == "outer"


def test_context_multiple_contexts_mixed():
    """多上下文混合：各自沿链独立查找"""
    a = create_context(None)
    b = create_context(0)

    node_a = provide_context(a, "A", None)
    node_b = provide_context(b, 42, node_a)

    with context_scope(node_b):
        assert use_context(a) == "A"
        assert use_context(b) == 42


def test_context_none_value_is_hit():
    """值恰为 None 时也算命中（区别于未命中 default）"""
    ctx = create_context("default")
    node = provide_context(ctx, None, None)

    with context_scope(node):
        assert use_context(ctx) is None


def test_context_scope_restores_on_exception():
    """作用域内抛异常：栈正确恢复"""
    ctx = create_context("default")
    node = provide_context(ctx, "dark", None)

    with pytest.raises(RuntimeError):
        with context_scope(node):
            assert use_context(ctx) == "dark"
            raise RuntimeError("boom")

    assert use_context(ctx) == "default"


def test_context_scope_idempotent_nesting():
    """同节点重复嵌套：查找结果一致"""
    ctx = create_context("default")
    node = provide_context(ctx, "dark", None)

    with context_scope(node):
        with context_scope(node):
            assert use_context(ctx) == "dark"
        assert use_context(ctx) == "dark"


def test_context_validation():
    """类型校验：use_context / provide_context 拒绝非 Context 令牌"""
    with pytest.raises(TypeError, match="create_context"):
        use_context("not-a-context")

    with pytest.raises(TypeError, match="create_context"):
        provide_context("not-a-context", 1, None)


def test_context_name_and_repr():
    """name 缺省为 Context#N；repr 展示名称"""
    named = create_context(0, name="Theme")
    assert named.name == "Theme"
    assert "Theme" in repr(named)

    unnamed = create_context()
    assert unnamed.name.startswith("Context#")
    assert unnamed.default is None


def test_context_token_identity():
    """两个同名令牌互不影响（按身份查找）"""
    a = create_context("x", name="Same")
    b = create_context("y", name="Same")

    node = provide_context(a, "A", None)
    with context_scope(node):
        assert use_context(a) == "A"
        assert use_context(b) == "y"

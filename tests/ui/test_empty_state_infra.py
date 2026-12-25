"""空 / 加载 / 错误三态共享视图测试（审计 P0 基础设施，GUIDE_design §3.4）。

覆盖 ``lyncui.ui._empty_state`` 的四个出口：
- ``create_empty_view``：Empty 统一构造（主文案 / 次级说明 / extra 操作）；
- ``create_loading_view``：Spin 居中且不改变容器尺寸；
- ``create_error_view``：Alert 错误通道 + 重试按钮可点击；
- ``draw_empty_state``：绘制型空态居中、令牌跟随主题（字号 / 色板）。

空态图形通道统一（审计附录 D 残余）：默认图形是共享矢量插画
（``EMPTY_GRAPHIC`` → ``draw_empty_graphic``），``Empty`` 与 ``draw_empty_state``
同一实现；``EMPTY_IMAGE`` 只在显式传字符串时作为文本图标绘制。
"""

from unittest.mock import MagicMock

from lyncui.core.graphics import Rect
from lyncui.theme import theme_manager
from lyncui.ui import Button, Component, Window
from lyncui.ui._empty_state import (
    EMPTY_DESCRIPTION,
    EMPTY_GRAPHIC,
    EMPTY_IMAGE,
    create_empty_view,
    create_error_view,
    create_loading_view,
    draw_empty_state,
)
from lyncui.ui._metrics import empty_metrics
from tests.ui.display._spy_context import SpyContext


def _empty_graphic_count(ctx) -> int:
    """统计共享矢量空态插画的「盒体」矩形数量（fill_quaternary + border_secondary）。"""
    theme = theme_manager.current_theme
    return sum(
        1
        for call in ctx.find_calls("draw_rectangle")
        if call["fill"] == theme.fill_quaternary and call["border"] == theme.border_secondary
    )


def _mount(headless_runner, child, width=400, height=300):
    window = Window(title="T", width=width, height=height, child=child)
    runner = headless_runner(window)
    ctx = runner.pump_frame()
    return runner, ctx, window


def _find_buttons(component: Component):
    """递归收集子树中的 Button。"""
    found = []
    for child in component._children:
        if isinstance(child, Button):
            found.append(child)
        found.extend(_find_buttons(child))
    return found


# ==================== create_empty_view ====================


def test_empty_view_renders_description_details_and_image(headless_runner):
    _runner, ctx, _window = _mount(
        headless_runner,
        create_empty_view(description="暂无图表数据", details="配置 data 后显示"),
    )
    texts = ctx.texts()
    assert "暂无图表数据" in texts
    assert "配置 data 后显示" in texts
    # 默认图形 = 共享矢量插画（不再是 Emoji 通道）
    assert _empty_graphic_count(ctx) == 1
    assert EMPTY_IMAGE not in texts


def test_empty_view_accepts_explicit_text_graphic(headless_runner):
    _runner, ctx, _window = _mount(
        headless_runner,
        create_empty_view(description="暂无图表数据", image=EMPTY_IMAGE),
    )
    assert EMPTY_IMAGE in ctx.texts()
    assert _empty_graphic_count(ctx) == 0


def test_empty_graphic_sentinel_matches_empty_component_default():
    from lyncui.ui import Empty

    assert Empty().image is EMPTY_GRAPHIC


def test_empty_view_defaults_to_antd_empty_text(headless_runner):
    _runner, ctx, _window = _mount(headless_runner, create_empty_view())
    assert EMPTY_DESCRIPTION in ctx.texts()


def test_empty_view_extra_action_is_clickable(headless_runner):
    clicks = []
    extra = Button(text="新建", on_click=lambda e=None: clicks.append(1))
    view = create_empty_view(description="列表为空", extra=extra)
    runner, _ctx, _window = _mount(headless_runner, view)

    x, y = extra.get_absolute_position()
    runner.click(int(x + extra.width / 2), int(y + extra.height / 2))

    assert clicks == [1]


# ==================== create_loading_view ====================


def test_loading_view_renders_spinner_in_available_area(headless_runner):
    view = create_loading_view()
    _runner, ctx, window = _mount(headless_runner, view)

    # Spin 用 draw_arc 绘制弧线（动画设施），首帧即渲染
    assert ctx.method_count("draw_arc") >= 1
    # 保持容器尺寸：Center 铺满可用区域、不产生 0 尺寸
    assert view.width > 0
    assert view.height > 0
    assert window.width > 0


def test_loading_view_tip_is_rendered(headless_runner):
    _runner, ctx, _window = _mount(headless_runner, create_loading_view(tip="加载中…"))
    assert "加载中…" in ctx.texts()


# ==================== create_error_view ====================


def test_error_view_dual_channel_and_retry(headless_runner):
    retries = []
    view = create_error_view(
        title="加载失败",
        description="网络异常，请稍后重试",
        on_retry=lambda e=None: retries.append(1),
    )
    runner, ctx, _window = _mount(headless_runner, view)

    # 文本通道（颜色之外的第二通道由 Alert 的图标提供）
    assert "加载失败" in ctx.texts()
    assert "网络异常，请稍后重试" in ctx.texts()

    retry = _find_buttons(view)
    assert len(retry) == 1
    x, y = retry[0].get_absolute_position()
    runner.click(int(x + retry[0].width / 2), int(y + retry[0].height / 2))
    assert retries == [1]


def test_error_view_without_retry_has_no_button(headless_runner):
    view = create_error_view(title="加载失败")
    _runner, ctx, _window = _mount(headless_runner, view)
    assert "加载失败" in ctx.texts()
    assert _find_buttons(view) == []


# ==================== draw_empty_state ====================


def _draw_ctx():
    """记录 draw_text 的 MagicMock context（measure_text 按字号估算）。"""
    ctx = MagicMock()
    ctx.measure_text.side_effect = lambda text, font: (len(str(text)) * font.size * 0.6, float(font.size))
    return ctx


def _font_of(ctx, text):
    return next(call.args[2] for call in ctx.draw_text.call_args_list if call.args[0] == text)


def test_draw_empty_state_centers_and_reads_tokens():
    theme = theme_manager.current_theme
    rect = Rect(0, 0, 400, 200)
    ctx = _draw_ctx()
    draw_empty_state(
        ctx,
        rect,
        description=EMPTY_DESCRIPTION,
        details="下一步说明",
        image=EMPTY_IMAGE,
    )

    assert ctx.draw_text.call_count == 3
    # 图形尺寸来自 empty_metrics()，主 / 次文案字号来自主题令牌
    assert _font_of(ctx, EMPTY_IMAGE).size == int(empty_metrics()["icon_size"])
    assert _font_of(ctx, EMPTY_DESCRIPTION).size == theme.font_size_base
    assert _font_of(ctx, "下一步说明").size == theme.font_size_sm
    # 颜色取自主题（非硬编码）
    colors = {call.args[0]: call.args[3] for call in ctx.draw_text.call_args_list}
    assert colors[EMPTY_DESCRIPTION] == theme.text_tertiary
    assert colors["下一步说明"] == theme.text_tertiary
    assert colors[EMPTY_IMAGE] == theme.text_quaternary

    # 垂直居中：首项不越出矩形上界、末项不越出下界
    first_y = min(call.args[1].y for call in ctx.draw_text.call_args_list)
    last_y = max(call.args[1].y for call in ctx.draw_text.call_args_list)
    assert first_y >= rect.y
    assert last_y <= rect.y + rect.height


def test_draw_empty_state_default_uses_shared_vector_graphic():
    """默认图形与 ``Empty`` 同源：绘制共享矢量插画，不画 Emoji 文本。"""
    ctx = SpyContext()
    draw_empty_state(ctx, Rect(0, 0, 300, 160), description=EMPTY_DESCRIPTION)
    theme = theme_manager.current_theme
    rects = [c for c in ctx.calls if c["method"] == "draw_rectangle"]
    assert any(
        r["fill"] == theme.fill_quaternary and r["border"] == theme.border_secondary for r in rects
    )
    assert [c["text"] for c in ctx.calls if c["method"] == "draw_text"] == [EMPTY_DESCRIPTION]


def test_draw_empty_state_without_image_or_details():
    ctx = _draw_ctx()
    draw_empty_state(ctx, Rect(10, 20, 200, 100), description=EMPTY_DESCRIPTION, image=None)
    assert ctx.draw_text.call_count == 1
    assert ctx.draw_text.call_args.args[0] == EMPTY_DESCRIPTION


def test_draw_empty_state_reads_theme_each_call():
    """绘制期读当前主题（禁止构造期缓存）。"""
    ctx_before = _draw_ctx()
    draw_empty_state(ctx_before, Rect(0, 0, 200, 100), description="X")
    color_before = ctx_before.draw_text.call_args.args[3]

    ctx_after = _draw_ctx()
    draw_empty_state(ctx_after, Rect(0, 0, 200, 100), description="X")
    color_after = ctx_after.draw_text.call_args.args[3]

    assert color_before == color_after == theme_manager.current_theme.text_tertiary


def test_draw_empty_state_spy_context_widths_are_centered():
    """SpyContext 路径（真实 graphics 接口子集）：主文案矩形以矩形中心对称。"""
    rect = Rect(20, 30, 300, 160)
    ctx = SpyContext()
    draw_empty_state(ctx, rect, description=EMPTY_DESCRIPTION, image=None)
    text_call = next(c for c in ctx.calls if c["method"] == "draw_text")
    text_rect = text_call["rect"]
    assert abs((text_rect.x + text_rect.width / 2) - (rect.x + rect.width / 2)) < 0.01

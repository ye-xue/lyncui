"""路由切换过渡：fade 和四个方向滑动。

运行：python -m examples.core.demo_router_transition
可切换过渡、前进 / 返回、设置页（关闭动画），也可在运行中切换减少动态档位。
"""

from tiny_gui.core import Router
from tiny_gui.ui import (
    Button,
    Card,
    Column,
    Expanded,
    RouterView,
    RouteTransition,
    Row,
    Text,
    Window,
)
from tiny_gui.ui.motion import set_motion_tier


def create_demo_window() -> Window:
    router = Router(routes=[], initial="/home")
    view = RouterView(transition="slide_left")

    def set_mode(mode):
        def apply(_event):
            view.transition = mode

        return apply

    def set_tier(tier_name):
        def apply(_event):
            set_motion_tier(tier_name)

        return apply

    def page(title, description):
        return Card(child=Column(children=[
            Text(text=title, font_size=24, strong=True),
            Text(text=description),
            Button(text="查看过渡", on_click=lambda _e: router.push("/detail")),
        ], spacing=12), padding=18)

    router.add_route("/home", lambda: page("首页", "过渡由 RouterView 负责，页面只需关注内容。"))
    router.add_route("/detail", lambda: page("详情页", "push 沿声明方向进入；router.back() 自动反转。"))
    router.add_route("/settings", lambda: page("设置页", "此条路由显式指定 transition='fade'。"), transition="fade")
    controls = Row(children=[
        Button(text="滑动", on_click=set_mode(RouteTransition.SLIDE_LEFT)),
        Button(text="淡入淡出", on_click=set_mode("fade")),
        Button(text="前进", on_click=lambda _e: router.push("/detail")),
        Button(text="返回", on_click=lambda _e: router.back()),
        Button(text="设置页", on_click=lambda _e: router.push("/settings")),
        Button(text="全动效", on_click=set_tier("full")),
        Button(text="减少动态", on_click=set_tier("reduced")),
    ], spacing=8)
    return Window(
        title="路由切换过渡", width=720, height=440, router=router,
        child=Column(children=[controls, Expanded(child=view)], spacing=12, padding=16),
    )

"""Switch + Match 控件测试

覆盖：响应式分支切换 / fallback / untrack builder 语义 / 嵌套 Switch。
"""

from lyncui import create_memo, create_signal
from lyncui.ui.control_flow import Match, Switch
from lyncui.ui.display.text import Text


def _texts(switch: Switch):
    return [child.text for child in switch.children]


def test_switch_reactive_branch_switch():
    """响应式条件变化时切换分支，未命中分支不构建"""
    status, set_status = create_signal("loading")
    is_loading = create_memo(lambda: status() == "loading")
    is_error = create_memo(lambda: status() == "error")
    built = []

    def make(label):
        def build():
            built.append(label)
            return Text(text=label)
        return build

    s = Switch(
        cases=[
            Match(when=is_loading, builder=make("loading")),
            Match(when=is_error, builder=make("error")),
            Match(when=None, builder=make("done")),
        ]
    )
    s.mount()
    assert _texts(s) == ["loading"]
    assert built == ["loading"], "仅命中分支的 builder 应被调用"

    set_status("error")
    assert _texts(s) == ["error"]
    assert built == ["loading", "error"]

    set_status("ok")
    assert _texts(s) == ["done"]
    assert built == ["loading", "error", "done"]


def test_switch_fallback_only_when_no_match():
    """fallback 仅在全部 case 未命中时构建；回到命中分支后销毁"""
    status, set_status = create_signal(True)
    flag = create_memo(lambda: status())
    built = []

    def fallback():
        built.append("fallback")
        return Text(text="兜底")

    s = Switch(
        cases=[Match(when=flag, builder=lambda: Text(text="命中"))],
        fallback=fallback,
    )
    s.mount()
    assert _texts(s) == ["命中"]
    assert built == [], "命中分支时不应调用 fallback"

    set_status(False)
    assert _texts(s) == ["兜底"]
    assert built == ["fallback"]

    # 仍未命中：fallback 保持不变，不重建
    set_status(False)
    assert _texts(s) == ["兜底"]
    assert built == ["fallback"]

    set_status(True)
    assert _texts(s) == ["命中"]


def test_switch_fallback_reactive_content_stays_alive():
    """fallback 子组件的响应式属性绑定在保持期间持续生效"""
    status, set_status = create_signal(False)
    counter, set_counter = create_signal(0)
    flag = create_memo(lambda: status())

    s = Switch(
        cases=[Match(when=flag, builder=lambda: Text(text="命中"))],
        fallback=lambda: Text(text=create_memo(lambda: f"count={counter()}")),
    )
    s.mount()
    assert _texts(s) == ["count=0"]

    set_counter(1)
    assert _texts(s) == ["count=1"], "fallback 内 memo 绑定应随信号更新"

    set_status(True)
    assert _texts(s) == ["命中"]
    set_counter(2)
    assert _texts(s) == ["命中"], "已销毁的 fallback 不应再影响显示"


def test_switch_builder_runs_untracked():
    """builder 内读取信号不建立依赖：不触发重建、构造结果为静态快照"""
    flag, set_flag = create_signal(True)
    count, set_count = create_signal(0)
    builds = []

    def build():
        builds.append(count())
        return Text(text=str(count()))

    s = Switch(cases=[Match(when=flag, builder=build)])
    s.mount()
    assert _texts(s) == ["0"]
    assert len(builds) == 1

    set_count(1)
    assert len(builds) == 1, "builder 内读取的信号不应触发重建"
    assert _texts(s) == ["0"], "快照值不随信号变化"

    set_flag(False)
    set_flag(True)
    assert len(builds) == 2, "分支切换才重建"
    assert _texts(s) == ["1"], "重建时读到最新值"


def test_switch_nested():
    """嵌套 Switch：内层独立响应，外层分支切换时内层整体销毁重建"""
    outer, set_outer = create_signal(True)
    inner, set_inner = create_signal("a")
    outer_flag = create_memo(lambda: outer())
    is_a = create_memo(lambda: inner() == "a")

    s = Switch(
        cases=[
            Match(
                when=outer_flag,
                builder=lambda: Switch(
                    cases=[
                        Match(when=is_a, builder=lambda: Text(text="内层A")),
                        Match(when=None, builder=lambda: Text(text="内层B")),
                    ]
                ),
            ),
            Match(
                when=None,
                builder=lambda: Text(text="外层兜底"),
            ),
        ]
    )
    s.mount()
    inner_switch = s.children[0]
    assert inner_switch.children[0].text == "内层A"

    set_inner("b")
    assert s.children[0] is inner_switch, "外层分支未变不应重建"
    assert inner_switch.children[0].text == "内层B"

    set_outer(False)
    assert s.children[0].text == "外层兜底"

    set_outer(True)
    new_inner = s.children[0]
    assert new_inner is not inner_switch, "外层切回应重建内层 Switch"
    assert new_inner.children[0].text == "内层B", "重建反映当前信号值"


def test_switch_cases_update_while_mounted():
    """运行期替换 cases 列表应重新订阅并重建分支"""
    status, set_status = create_signal("A")
    is_a = create_memo(lambda: status() == "A")
    is_b = create_memo(lambda: status() == "B")

    s = Switch(cases=[Match(when=is_a, builder=lambda: Text(text="第一组A"))])
    s.mount()
    assert _texts(s) == ["第一组A"]

    s.cases = [
        Match(when=is_a, builder=lambda: Text(text="第二组A")),
        Match(when=is_b, builder=lambda: Text(text="第二组B")),
    ]
    assert _texts(s) == ["第二组A"]

    set_status("B")
    assert _texts(s) == ["第二组B"]


def test_switch_static_cases_have_no_effect():
    """全静态条件不创建订阅 effect（无响应式依赖时零开销）"""
    s = Switch(cases=[Match(when=True, builder=lambda: Text(text="静态"))])
    s.mount()
    assert s._cleanup_fn is None
    assert _texts(s) == ["静态"]


def test_switch_unmount_cleans_child_and_subscription():
    """卸载后子组件销毁、条件信号变化不再重建"""
    status, set_status = create_signal("A")
    is_a = create_memo(lambda: status() == "A")

    s = Switch(cases=[Match(when=is_a, builder=lambda: Text(text="A"))])
    s.mount()
    child = s.children[0]

    s.unmount()
    assert len(s.children) == 0
    assert child._is_mounted is False

    set_status("B")
    assert len(s.children) == 0, "卸载后不应再重建分支"


def test_switch_fallback_setter_swaps_content():
    """运行期替换 fallback 应立即生效"""
    s = Switch(
        cases=[Match(when=False, builder=lambda: Text(text="不命中"))],
        fallback=lambda: Text(text="旧兜底"),
    )
    s.mount()
    assert _texts(s) == ["旧兜底"]

    s.fallback = lambda: Text(text="新兜底")
    assert _texts(s) == ["新兜底"]

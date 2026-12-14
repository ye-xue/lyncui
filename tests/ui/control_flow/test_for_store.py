"""For 集成 store 列表测试

覆盖：结构变化增删子组件（位移行重建并使用活代理）/ key 对齐移动复用行 /
字段突变不重建行 / 行内 memo 细粒度更新 / 整体替换重建该行 / 数据源切换 /
unmount 清理订阅。
"""

from tiny_gui import create_memo, create_signal
from tiny_gui.core import create_store, is_store, reconcile, unwrap
from tiny_gui.ui.control_flow import For
from tiny_gui.ui.display.text import Text


def _make_todos():
    todos, set_todos = create_store(
        [
            {"id": 1, "text": "A", "done": False},
            {"id": 2, "text": "B", "done": False},
            {"id": 3, "text": "C", "done": False},
        ]
    )
    return todos, set_todos


def _build_for(todos, created=None):
    created = created if created is not None else []

    def render(item):
        created.append(item["id"])
        return Text(text=item["text"])

    f = For(each=todos, key=lambda item: item["id"], builder=render)
    return f, created


def test_store_initial_render():
    """For 直接接收 store 列表代理并按 key 渲染"""
    todos, _ = _make_todos()
    f, created = _build_for(todos)
    f.mount()

    assert [c.text for c in f.children] == ["A", "B", "C"]
    assert created == [1, 2, 3]
    assert is_store(todos)


def test_store_append_creates_single_child():
    """append：只新增一个子组件，现有行复用（不重跑 builder）"""
    todos, _ = _make_todos()
    f, created = _build_for(todos)
    f.mount()
    originals = list(f.children)

    todos.append({"id": 4, "text": "D", "done": False})

    assert [c.text for c in f.children] == ["A", "B", "C", "D"]
    assert created == [1, 2, 3, 4], "只有新增项调用 builder"
    assert f.children[:3] == originals, "现有行实例应复用"


def test_store_remove_keeps_rows_before_removal():
    """remove 末项：无 index 位移的行复用，仅卸载被移除的行"""
    todos, _ = _make_todos()
    f, created = _build_for(todos)
    f.mount()
    originals = list(f.children)

    todos.remove({"id": 3, "text": "C", "done": False})

    assert [c.text for c in f.children] == ["A", "B"]
    assert created == [1, 2, 3], "无 index 位移时不应重跑 builder"
    assert f.children == originals[:2]


def test_store_remove_rebuilds_shifted_rows_with_live_proxies():
    """回归：remove 后 index 位移的行重建，行内回调持有活代理可继续写入

    旧实现按底层 raw 身份复用行，builder 闭包保留的 store 子代理已被父列表的
    结构性删除失效；删除后再点其它行的「切换」按钮抛 RuntimeError，界面不再更新
    （demo_store 复现）。
    """
    todos, _ = _make_todos()
    proxies = {}

    def render(item):
        proxies[item["id"]] = item
        return Text(
            text=create_memo(lambda: f"{'✓' if item['done'] else '○'} {item['text']}")
        )

    f = For(each=todos, key=lambda item: item["id"], builder=render)
    f.mount()

    todos.remove({"id": 1, "text": "A", "done": False})

    assert [c.text for c in f.children] == ["○ B", "○ C"]
    assert proxies[1].is_detached is True, "被删除项的旧代理应失效"
    assert proxies[2].is_detached is False, "位移行的 builder 应拿到活代理"
    assert proxies[3].is_detached is False

    # 行内回调（builder 闭包）继续写入不再抛错，行内 memo 同步更新
    proxies[2]["done"] = True
    proxies[3]["done"] = True
    assert [c.text for c in f.children] == ["✓ B", "✓ C"]


def test_store_move_reuses_children_by_key():
    """key 对齐的移动：行实例按 key 复用，仅顺序变化（builder 不重跑）"""
    todos, set_todos = _make_todos()
    f, created = _build_for(todos)
    f.mount()
    originals = {c.text: c for c in f.children}

    raw = unwrap(todos)
    set_todos(reconcile([raw[1], raw[0], raw[2]]))

    assert [c.text for c in f.children] == ["B", "A", "C"]
    assert created == [1, 2, 3], "移动不应重新调用 builder"
    assert f.children[0] is originals["B"]
    assert f.children[1] is originals["A"]
    assert f.children[2] is originals["C"]


def test_store_field_mutation_does_not_rebuild_rows():
    """字段突变：不重建行；行内 memo 细粒度更新"""
    todos, _ = _make_todos()
    created = []

    def render(item):
        created.append(item["id"])
        return Text(text=create_memo(lambda: item["text"]))

    f = For(each=todos, key=lambda item: item["id"], builder=render)
    f.mount()
    row_a = f.children[0]

    todos[0]["text"] = "A2"

    assert f.children[0] is row_a, "字段突变不应重建行"
    assert created == [1, 2, 3], "字段突变不应重跑 builder"
    assert row_a.text == "A2", "行内 memo 应更新文本"


def test_store_row_memos_survive_structural_rebuilds():
    """each 为派生 memo（每次返回新列表）时，既有行的行内 memo 保持订阅

    回归（store 行内 memo）：晚到重建在 each 绑定 effect 中执行，builder 内的
    create_memo 曾被注册为该 effect 的子 owner，effect 下次重跑时被级联销毁
    ——新增行之后既有行"可见但永不更新"。
    """
    todos, _ = create_store([{"id": 1, "text": "A", "done": False}])
    visible = create_memo(lambda: list(todos))

    def render(item):
        return Text(text=create_memo(lambda: f"{'✓' if item['done'] else '○'} {item['text']}"))

    f = For(each=visible, key=lambda item: item["id"], builder=render)
    f.mount()

    todos.append({"id": 2, "text": "B", "done": False})
    todos.append({"id": 3, "text": "C", "done": False})

    row_a = f.children[0]
    row_b = f.children[1]
    todos[0]["done"] = True
    todos[1]["done"] = True

    assert f.children[0] is row_a and f.children[1] is row_b, "字段突变不应重建行"
    assert row_a.text == "✓ A", "append 重建后行内 memo 应仍在订阅"
    assert row_b.text == "✓ B", "append 重建后行内 memo 应仍在订阅"


def test_store_row_memo_updates_after_clear_then_append():
    """清空后追加的行，行内 memo 立即可用（demo 报告场景）"""
    todos, _ = create_store([{"id": 1, "text": "A", "done": True}])
    visible = create_memo(lambda: list(todos))
    f = For(
        each=visible,
        key=lambda item: item["id"],
        builder=lambda item: Text(
            text=create_memo(lambda: f"{'✓' if item['done'] else '○'} {item['text']}")
        ),
    )
    f.mount()

    todos.clear()
    assert f.children == []

    for _ in range(3):
        new_id = max((t["id"] for t in todos), default=0) + 1
        todos.append({"id": new_id, "text": f"新任务 {new_id}", "done": False})

    assert [c.text for c in f.children] == ["○ 新任务 1", "○ 新任务 2", "○ 新任务 3"]

    rows = list(f.children)
    todos[0]["done"] = True
    todos[1]["done"] = True
    todos[2]["done"] = True

    assert [c.text for c in f.children] == ["✓ 新任务 1", "✓ 新任务 2", "✓ 新任务 3"]
    assert f.children == rows, "字段突变不应重建行"


def test_store_wholesale_replacement_rebuilds_single_row():
    """整体替换 item：只重建该行（其他行复用）"""
    todos, _ = _make_todos()
    f, created = _build_for(todos)
    f.mount()
    originals = list(f.children)

    todos[1] = {"id": 2, "text": "B2", "done": False}

    assert [c.text for c in f.children] == ["A", "B2", "C"]
    assert f.children[0] is originals[0], "未变化行应复用"
    assert f.children[1] is not originals[1], "替换行应重建"
    assert f.children[2] is originals[2], "未变化行应复用"
    assert created == [1, 2, 3, 2], "仅替换行重新调用 builder"


def test_store_unmount_cleans_subscription():
    """unmount 后结构订阅清理：后续 append 不再重建"""
    todos, _ = _make_todos()
    f, created = _build_for(todos)
    f.mount()

    f.unmount()
    assert f._store_cleanup is None, "unmount 应清理 store 订阅"

    todos.append({"id": 4, "text": "D", "done": False})
    assert f.children == [], "卸载后不应再重建子组件"
    assert created == [1, 2, 3]


def test_store_and_signal_source_switch():
    """数据源在 store 列表与 signal 列表之间切换"""
    todos, _ = _make_todos()
    f, created = _build_for(todos)
    f.mount()
    assert len(f.children) == 3

    # store → signal
    items, set_items = create_signal([{"id": 9, "text": "X", "done": False}])
    f.each = items
    assert [c.text for c in f.children] == ["X"], "切换到 signal 应同步初始值"

    set_items([{"id": 9, "text": "X", "done": False}, {"id": 10, "text": "Y", "done": False}])
    assert len(f.children) == 2

    # signal → store（切回后 store 结构订阅重建）
    f.each = todos
    assert [c.text for c in f.children] == ["A", "B", "C"]
    todos.append({"id": 4, "text": "D", "done": False})
    assert [c.text for c in f.children] == ["A", "B", "C", "D"]


def test_store_builder_change_rebuilds():
    """运行期修改 builder：store 数据源同样强制重建全部行"""
    todos, _ = _make_todos()
    f, _ = _build_for(todos)
    f.mount()

    f.builder = lambda item: Text(text=f"[{item['text']}]")
    assert [c.text for c in f.children] == ["[A]", "[B]", "[C]"]

    # 订阅保持有效
    todos.append({"id": 4, "text": "D", "done": False})
    assert [c.text for c in f.children] == ["[A]", "[B]", "[C]", "[D]"]


def test_store_index_builder_rebuilds_on_move():
    """builder 使用 index 时：移动导致 index 变化 → 该行按序号语义重建"""
    todos, set_todos = _make_todos()
    created = []

    def render(item, index):
        created.append((item["id"], index))
        return Text(text=f"{index}:{item['text']}")

    f = For(each=todos, key=lambda item: item["id"], builder=render)
    f.mount()
    assert [c.text for c in f.children] == ["0:A", "1:B", "2:C"]

    raw = unwrap(todos)
    set_todos(reconcile([raw[1], raw[0], raw[2]]))

    assert [c.text for c in f.children] == ["0:B", "1:A", "2:C"]
    assert len(created) == 5, "index 变化的行应重建（A、B 各一次）"


def test_store_clear_removes_all_rows():
    """clear：全部行卸载"""
    todos, _ = _make_todos()
    f, created = _build_for(todos)
    f.mount()

    todos.clear()

    assert f.children == []
    assert created == [1, 2, 3], "清空不应重跑 builder"

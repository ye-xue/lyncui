"""
createStore 细粒度响应式 store 完整演示

对齐 SolidJS createStore：读取自动建立路径级订阅，写入只通知相关订阅者。
消除不可变更新的样板代码：

    # create_signal（不可变更新）
    set_todos([{**t, "done": True} if t["id"] == 1 else t for t in todos()])

    # create_store（就地更新 + 路径 set）
    todos[0]["done"] = True
    set_todos(0, "done", True)

演示内容：
  1. Todo 列表 - 就地增删勾选（todos.append / todos.remove / todos[i].done = ...）
  2. 路径 setter - set_todos(path..., value) / 浅合并写
  3. produce / reconcile - draft 批量突变 / 引用保留式整体替换
  4. unwrap - 原始数据引用（序列化/调试），过滤列表用 memo 派生
"""

from lyncui.core import create_memo, create_signal, create_store, produce, reconcile, unwrap
from lyncui.ui import Button, Column, ListView, Row, SizedBox, Text, Window
from lyncui.ui.control_flow import For, Show


def create_demo_window():
    todos, set_todos = create_store(
        [
            {"id": 1, "text": "学习 LyncUI", "done": False},
            {"id": 2, "text": "写文档", "done": True},
            {"id": 3, "text": "发布 v1.0", "done": False},
        ]
    )
    filter_type, set_filter_type = create_signal("all")

    def _filtered():
        current = filter_type()
        if current == "active":
            return [item for item in todos if not item["done"]]
        if current == "completed":
            return [item for item in todos if item["done"]]
        return list(todos)

    filtered_items = create_memo(_filtered)
    todos_empty = create_memo(lambda: len(todos) == 0)
    todos_count = create_memo(
        lambda: f"共 {len(todos)} 个任务，已完成 {sum(1 for t in todos if t['done'])} 个"
    )
    filtered_count = create_memo(
        lambda: f"显示 {len(filtered_items())} / {len(todos)} 项 (过滤: {filter_type()})"
    )

    def _raw_snapshot() -> str:
        # unwrap 不产生订阅（§21）：先遍历代理读全字段建立订阅，
        # 保证任意变更（增删/字段写/produce/reconcile）后调试快照同步刷新
        for _item in todos:
            _ = (_item["text"], _item["done"])
        return f"unwrap(todos) 原始数据: {[t['text'] for t in unwrap(todos)]}"

    raw_summary = create_memo(_raw_snapshot)

    def add_todo(event):
        new_id = max([t["id"] for t in todos], default=0) + 1
        # 就地追加：仅新增行构建，现有行实例保留
        todos.append({"id": new_id, "text": f"新任务 {new_id}", "done": False})

    def toggle_first(event):
        if len(todos) == 0:
            return
        # 就地字段更新：不重建任何行，行内 memo 自动更新
        todos[0]["done"] = not todos[0]["done"]

    def mark_second_done(event):
        # 路径 setter：set_todos(index, key, value)
        if len(todos) > 1:
            set_todos(1, "done", True)

    def rename_third(event):
        # 浅合并写：set_todos(index, {...})
        if len(todos) > 2:
            set_todos(2, {"text": "发布 v2.0（已合并写）"})

    def complete_all(event):
        # produce：draft 可写快照上批量突变，结束后统一浅 diff 落盘
        set_todos(produce(lambda draft: [item.update({"done": True}) for item in draft]))

    def reset_todos(event):
        # reconcile：按 key 对齐做引用保留式整体替换（未变项保留代理）
        set_todos(
            reconcile(
                [
                    {"id": 1, "text": "学习 LyncUI", "done": False},
                    {"id": 2, "text": "写文档", "done": True},
                    {"id": 3, "text": "发布 v1.0", "done": False},
                ]
            )
        )

    def remove_completed(event):
        for item in [t for t in todos if t["done"]]:
            todos.remove(item)

    def remove_todo(item):
        todos.remove(item)

    def toggle_todo(item):
        item["done"] = not item["done"]

    content = Column(
        children=[
            Text(text="createStore 细粒度响应式 store 演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="对齐 SolidJS createStore：就地更新，无需构造新列表", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  Todo 列表 - 就地增删勾选", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="todos.append(...) / todos.remove(item) / item['done'] = not item['done']", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Button(text="添加任务", on_click=add_todo),
                    SizedBox(width=10),
                    Button(text="切换第一个", on_click=toggle_first),
                    SizedBox(width=10),
                    Button(text="删除已完成", on_click=remove_completed),
                ]
            ),
            SizedBox(height=10),
            For(
                each=filtered_items,
                key=lambda item: item["id"],
                builder=lambda item: Row(
                    children=[
                        # 行内 memo：字段突变时只更新文本，不重建行
                        Text(
                            text=create_memo(
                                lambda: f"{'✓' if item['done'] else '○'} {item['text']}"
                            ),
                            font_size=16,
                        ),
                        SizedBox(width=10),
                        Button(text="切换", on_click=lambda e: toggle_todo(item)),
                        SizedBox(width=5),
                        Button(color='danger', variant='solid', text="删除", on_click=lambda e: remove_todo(item)),
                    ]
                ),
            ),
            Show(
                when=todos_empty,
                builder=lambda: Text(text="暂无任务，点击添加", color="info", font_size=14),
            ),
            SizedBox(height=10),
            Text(text=todos_count, font_size=14, color="info"),
            SizedBox(height=30),
            Text(text="2  路径 setter / 合并写 / produce", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="set_todos(1, 'done', True) / set_todos(2, {'text': ...})", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Button(text="完成第二个", on_click=mark_second_done),
                    SizedBox(width=10),
                    Button(text="重命名第三个", on_click=rename_third),
                    SizedBox(width=10),
                    Button(text="全部完成 (produce)", on_click=complete_all),
                ]
            ),
            SizedBox(height=30),
            Text(text="3  reconcile 整体替换（引用保留）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="按 id 对齐 diff：未变项保留子代理，变化字段原地更新", color="info", font_size=12),
            SizedBox(height=15),
            Button(text="重置为初始数据 (reconcile)", on_click=reset_todos),
            SizedBox(height=30),
            Text(text="4  过滤列表 + unwrap", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="过滤 memo 直接迭代 store；unwrap 返回原始数据（调试）", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Button(text="全部", on_click=lambda e: set_filter_type("all")),
                    SizedBox(width=5),
                    Button(text="未完成", on_click=lambda e: set_filter_type("active")),
                    SizedBox(width=5),
                    Button(text="已完成", on_click=lambda e: set_filter_type("completed")),
                ]
            ),
            SizedBox(height=10),
            Text(text=filtered_count, font_size=14, color="info"),
            SizedBox(height=10),
            Text(text=raw_summary, font_size=12, color="info"),
        ],
        spacing=10,
    )

    window = Window(
        title="createStore 细粒度响应式 store 演示",
        width=820,
        height=900,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("createStore 细粒度响应式 store 完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. Todo 列表 - 就地增删勾选（append / remove / 字段赋值）")
    print("  2. 路径 setter - set_store(path..., value) / 浅合并写 / produce")
    print("  3. reconcile - 引用保留式整体替换")
    print("  4. 过滤列表 + unwrap 原始数据")
    print()
    print("对比 examples/control_flow/demo_for.py（不可变更新版）")
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()

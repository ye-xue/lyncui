"""
For 列表渲染组件完整功能演示

For 组件类似 Vue 的 v-for，根据响应式列表动态渲染子组件。
支持 key 函数用于优化，列表变化时自动更新 UI。

推荐配合 create_signal 使用（命令式 API）：
- set_fruits(fruits() + [item])    追加
- set_fruits([x for x in fruits() if x != item])    移除
- set_fruits([...])                整体更新（如单条修改后替换）

builder 函数可直接读取 item 字段渲染（无需手动 create_memo）：
修改 item 时返回新对象（如 {**t, "done": True}）即触发该项重渲染，
引用未变的项复用子组件保留状态。

空列表占位：使用 Show 组件控制，条件用 create_memo 派生
（如 empty = create_memo(lambda: len(fruits()) == 0); Show(when=empty, ...)）。

演示内容：
  1. 基础列表渲染 - 响应式列表 + Show 空状态占位
  2. Todo 列表 - create_signal 命令式增删改 + index 序号
  3. 配合 create_memo 过滤
"""

from lyncui.core import create_memo, create_signal
from lyncui.ui import Button, Column, ListView, Row, SizedBox, Text, Window
from lyncui.ui.control_flow import For, Show


def create_demo_window():
    fruits, set_fruits = create_signal(["Apple", "Banana", "Cherry"])

    todos, set_todos = create_signal(
        [
            {"id": 1, "text": "学习 LyncUI", "done": False},
            {"id": 2, "text": "写文档", "done": True},
            {"id": 3, "text": "发布 v1.0", "done": False},
        ]
    )

    items, set_items = create_signal(
        [
            {"id": 1, "name": "Item 1", "done": False},
            {"id": 2, "name": "Item 2", "done": True},
            {"id": 3, "name": "Item 3", "done": False},
            {"id": 4, "name": "Item 4", "done": True},
        ]
    )
    filter_type, set_filter_type = create_signal("all")

    filters = {
        "all": lambda item: True,
        "active": lambda item: not item["done"],
        "completed": lambda item: item["done"],
    }

    filtered_items = create_memo(
        lambda: [item for item in items() if filters[filter_type()](item)]
    )

    fruits_count = create_memo(lambda: f"共 {len(fruits())} 个水果")
    fruits_empty = create_memo(lambda: len(fruits()) == 0)
    todos_count = create_memo(lambda: f"共 {len(todos())} 个任务，已完成 {sum(1 for t in todos() if t['done'])} 个")
    todos_empty = create_memo(lambda: len(todos()) == 0)
    filtered_count = create_memo(
        lambda: f"显示 {len(filtered_items())} / {len(items())} 项 (过滤: {filter_type()})"
    )

    def add_fruit(event):
        fruit_pool = ["Durian", "Elderberry", "Fig", "Grape", "Honeydew"]
        current = fruits()
        remaining = [f for f in fruit_pool if f not in current]
        set_fruits(current + [remaining[0] if remaining else f"Fruit {len(current) + 1}"])

    def remove_last_fruit(event):
        current = fruits()
        if len(current) > 0:
            set_fruits(current[:-1])

    def add_todo(event):
        current = todos()
        new_id = max([t["id"] for t in current], default=0) + 1
        set_todos(current + [{"id": new_id, "text": f"新任务 {new_id}", "done": False}])

    def toggle_todo(todo):
        current = todos()
        idx = current.index(todo)
        set_todos([t if i != idx else {**t, "done": not t["done"]} for i, t in enumerate(current)])

    def remove_todo(todo):
        set_todos([x for x in todos() if x != todo])

    def remove_completed(event):
        set_todos([t for t in todos() if not t["done"]])

    def add_item(event):
        new_id = max([i["id"] for i in items()], default=0) + 1
        set_items(items() + [{"id": new_id, "name": f"Item {new_id}", "done": False}])

    content = Column(
        children=[
            Text(text="For 列表渲染组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="类似 Vue 的 v-for，根据列表动态渲染子组件", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  基础列表渲染 + 空状态占位", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="create_signal 命令式增删，清空列表后 Show 显示占位", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Button(text="添加水果", on_click=add_fruit),
                    SizedBox(width=10),
                    Button(text="移除最后一个", on_click=remove_last_fruit),
                ]
            ),
            SizedBox(height=10),
            For(
                each=fruits,
                builder=lambda item, index: Text(text=f"{index + 1}. {item}", font_size=16),
            ),
            Show(
                when=fruits_empty,
                builder=lambda: Text(text="列表为空，点击添加水果", color="info", font_size=14),
            ),
            SizedBox(height=10),
            Text(text=fruits_count, font_size=14, color="info"),
            SizedBox(height=30),
            Text(text="2  Todo 列表 - 命令式增删改", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="set_todos(todos() + [item]) / set_todos([x for x in todos() if ...]) / 整体替换", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Button(text="添加任务", on_click=add_todo),
                    SizedBox(width=10),
                    Button(text="删除已完成", on_click=remove_completed),
                ]
            ),
            SizedBox(height=10),
            For(
                each=todos,
                key=lambda item: item["id"],
                builder=lambda item, index: Row(
                    children=[
                        Text(
                            text=f"{index + 1}. {'✓' if item['done'] else '○'} {item['text']}",
                            font_size=16,
                        ),
                        SizedBox(width=10),
                        Button(
                            text="切换",
                            on_click=lambda e: toggle_todo(item),
                        ),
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
            Text(text="3  配合 create_memo 过滤", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="使用 Memo 派生过滤列表，For 自动响应变化", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Button(text="全部", on_click=lambda e: set_filter_type("all")),
                    SizedBox(width=5),
                    Button(text="未完成", on_click=lambda e: set_filter_type("active")),
                    SizedBox(width=5),
                    Button(text="已完成", on_click=lambda e: set_filter_type("completed")),
                    SizedBox(width=15),
                    Button(text="添加", on_click=add_item),
                ]
            ),
            SizedBox(height=10),
            For(
                each=filtered_items,
                key=lambda item: item["id"],
                builder=lambda item: Text(
                    text=f"{'✓' if item['done'] else '○'} {item['name']}",
                    font_size=16,
                ),
            ),
            SizedBox(height=10),
            Text(text=filtered_count, font_size=14, color="info"),
        ],
        spacing=10,
    )

    window = Window(
        title="For 列表渲染组件演示",
        width=800,
        height=900,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("For 列表渲染组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 基础列表渲染 - create_signal + Show 空状态占位")
    print("  2. Todo 列表 - 命令式增删改（append/remove/整体替换）+ index 序号")
    print("  3. 配合 create_memo 过滤")
    print()
    print("提示：For (v-for) 列表变化时自动更新 UI")
    print("      key 函数帮助 For 识别列表项，优化更新")
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()

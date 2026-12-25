"""
Index 按索引复用的列表渲染演示（对比 For 的 keyed 复用）

Index 语义（SolidJS Index）：
- 按索引复用行：列表移动/内容变化时行不重建，行内 item getter 原地更新
- builder 接收 (item, index)，item 是每索引一个的响应式 getter
- 与 For 的差异：For 按 key/item 身份复用（key 变化重建行；builder 读取
  index 时，列表移动导致序号变化也会重建该行）
"""

from lyncui.core import create_memo, create_signal
from lyncui.ui import Button, Column, ListView, Row, SizedBox, Text, Window
from lyncui.ui.control_flow import For, Index


def create_demo_window():
    window = Window(title="Index 按索引复用演示", width=820, height=760)

    items, set_items = create_signal(["A", "B", "C", "D"])
    update_seq = 0

    def rotate_left(event):
        current = items()
        set_items(current[1:] + current[:1])

    def update_first(event):
        # 写入新字符串对象：For 以 item 身份作 key，该行重建；Index 原地更新文本
        nonlocal update_seq
        update_seq += 1
        current = items()
        set_items([f"★ 更新 #{update_seq}", *current[1:]])

    def append(event):
        current = items()
        set_items([*current, f"新项 {len(current) + 1}"])

    def remove_last(event):
        current = items()
        if current:
            set_items(current[:-1])

    index_rows = []
    for_rows = []
    # builder 内写入信号，计数才能驱动文本更新（普通 list 的 len 不是响应式依赖）
    index_build_count, set_index_build_count = create_signal(0)
    for_build_count, set_for_build_count = create_signal(0)

    def build_index_row(item, index):
        # item 是响应式 getter：直接传给组件属性自动绑定（内容变化不重建行）
        row = Row(
            children=[
                Text(text=create_memo(lambda: f"{index}. {item()}"), font_size=16),
            ]
        )
        index_rows.append(row)
        set_index_build_count(len(index_rows))
        return row

    def build_for_row(item, index):
        row = Row(children=[Text(text=f"{index}. {item}", font_size=16)])
        for_rows.append(row)
        set_for_build_count(len(for_rows))
        return row

    count_text = create_memo(lambda: f"共 {len(items())} 项")
    index_builds = create_memo(lambda: f"Index builder 调用次数: {index_build_count()}")
    for_builds = create_memo(lambda: f"For builder 调用次数: {for_build_count()}")

    content = Column(
        children=[
            Text(text="Index 按索引复用演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="Index 按索引复用行；For 按 item 身份复用行（key 或序号变化时重建）", color="info", font_size=14),
            SizedBox(height=20),
            Row(
                children=[
                    Button(text="左移一位（移动）", on_click=rotate_left),
                    SizedBox(width=8),
                    Button(text="修改第一项", on_click=update_first),
                    SizedBox(width=8),
                    Button(text="追加", on_click=append),
                    SizedBox(width=8),
                    Button(text="移除末尾", on_click=remove_last),
                ]
            ),
            SizedBox(height=8),
            Text(text=count_text, color="info", font_size=12),
            SizedBox(height=20),
            Text(text="1  Index：移动不重建行（item getter 原地更新）", font_size=18, strong=True),
            SizedBox(height=8),
            Text(text=index_builds, color="info", font_size=12),
            SizedBox(height=8),
            Index(each=items, builder=build_index_row),
            SizedBox(height=25),
            Text(text="2  For 对照：按 item 身份复用行（key 变则重建）", font_size=18, strong=True),
            SizedBox(height=8),
            Text(text=for_builds, color="info", font_size=12),
            SizedBox(height=8),
            For(each=items, builder=build_for_row),
            SizedBox(height=10),
            Text(text="提示：点击「左移一位」——Index 行实例全部保留、内容原地更新；For 的 builder 读取 index，移动后序号变化会重建各行", color="info", font_size=12),
            SizedBox(height=4),
            Text(text="注意：「修改第一项」写入新对象 → For 因 key 变化重建该行，Index 原地更新文本", color="info", font_size=12),
        ],
        spacing=8,
    )

    window.add_child(ListView(padding=20, child=content))
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Index 按索引复用的列表渲染演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. Index：按索引复用行，移动/内容变化时行不重建")
    print("  2. For 对照：按 item 身份复用行（key 变则重建行）")
    print("  3. 「修改第一项」：Index 原地更新文本，For 重建该行")
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()

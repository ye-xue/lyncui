"""
Solid 风格 Context + createSelector showcase

用法：
    python examples/core/demo_context.py

演示：
1. create_context / use_context：跨层级注入（无需逐层透传构造参数）
2. 两种响应式 value 模式：store 代理（字段级）/ 含 signal getter 的容器（信号级）
3. 嵌套 Provider：内层覆盖外层，未覆盖的 context 沿链继承
4. createSelector：列表选中态 O(1) 更新（切换只重绘旧/新两行）
"""

from lyncui import (
    Button,
    Column,
    For,
    Provider,
    Row,
    SizedBox,
    Text,
    Window,
    create_context,
    create_memo,
    create_selector,
    create_signal,
    create_store,
    use_context,
)

# 主题 context：value 传 store 代理（字段级响应）
ThemeContext = create_context("浅色", name="Theme")
# 语言 context：value 传含 signal getter 的容器（信号级响应）
LangContext = create_context("zh", name="Lang")


def app():
    theme_store, set_theme_store = create_store({"name": "浅色"})
    local_store, _ = create_store({"name": "护眼绿"})  # 嵌套 Provider 的局部主题
    lang, set_lang = create_signal("zh")
    lang_container = {"current": lang}  # 值内放 getter：消费侧持续响应

    items, _ = create_signal(
        [
            {"id": 1, "text": "条目一"},
            {"id": 2, "text": "条目二"},
            {"id": 3, "text": "条目三"},
        ]
    )
    selected_id, set_selected_id = create_signal(1)
    # key 提取器：条目 dict → 可哈希 id
    is_selected = create_selector(selected_id, key_of=lambda item: item["id"])

    class Header(Column):
        """on_mount（setup 阶段）捕获注入值，memo 绑定到子 Text"""

        def __init__(self, **kwargs):
            super().__init__(children=[], spacing=4, **kwargs)

        def on_mount(self):
            theme = use_context(ThemeContext)  # store 代理：memo 内字段级订阅
            lang_ctx = use_context(LangContext)  # 容器：getter 持续响应
            self.add_child(
                Text(text=create_memo(lambda: f"主题：{theme['name']}"), font_size=18, strong=True)
            )
            self.add_child(
                Text(
                    text=create_memo(
                        lambda: "中文界面" if lang_ctx["current"]() == "zh" else "English UI"
                    ),
                    font_size=14,
                )
            )

    class LocalSection(Provider):
        """嵌套 Provider：仅覆盖 ThemeContext（LangContext 沿链继承外层）"""

        def __init__(self, **kwargs):
            super().__init__(
                context=ThemeContext,
                value=local_store,
                child=lambda: Column(
                    children=[
                        Header(),
                        Text(text="↑ 该 Header 读到内层主题（外层切换不影响）", font_size=12),
                    ],
                    spacing=4,
                ),
                **kwargs,
            )

    class ItemList(Column):
        def __init__(self, **kwargs):
            super().__init__(
                children=[
                    For(
                        each=items,
                        key=lambda item: item["id"],
                        builder=lambda item: Text(
                            # selector 谓词在 memo 内读取：只有选中态翻转的行重跑
                            text=create_memo(
                                lambda: ("◉ " if is_selected(item) else "○ ") + item["text"]
                            ),
                            font_size=16,
                        ),
                    ),
                    Text(text=create_memo(lambda: f"当前选中：第 {selected_id()} 项"), font_size=12),
                ],
                spacing=4,
                **kwargs,
            )

    content = Column(
        children=[
            Header(),
            SizedBox(height=8),
            Row(
                children=[
                    Button(
                        text="切换主题",
                        on_click=lambda e: set_theme_store(
                            "name", "深色" if theme_store["name"] == "浅色" else "浅色"
                        ),
                    ),
                    SizedBox(width=6),
                    Button(
                        text="切换语言",
                        on_click=lambda e: set_lang("en" if lang() == "zh" else "zh"),
                    ),
                ]
            ),
            SizedBox(height=16),
            Text(text="createSelector：选中切换只更新旧/新两行", font_size=16, strong=True),
            SizedBox(height=6),
            ItemList(),
            SizedBox(height=8),
            Row(
                children=[
                    Button(
                        text="选中下一项",
                        on_click=lambda e: set_selected_id.update(lambda i: i % 3 + 1),
                    ),
                ]
            ),
            SizedBox(height=16),
            Text(text="嵌套 Provider（内层覆盖外层）", font_size=16, strong=True),
            SizedBox(height=6),
            LocalSection(),
        ],
        spacing=6,
    )

    # 根级双层 Provider（主题 / 语言），子树任意深度 use_context 读取
    return Provider(
        context=ThemeContext,
        value=theme_store,
        child=lambda: Provider(
            context=LangContext,
            value=lang_container,
            child=lambda: content,
        ),
    )


def create_demo_window():
    # 先建 Window 再调用 app()：app 内的 store/signal 需要事件循环可用
    window = Window(title="Solid 风格 Context + Selector", width=680, height=760)
    window.add_child(app())
    return window


if __name__ == "__main__":
    create_demo_window().run()

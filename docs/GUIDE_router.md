# 路由系统使用指南

## 📚 目录

- [快速开始](#快速开始)
- [基础路由](#基础路由)
- [参数化路由](#参数化路由)
- [查询参数](#查询参数)
- [命名路由](#命名路由)
- [路由守卫](#路由守卫)
- [导航方法](#导航方法)
- [RouterView 组件](#routerview-组件)
- [高级用法](#高级用法)
- [嵌套路由](#嵌套路由)
- [内部原理](#内部原理)
- [最佳实践](#最佳实践)
- [常见问题](#常见问题)
- [注意事项与常见陷阱](#注意事项与常见陷阱)

---

## 快速开始

### 导入路由模块

```python
from tiny_gui.core import Router, RouteConfig, RouteRecord
from tiny_gui.ui import RouterView, Window, Column, Text, Button
```

### 最简示例

```python
from tiny_gui.core import Router
from tiny_gui.ui import RouterView, Window, Column, Text, Button

# 1. 创建路由器
router = Router()

# 2. 定义页面组件
class HomePage(Column):
    def __init__(self, **kwargs):
        super().__init__(
            children=[
                Text(text="首页", font_size=24),
                Button(text="去关于页", on_click=lambda e=None: router.push('/about'))
            ],
            spacing=20,
            padding=40
        )

class AboutPage(Column):
    def __init__(self, **kwargs):
        super().__init__(
            children=[
                Text(text="关于页面", font_size=24),
                Button(text="返回首页", on_click=lambda e=None: router.push('/home'))
            ],
            spacing=20,
            padding=40
        )

# 3. 注册路由
router.add_route('/home', HomePage)
router.add_route('/about', AboutPage)

# 4. 创建路由视图
router_view = RouterView()

# 5. 设置导航回调
def on_navigate(route_record):
    router_view.update_route(route_record)

router.on_navigate(on_navigate)

# 6. 导航到初始页面
router.push('/home')

# 7. 创建窗口并运行（router 注册在 Window 上，RouterView 自动获取）
window = Window(
    title="路由示例",
    width=800,
    height=600,
    child=router_view,
    router=router
)

window.run()
```

---

## 基础路由

### 注册路由

```python
router = Router()

# 方式1: 基本注册
router.add_route('/home', HomePage)

# 方式2: 带名称
router.add_route('/about', AboutPage, name='about')

# 方式3: 带元数据
router.add_route(
    '/dashboard', 
    DashboardPage,
    name='dashboard',
    meta={'requires_auth': True, 'title': '仪表盘'}
)
```

### 路由配置参数

```python
router.add_route(
    path='/user/profile',          # 路由路径
    component=UserProfilePage,     # 组件类或工厂函数
    name='profile',                # 路由名称（可选）
    meta={'icon': 'user'},         # 元数据（可选）
    before_enter=auth_guard,       # 进入前守卫（可选）
    before_leave=save_changes      # 离开前守卫（可选）
)
```

---

## 参数化路由

### 定义参数化路由

```python
# :id 表示参数
router.add_route('/user/:id', UserProfilePage)
router.add_route('/article/:category/:id', ArticlePage)
```

### 访问路由参数

```python
class UserProfilePage(Column):
    def __init__(self, id=None, **kwargs):
        self.user_id = id  # 从路由参数获取
        
        super().__init__(
            children=[
                Text(text=f"用户ID: {self.user_id}", font_size=20),
                Button(text="返回", on_click=lambda e=None: self.get_router().back())
            ],
            spacing=20,
            padding=40
        )
```

### 导航到参数化路由

```python
# 直接拼接路径
router.push('/user/123')
router.push('/user/456')

# 或者使用命名路由（推荐）
router.push_by_name('user_profile', params={'id': '789'})
```

---

## 查询参数

### 带查询参数导航

```python
# 方式1: 在路径中直接包含
router.push('/search?q=python&page=2')

# 方式2: 使用query参数
router.push('/search', query={'q': 'python', 'page': '2'})
```

### 访问查询参数

```python
class SearchPage(Column):
    def __init__(self, **kwargs):
        # 从当前路由获取查询参数
        router = self.get_router()
        current_route = router.get_current_route()
        search_query = current_route.query.get('q', '')
        page = current_route.query.get('page', '1')
        
        super().__init__(
            children=[
                Text(text=f"搜索: {search_query}"),
                Text(text=f"页码: {page}")
            ],
            spacing=20,
            padding=40
        )
```

---

## 命名路由

### 注册命名路由

```python
router.add_route('/user/:id', UserProfilePage, name='user_profile')
router.add_route('/article/:category/:id', ArticlePage, name='article_detail')
```

### 使用命名路由导航

```python
# 通过名称导航，更安全且易于维护
router.push_by_name('user_profile', params={'id': '123'})
router.push_by_name('article_detail', params={
    'category': 'tech',
    'id': '456'
})

# 带查询参数
router.push_by_name('search', query={'q': 'python'})
```

**优势：**
- ✅ 路径变更时无需修改所有导航代码
- ✅ 类型安全（参数名明确）
- ✅ 更易读和维护

---

## 路由守卫

### 全局守卫

```python
# 进入前守卫 - 权限验证
def auth_guard(to_route, from_route):
    """检查用户是否已登录"""
    if to_route.config.meta.get('requires_auth'):
        if not is_user_logged_in():
            print("请先登录")
            router.push('/login')
            return False  # 阻止导航
    return True  # 允许导航

# 注册守卫
router.add_route('/dashboard', DashboardPage, before_enter=auth_guard)
```

### 离开前守卫

```python
def save_changes_guard(to_route, from_route):
    """离开前提示保存更改"""
    if has_unsaved_changes():
        result = show_confirm_dialog("有未保存的更改，确定要离开吗？")
        return result  # True=允许离开，False=阻止离开
    return True

router.add_route('/editor', EditorPage, before_leave=save_changes_guard)
```

### 守卫函数签名

```python
def before_enter(to_route: RouteRecord, from_route: Optional[RouteRecord]) -> bool:
    """
    进入前守卫
    
    Args:
        to_route: 目标路由
        from_route: 来源路由（可能为None）
    
    Returns:
        True=允许导航，False=阻止导航
    """
    pass

def before_leave(to_route: RouteRecord, from_route: Optional[RouteRecord]) -> bool:
    """
    离开前守卫
    
    Args:
        to_route: 目标路由
        from_route: 来源路由
    
    Returns:
        True=允许离开，False=阻止离开
    """
    pass
```

---

## 导航方法

### push - 推入新路由

```python
# 添加到历史记录，可以返回
router.push('/home')
router.push('/user/123')
```

### replace - 替换当前路由

```python
# 不添加到历史记录，无法返回
router.replace('/login')  # 登录后替换为首页
router.replace('/dashboard')
```

### back - 返回上一页

```python
# 返回历史记录中的上一页
router.back()

# 检查是否可以返回
if router.can_go_back():
    router.back()
```

### push_by_name - 通过名称导航

```python
# 推荐使用命名路由
router.push_by_name('user_profile', params={'id': '123'})
router.push_by_name('search', query={'q': 'keyword'})
```

---

## RouterView 组件

### 基本用法

```python
# 1. 创建路由器和路由视图
router = Router()
router_view = RouterView()

# 2. 注册导航回调
def on_navigate(route_record):
    router_view.update_route(route_record)

router.on_navigate(on_navigate)

# 3. 在窗口中使用（router 注册在 Window 上，RouterView 自动获取）
window = Window(
    title="应用",
    child=router_view,
    router=router
)
```

### 与布局组件结合

```python
from tiny_gui.ui import Column, Row, Container

# 带侧边栏的布局
class AppLayout(Column):
    def __init__(self, **kwargs):
        self.router_view = RouterView()
        
        # 注册导航回调
        self.get_router().on_navigate(lambda route: self.router_view.update_route(route))
        
        sidebar = self.create_sidebar()
        
        super().__init__(
            children=[
                Row(
                    children=[
                        sidebar,
                        Expanded(child=self.router_view)
                    ]
                )
            ]
        )
    
    def create_sidebar(self):
        return Column(
            children=[
                Button(text="首页", on_click=lambda e=None: self.router.push('/home')),
                Button(text="关于", on_click=lambda e=None: self.router.push('/about')),
            ],
            spacing=10,
            padding=20
        )
```

### 生命周期管理

```python
class PageWithLifecycle(Column):
    def on_mount(self):
        """页面挂载时执行"""
        print("页面已加载")
        self.load_data()
    
    def on_unmount(self):
        """页面卸载时执行"""
        print("页面即将卸载")
        self.cleanup()
    
    def load_data(self):
        # 加载数据逻辑
        pass
    
    def cleanup(self):
        # 清理资源逻辑
        pass
```

---


## 嵌套路由

支持类似 Vue Router 的嵌套路由：父路由组件内部放置嵌套 `RouterView`，子路由由框架自动按深度渲染。

### 架构关系

```
Router                    组件树
┌─────────────────┐       Window
│ _routes          │        └─ RouterView (depth=0, 显式传入 router)
│ _matched_routes  │            └─ 动态渲染: HomePage / UserPage / ...
│ _current_route   │                └─ RouterView (depth=1, 自动继承 router)
│ _history         │                    └─ 动态渲染: ProfilePage / SettingsPage
│ _on_navigate     │
└─────────────────┘
```

每个 RouterView 通过嵌套深度（向上遍历父组件链中经过的 RouterView 数量）对应 `matched_routes` 数组中的一项。

### 配置子路由

```python
from tiny_gui.core import Router, RouteConfig
from tiny_gui.ui import RouterView

router = Router()

router.add_route('/', HomePage)
router.add_route('/user/:id', UserPage, children=[
    ('profile', UserProfilePage),
    ('settings', UserSettingsPage),
])
```

子路由路径是**相对的**（不以 `/` 开头），完整路径自动拼接为 `/user/:id/profile`。

### 父页面中放置嵌套 RouterView

```python
class UserPage(Column):
    def __init__(self, id=None, **kwargs):
        self._child_view = RouterView()  # 不需要传 router，自动继承

        super().__init__(
            children=[
                Text(text=f"用户 {id}", font_size=24),
                Row(
                    children=[
                        Button(
                            text="Profile",
                            on_click=lambda e=None: self.get_router().push(
                                f'/user/{id}/profile'
                            )
                        ),
                        Button(
                            text="Settings",
                            on_click=lambda e=None: self.get_router().push(
                                f'/user/{id}/settings'
                            )
                        ),
                    ]
                ),
                Divider(),
                self._child_view,  # 嵌套 RouterView, depth=1
            ]
        )
```

### 深度自感知

导航到 `/user/1/profile` 时，路径匹配产生长度为 2 的链：

```
matched_routes[0] = RouteRecord(path='/user/1/profile', params={id:'1'}, config=UserPage)
matched_routes[1] = RouteRecord(path='/user/1/profile', params={},      config=UserProfilePage)
```

各层 RouterView 按深度取对应记录：

| RouterView | 深度 | 取 matched[n] | 渲染组件 |
|---|---|---|---|
| 顶层 RouterView | 0 | matched[0] | UserPage |
| UserPage 内的 RouterView | 1 | matched[1] | UserProfilePage |

### 注意

- 嵌套 RouterView 通过 `layout()` 中的 `_sync_record()` **惰性同步**，不在 `push()` 回调中更新
- 每次 `push()` 创建新的 RouteRecord 对象，因此即使路径相同，页面组件也会重建

---


## 高级用法

### 默认路由

```python
# 启动时导航到默认页面
router.push('/home')

# 或者在RouterView初始化时设置
router_view = RouterView(default_route='/home')
```

### 404 页面

```python
class NotFoundPage(Column):
    def __init__(self, **kwargs):
        super().__init__(
            children=[
                Text(text="404 - 页面未找到", font_size=24, type="error"),
                Button(text="返回首页", on_click=lambda e=None: router.push('/home'))
            ],
            spacing=20,
            padding=40
        )

# 注册通配符路由（需要自定义匹配逻辑）
def match_any_route(path):
    """匹配所有未定义的路由"""
    return NotFoundPage

# 在Router中添加fallback机制
router.set_fallback(match_any_route)
```

### 路由元数据

```python
# 注册带元数据的路由
router.add_route(
    '/dashboard',
    DashboardPage,
    meta={
        'title': '仪表盘',
        'icon': 'dashboard',
        'requires_auth': True,
        'permissions': ['admin', 'manager']
    }
)

# 在守卫中使用元数据
def permission_guard(to_route, from_route):
    required_perms = to_route.config.meta.get('permissions', [])
    if required_perms and not user_has_permissions(required_perms):
        router.push('/forbidden')
        return False
    return True
```

### 路由动画

`RouterView(transition=...)` 内置页面过渡，无需重写或手动驱动动画。默认
`"none"`（立即替换）；可选 `"fade"`、`"slide_left"`、`"slide_right"`、
`"slide_up"`、`"slide_down"`，也接受 `RouteTransition` 枚举。字符串大小写及
`-` / `_` 写法不敏感。

```python
from tiny_gui.core import Router
from tiny_gui.ui import RouterView, RouteTransition, Window

router = Router(routes=[
    {'path': '/', 'component': HomePage, 'transition': 'fade'},
    {'path': '/details', 'component': DetailsPage, 'transition': 'slide_left'},
    {'path': '/settings', 'component': SettingsPage},  # None：继承视图设置
], initial='/')

view = RouterView(transition=RouteTransition.SLIDE_LEFT)
window = Window(child=view, router=router)
```

- **含义**：`fade` 同时淡出旧页、淡入新页；`slide_left` 是旧页向左退场、新页
  从右侧进入，其余方向同理。方向指页面的移动方向，不是进入方向。
  `router.back()` 自动反转方向；`push` / `replace` 按声明方向，初始页不播放。
- **配置与运行期切换**：进入路由的 `transition`（声明式字典、`RouteConfig`、
  `add_route(..., transition=...)` 或嵌套子路由）优先于视图设置，显式 `"none"`
  可关闭单条路由的动画。`view.transition = "fade"` 只影响后续切换，不改变正在
  退场的旧页；非法字符串抛出 `ValueError`，非法路由配置记录告警并回退视图设置。
- **时长与降级**：时长来自主题 `duration_base`（默认约 0.2 秒，随主题更新），
  进出场同一时长。系统减少动态 / 动效档位 `reduced` 或 `off`、或时长为 0 时，
  立即替换且不注册动画帧。过渡期间切换档位也会让当前切换落位并收尾。
- **两端同一条曲线、同一相位**：滑动 / 淡入淡出在启动时读取一次主题
  `easing_default`，旧页与新页共用这条曲线和同一个进度。滑动的离开距离与进入
  距离互补，等宽页面在接缝处始终相邻，不因一套快进、一套慢出而重叠或留缝；
  淡出与淡入的透明度和为 1。这对应 Flutter `DualTransitionBuilder` 用同一动画
  协调两端的思路；曲线只在启动时解析，播放中切换主题不会把两端换到两条曲线上。
  当前 `set_opacity` 按画刷透明度绘制，不等同于 Qt `QGraphicsOpacityEffect` /
  `Opacity` 这样的整组离屏合成；页面内嵌套的半透明效果不会因路由过渡而合并成
  单次合成。
- **交互与生命周期**：退场旧页仍绘制但不可点击、悬停、聚焦或接收键盘输入；
  新页的滑动热区跟随其可视绘制位置。若导航前焦点在旧页，焦点转到新页首个
  可聚焦组件。页面名下的浮层先撤下，旧页在退场结束后才真正卸载。再次导航会先
  收尾仍在退场的旧页，再从静止的当前页开始新过渡。
- **只重绘，不重排**：逐帧仅修改绘制期透明度和位移，并请求重绘；滑动裁剪在
  `RouterView` 过渡开始时的矩形内，完全在裁剪区外的页面不进入绘制。脏边界
  只报告裁剪区内的保守覆盖，不把画外位移算进每帧脏区。需要运行中交互或自定义
  页面内容时，直接在路由页组件内实现即可，不需要在子类里手动叠加动画。

嵌套路由仅切换子页时，外层页面实例保持不变，内层 `RouterView` 按自己的过渡
设置独立播放；父路由整页替换则卸载整棵旧子树。两处通常都设置 `transition`。

可运行示例见 [路由过渡演示](../examples/core/demo_router_transition.py)。

```python
# 手动绑定 Router 而非交给 Window(router=...) 时，写法仍然有效：
router_view = RouterView()
router_view.transition = "slide_up"
router.on_navigate(router_view.update_route)
router.push("/")
```

---


## 内部原理

### 路径匹配：逐段消费

以 `router.push('/user/42/profile')` 为例：

```
输入路径:  '/user/42/profile'
拆分为段:  ['user', '42', 'profile']

_match_segments(['user','42','profile'], 顶层路由列表):
  ├─ 尝试 '/'         → 匹配 0 段, remaining=['user','42','profile'], 无 children → continue 跳过
  ├─ 尝试 '/user/:id' → 匹配 2 段 ('user' 字面量匹配, ':id' 捕获 '42')
  │   remaining = ['profile']
  │   有 remaining 且有 children → 递归:
  │   └─ _match_segments(['profile'], children[profile, settings])
  │       └─ 'profile' 匹配 'profile' → 0 段剩余 → 返回 [ProfileRecord]
  │
  └─ 返回 [UserRecord(id='42'), ProfileRecord]  ← 完整匹配链
```

关键规则：
- 路径按 `/` 拆分为段，**逐段消费**，不是全路径精确匹配
- 匹配到路由后若有剩余段，必须递归匹配子路由，否则 `continue` 跳过该路由
- 通配路由 `/:catchall` 必须在最后注册

### 双层触发机制

路由切换时，顶层 RouterView 和嵌套 RouterView 的更新时机不同：

```
push('/user/1/profile')
  └─ on_navigate(profileRecord)
      └─ 顶层 RouterView.update_route()
          ├─ _sync_record() → 重建 UserPage（立刻）
          └─ request_layout() → WM_PAINT
              └─ layout:
                  ├─ 顶层 RouterView.layout(constraints)
                  │   └─ UserPage.layout(constraints)
                  │       └─ Column 布局子组件:
                  │           └─ 嵌套 RouterView.layout(constraints)
                  │               └─ _sync_record() → 创建 UserProfilePage（惰性）
                  └─ render:
                      递归渲染整棵树
```

**顶层 RouterView**：由 `push()` 回调主动驱动，立即重建组件。  
**嵌套 RouterView**：在下一次 `layout()` 时惰性同步。这样设计的原因：

1. 顶层重建父页面时，会创建**新的嵌套 RouterView 实例**
2. 旧的嵌套 RouterView 随父页面一起被卸载
3. 新实例在 layout 时自动找到对应深度的匹配记录

### 路由切换时的组件生命周期

```
push('/new-path')
  ├─ before_leave(旧路由, 新路由)
  ├─ before_enter(新路由各级)
  ├─ 顶层 RouterView._rebuild_component_internal()
  │   ├─ 在 RouterView context 作用域内创建新 PageComponent（_run_builder）
  │   │   └─ 新页面中嵌套 RouterView 被创建
  │   ├─ 旧 PageComponent.remove_child() → unmount()
  │   │   └─ 递归 on_unmount()（旧嵌套 RouterView 销毁）
  │   └─ add_child(新 PageComponent)（挂载 / 布局 / 命中同源）
  ├─ request_layout()
  └─ WM_PAINT:
      └─ layout() → 嵌套 RouterView.layout()
          └─ _sync_record() → 创建子页面组件
```

### RouterView 如何获取 Router

`Component.get_router()` 沿父组件链向上查找 `RouterView`，类似 Vue 的 `inject` 机制。顶层 `RouterView` 显式持有 `router` 引用，嵌套 `RouterView` 通过 `get_router()` 自动继承：

```python
# 任何 RouterView 后代的组件都可以调用
router = self.get_router()

# RouterView 内部实现
def get_router(self):
    if self._router is not None:
        return self._router       # 顶层：显式设置
    node = self.parent
    while node:
        if isinstance(node, RouterView):
            return node.get_router()  # 嵌套：向上查找
        node = node.parent
    return None
```


## 最佳实践

### 1. 使用命名路由

```python
# ❌ 不好：硬编码路径
router.push('/user/123/profile')

# ✅ 好：使用命名路由
router.push_by_name('user_profile', params={'id': '123'})
```

### 2. 集中管理路由配置

```python
# routes.py
from tiny_gui.core import Router

def create_router():
    router = Router()
    
    # 公共路由
    router.add_route('/home', HomePage, name='home')
    router.add_route('/about', AboutPage, name='about')
    router.add_route('/login', LoginPage, name='login')
    
    # 需要认证的路由
    router.add_route(
        '/dashboard', 
        DashboardPage, 
        name='dashboard',
        before_enter=auth_guard
    )
    router.add_route(
        '/user/:id', 
        UserProfilePage, 
        name='user_profile',
        before_enter=auth_guard
    )
    
    return router
```

### 3. 路由守卫复用

```python
# guards.py
def auth_guard(to_route, from_route):
    """认证守卫"""
    if to_route.config.meta.get('requires_auth'):
        if not is_authenticated():
            router.replace('/login')
            return False
    return True

def role_guard(roles):
    """角色守卫工厂"""
    def guard(to_route, from_route):
        if not user_has_role(roles):
            router.replace('/forbidden')
            return False
        return True
    return guard

# 使用
router.add_route(
    '/admin',
    AdminPage,
    before_enter=role_guard(['admin'])
)
```

### 4. 错误处理

```python
try:
    success = router.push('/some-page')
    if not success:
        print("导航失败，可能是守卫阻止")
except Exception as e:
    print(f"路由错误: {e}")
    router.push('/error')
```

### 5. 性能优化

```python
# 懒加载组件
def lazy_load_dashboard():
    from .pages import DashboardPage  # 延迟导入
    return DashboardPage

router.add_route('/dashboard', lazy_load_dashboard)
```

---

## 常见问题

### Q: 如何在组件中获取当前路由信息？

A: 通过注入的router实例获取：

```python
class MyPage(Column):
    def __init__(self, **kwargs):
        router = self.get_router()
        current_route = router.get_current_route()
        params = current_route.params
        query = current_route.query
```

### Q: 如何阻止用户返回到某个页面？

A: 使用replace而不是push：

```python
# 登录后替换登录页，无法返回
router.replace('/dashboard')
```

### Q: 如何实现路由过渡动画？

A: 直接给 `RouterView` 设置 `transition="fade"` 或 `"slide_left"` 等，无需继承；
可用路由级 `transition` 覆盖。返回导航自动反向，受系统减少动态设置约束。详见
[路由动画](#路由动画)。

### Q: 路由参数类型是什么？

A: 所有参数都是字符串类型，需要手动转换：

```python
user_id = int(route.params.get('id', '0'))
page = int(route.query.get('page', '1'))
```

### Q: 如何处理异步路由守卫？

A: 当前版本不支持异步守卫，可以在守卫中触发异步操作并立即返回True，在操作完成后手动导航：

```python
def async_auth_guard(to_route, from_route):
    # 立即返回，异步验证
    verify_token_async(lambda is_valid: 
        router.push('/dashboard') if is_valid else router.push('/login')
    )
    return False  # 暂时阻止，等待异步结果
```

---


## 注意事项与常见陷阱

### 1. RouterView 必须挂载到组件树

嵌套 RouterView 必须作为**已挂载页面的子组件**出现在组件树中，才能计算正确的深度。

```python
# ❌ 错误：RouterView 创建了但没有添加到 children
class MyPage(Column):
    def __init__(self):
        self.nested_view = RouterView()  # 创建了但不在 children 中
        super().__init__(children=[...])

# ✅ 正确：RouterView 作为子组件传入
class MyPage(Column):
    def __init__(self):
        self.nested_view = RouterView()
        super().__init__(children=[..., self.nested_view])
```

### 2. 路由记录基于内容比较

每次 `push()` 都创建**新的 `RouteRecord` 对象**，即使路径相同。RouterView 通过内容比较（路径、参数、查询、组件类）判断路由是否变化：

```python
if self._is_same_route(self.current_route, record):  # 内容比较
    return  # 路由未变化，跳过重建
```

因此，导航到相同路径且参数相同时，页面组件**不会**被重建。只有路径、参数、查询或组件类发生变化时才会重建。

### 3. 构造函数必须兼容无参调用

RouterView 创建组件时，先尝试注入参数，失败后回退到无参构造。确保构造函数参数都有默认值：

```python
# ✅ 推荐写法
class MyPage(Column):
    def __init__(self, id=None, **kwargs):  # id 有默认值
        super().__init__(...)

# ⚠ 风险写法
class MyPage(Column):
    def __init__(self, id, **kwargs):  # id 无默认值，回退时 TypeError
        super().__init__(...)
```

### 4. 通配路由必须放最后

路由按注册顺序遍历匹配，通配路由必须在最后：

```python
router.add_route('/', HomePage)
router.add_route('/user/:id', UserPage)
router.add_route('/:catchall', NotFoundPage)  # ← 必须在最后
```

### 5. `Container` 背景色参数名是 `color`

```python
from tiny_gui.theme import theme_manager

# ❌ 错误
Container(bg_color=theme_manager.current_theme.bg_layout)

# ✅ 正确
Container(color=theme_manager.current_theme.bg_layout)
```

### 6. 主题 token 没有 `surface` 属性

```python
from tiny_gui.theme import theme_manager

# ❌ 不存在
theme_manager.current_theme.surface

# ✅ 可用替代（token 均为 Color 实例）
theme_manager.current_theme.bg_layout     # 页面背景
theme_manager.current_theme.bg_container  # 容器背景
theme_manager.current_theme.bg_elevated   # 浮层背景
```

### 7. 推荐用 `get_router()` 代替注入

旧示例中常通过构造函数参数传入 `router`，推荐改用 `self.get_router()` 按需获取，降低耦合：

```python
# ❌ 旧方式：构造函数注入
class MyPage(Column):
    def __init__(self, router=None, **kwargs):
        self.router = router

# ✅ 推荐：按需获取
class MyPage(Column):
    def on_button_click(self):
        router = self.get_router()
        if router:
            router.push('/next')
```

### 8. 导航失败无异常

`router.push()` 在守卫拦截或无匹配路由时返回 `False`，**不会抛出异常**。如果需要在导航失败时做处理，检查返回值：

```python
if not router.push('/protected'):
    print("导航被拦截")
    router.push('/login')
```


## API 参考

### Router 类

```python
class Router:
    # 注册路由
    def add_route(path, component, name="", meta=None, 
                  before_enter=None, before_leave=None)
    
    # 导航方法
    def push(path, query=None) -> bool
    def replace(path, query=None) -> bool
    def back() -> bool
    def push_by_name(name, params=None, query=None) -> bool
    
    # 查询方法
    def get_current_route() -> Optional[RouteRecord]
    def get_current_component() -> Optional[Any]
    def can_go_back() -> bool
    
    # 回调
    def on_navigate(callback)
    
    # 其他
    def clear_history()
```

### RouteRecord 类

```python
@dataclass
class RouteRecord:
    path: str                      # 实际路径
    params: Dict[str, str]         # 路由参数
    query: Dict[str, str]          # 查询参数
    config: Optional[RouteConfig]  # 路由配置
```

### RouteConfig 类

```python
@dataclass
class RouteConfig:
    path: str                      # 路由路径
    component: Any                 # 组件
    name: str                      # 路由名称
    meta: Dict[str, Any]           # 元数据
    before_enter: Optional[Callable]  # 进入前守卫
    before_leave: Optional[Callable]  # 离开前守卫
```

---

## 总结

Tiny GUI 的路由系统提供了：

✅ **基础路由** - 简单直观的路径映射  
✅ **参数化路由** - 支持动态参数 `/user/:id`  
✅ **查询参数** - URL查询字符串支持  
✅ **命名路由** - 更安全易用的导航方式  
✅ **路由守卫** - 权限控制和数据验证  
✅ **历史记录** - push/back/replace导航  
✅ **灵活集成** - RouterView组件轻松嵌入  

开始构建多页面应用吧！🚀

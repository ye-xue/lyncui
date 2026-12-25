# 路由系统速查表

## 📋 快速参考

### 基础路由

```python
from lyncui.core import Router
from lyncui.ui import RouterView

# 创建路由器
router = Router()

# 注册路由
router.add_route('/', HomePage)
router.add_route('/about', AboutPage)
router.add_route('/user/:id', UserProfilePage)

# 导航
router.push('/user/123')
router.back()
router.replace('/login')
```

### 路由参数

| 语法 | 示例 | 说明 |
|------|------|------|
| `:param` | `/user/:id` | 必填参数 |
| `?query` | `/search?q=term` | 查询参数 |
| `/:param?` | `/user/:id?` | 可选参数（暂不支持） |

### 路由守卫

```python
def before_enter(route_record, from_route):
    """进入前守卫"""
    print(f"准备进入: {route_record.path}")
    return True  # 返回True允许进入

def before_leave(from_route, to_route):
    """离开前守卫"""
    print(f"准备离开: {from_route.path}")
    return True  # 返回True允许离开

# 注册守卫
router.add_route(
    '/protected',
    ProtectedPage,
    before_enter=before_enter,
    before_leave=before_leave
)
```

---

## 🧩 API 参考

### Router 类

#### 构造函数
```python
router = Router()
```

#### 路由注册
```python
# 基础注册
router.add_route(path, component, name="", meta=None)

# 带守卫的注册
router.add_route(
    path='/profile',
    component=ProfilePage,
    name='profile',
    meta={'auth_required': True},
    before_enter=guard_func,
    before_leave=guard_func
)
```

#### 导航方法
```python
# 推送新路由
router.push('/path')
router.push('/path?query=value')

# 带参数推送
router.push('/user/123', query={'tab': 'settings'})

# 返回上一页
router.back()

# 替换当前路由
router.replace('/path')

# 命名路由（暂不支持）
router.push_by_name('route_name', params={})
```

#### 状态查询
```python
# 获取当前路由
current_route = router.get_current_route()

# 获取当前组件
current_component = router.get_current_component()

# 清空历史
router.clear_history()
```

### RouteConfig 类

```python
from lyncui.core import RouteConfig

config = RouteConfig(
    path='/user/:id',
    component=UserPage,
    name='user-profile',
    meta={'requires_auth': True},
    before_enter=enter_guard,
    before_leave=leave_guard
)
```

### RouteRecord 类

```python
from lyncui.core import RouteRecord

record = RouteRecord(
    path='/user/123',
    params={'id': '123'},
    query={'tab': 'settings'},
    config=route_config
)

# 访问属性
print(record.path)      # '/user/123'
print(record.params)    # {'id': '123'}
print(record.query)     # {'tab': 'settings'}
print(record.config)    # RouteConfig对象
```

### RouterView 组件

```python
from lyncui.ui import RouterView

# 创建路由视图（无需传 router，自动从 Window 获取）
router_view = RouterView()

# 与路由联动
def on_navigate(route_record):
    router_view.update_route(route_record)

router.on_navigate(on_navigate)
```

---

## 🛠️ 常用模式

### 1. 基础页面导航

```python
from lyncui.ui import Window, Column, Text, Button
from lyncui.core import Router, RouterView

class HomePage(Column):
    def __init__(self):
        super().__init__(children=[
            Text(text="首页"),
            Button(text="去用户页", on_click=lambda e=None: router.push('/user'))
        ])

class UserPage(Column):
    def __init__(self):
        super().__init__(children=[
            Text(text="用户页"),
            Button(text="回首页", on_click=lambda e=None: router.push('/'))
        ])

# 路由设置
router = Router()
router.add_route('/', HomePage)
router.add_route('/user', UserPage)

# UI设置
router_view = RouterView()
router.on_navigate(lambda r: router_view.update_route(r))

window = Window(
    title="路由示例",
    child=router_view,
    router=router
)
```

### 2. 参数化路由

```python
class UserProfilePage(Column):
    def __init__(self, user_id, **kwargs):
        super().__init__()
        self.user_id = user_id
        self.children = [
            Text(text=f"用户ID: {user_id}"),
            Button(text="返回", on_click=lambda e=None: self.get_router().back())
        ]

# 注册带参数的路由
router.add_route('/user/:user_id', UserProfilePage)

# 导航到参数化路由
router.push('/user/123')
```

### 3. 路由守卫

```python
def auth_guard(route_record, from_route):
    # 检查是否已登录
    if not is_authenticated():
        print("未登录，跳转到登录页")
        router.replace('/login')
        return False
    return True

def unsaved_guard(from_route, to_route):
    # 检查是否有未保存的数据
    if has_unsaved_data():
        confirmed = confirm_dialog("有未保存的数据，确定离开吗？")
        return confirmed
    return True

# 保护路由
router.add_route('/dashboard', DashboardPage, before_enter=auth_guard)
router.add_route('/editor', EditorPage, before_leave=unsaved_guard)
```

### 4. 嵌套路由（高级）

```python
# 父路由组件
class AppLayout(Column):
    def __init__(self, **kwargs):
        self.header = Text(text="应用头部")
        self.router_view = RouterView()
        
        self.children = [self.header, self.router_view]

# 创建嵌套路由器
app_router = Router()
app_router.add_route('/app', AppLayout)

# 子路由
child_router = Router()
child_router.add_route('/app/dashboard', DashboardPage)
child_router.add_route('/app/settings', SettingsPage)

# 连接父子路由
app_router.on_navigate(lambda r: child_router.push(r.path))
```

---

## ⚡ 性能技巧

### 1. 路由懒加载

```python
def lazy_load_dashboard():
    """懒加载组件"""
    from .pages import DashboardPage
    return DashboardPage

router.add_route('/dashboard', lazy_load_dashboard)
```

### 2. 组件缓存

```python
class CachedRouterView(RouterView):
    def __init__(self, router):
        super().__init__(router)
        self._cache = {}
    
    def update_route(self, route_record):
        cache_key = route_record.path
        if cache_key in self._cache:
            self.current_component = self._cache[cache_key]
        else:
            super().update_route(route_record)
            self._cache[cache_key] = self.current_component
```

### 3. 路由预加载

```python
# 预加载常用路由
def preload_routes():
    router.preload('/dashboard')
    router.preload('/profile')

# 在应用启动时调用
preload_routes()
```

---

## 🐛 调试技巧

### 1. 路由日志

```python
def log_navigation(route_record):
    print(f"导航: {route_record.path}")
    print(f"参数: {route_record.params}")
    print(f"查询: {route_record.query}")

router.on_navigate(log_navigation)
```

### 2. 错误处理

```python
def safe_navigate(path):
    try:
        router.push(path)
    except Exception as e:
        print(f"导航失败: {e}")
        router.push('/error')
```

### 3. 路由测试

```python
def test_routes():
    routes = ['/', '/about', '/user/123']
    
    for route in routes:
        print(f"测试路由: {route}")
        result = router.push(route)
        assert result, f"路由失败: {route}"
        print("✓ 通过")

test_routes()
```

---

## 🎯 最佳实践

### 1. 路由命名规范
- 使用小写字母和连字符：`/user-profile` ❌ → `/user-profile` ✅
- 避免深层嵌套：`/api/v1/users/123` ❌ → `/user/123` ✅
- 使用名词而非动词：`/create-user` ❌ → `/user/new` ✅

### 2. 参数处理
- 验证路由参数类型
- 提供参数默认值
- 错误参数时跳转到错误页

### 3. 导航模式
- 正常导航：`push()` - 添加历史记录
- 替换导航：`replace()` - 不添加历史记录
- 重定向：`replace()` - 用于认证等场景

### 4. 组件生命周期
- 在路由守卫中处理组件销毁
- 使用缓存避免重复创建组件
- 合理使用虚拟子组件优化性能

---

## 🔧 故障排除

### 常见问题

Q: 路由无法匹配？
A: 检查路径格式，确保参数路由使用 `:param` 格式

Q: 组件未更新？
A: 确保调用了 `router_view.update_route()`

Q: 导航历史混乱？
A: 检查 `before_leave` 守卫是否正确返回布尔值

Q: 参数传递失败？
A: 验证组件构造函数参数名与路由参数名一致
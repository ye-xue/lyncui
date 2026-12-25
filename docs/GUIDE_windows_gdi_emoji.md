# Windows GDI Emoji 文本渲染问题指南

> **问题类型：** 平台特定 Bug | **影响范围：** Windows 平台 (GDI 字体回退) | **状态：** ✅ 已修复

## 问题描述

在 Windows 平台上使用 **GDI API** 进行字体回退检测时，文本的最后一个字符可能会被截断，即使渲染区域有足够的空间。

### 受影响的 API

- **GDI**: `GetGlyphIndicesW`（字形检测用）

### 问题表现

- ✅ 纯中文、英文文本正常显示
- ❌ 包含 Emoji（如 💡）的文本行最后一个字符被截断
- ❌ 文本测量和边框都正确，但渲染时被截断

### 示例

```
"💡 Text 组件直接接收 Memo 对象"
                                     ↑ 最后一个字"象"被截断
```

## 根本原因

### Python Unicode vs Windows UTF-16

**核心问题**：Python 的 `len()` 函数返回的是 **Unicode 字符数**，而 Windows GDI API 期望的是 **UTF-16 代码单元（code unit）数量**。

```python
# Python 3 中
text = "💡 Text"
len(text)  # 返回 6（6个 Unicode 字符）

# 但在 UTF-16 编码中
# 💡 是一个补充平面字符（U+1F4A1），需要 2 个 UTF-16 代码单元（surrogate pair）
# 所以实际应该是 7 个代码单元
```

### 受影响的 API

1. **`DrawTextW`** - 绘制文本
2. **`GetTextExtentPoint32W`** - 测量文本大小

这两个 API 的第三个参数（文本长度）都需要 UTF-16 代码单元数量，而不是 Unicode 字符数。

## 解决方案

### 正确的长度计算

使用 UTF-16 编码来计算字符串长度：

```python
# ❌ 错误：使用 Python 的 len()
user32.DrawTextW(hdc, text, len(text), rect, flags)

# ✅ 正确：使用 UTF-16 代码单元数量
utf16_length = len(text.encode('utf-16-le')) // 2
user32.DrawTextW(hdc, text, utf16_length, rect, flags)
```

### 代码实现

#### 字体回退模块 (`font_fallback.py`)

在 [`font_fallback.py`](../src/lyncui/platform/windows/font_fallback.py) 中修改关键方法：

##### 1. `draw_text` 方法

```python
def draw_text(self, text: str, rect: Rect, font: Font, color: Color):
    # ... 字体和颜色设置 ...
    
    # ✅ 关键修复：GdipDrawString 需要 UTF-16 代码单元的数量
    # Python 的 len() 返回 Unicode 字符数，但 emoji 在 UTF-16 中占用 2 个代码单元
    utf16_length = len(text.encode('utf-16-le')) // 2
    
    gdiplus.GdipDrawString(
        self.graphics,
        text, utf16_length,  # ✅ 使用 UTF-16 长度
        gdi_font,
        byref(gdi_rect),
        string_format,
        brush
    )
```

##### 2. `measure_text` 方法

```python
def measure_text(self, text: str, font: Font) -> Tuple[float, float]:
    # ... 字体创建 ...
    
    # ✅ 关键修复：GdipMeasureString 也需要 UTF-16 代码单元的数量
    utf16_length = len(text.encode('utf-16-le')) // 2
    
    gdiplus.GdipMeasureString(
        self.graphics,
        text, utf16_length,  # ✅ 使用 UTF-16 长度
        gdi_font,
        byref(layout_rect),
        string_format,
        byref(bounding_box),
        None, None
    )
```

#### GDI 渲染器 (已移除)

> **注意**: GDI 渲染器 (`windows_renderer.py`) 已在项目迁移到纯 GDI+ 架构时移除。
> 以下是历史修复记录，供参考：

```python
def draw_text(self, text: str, rect, font: Font, color: Color):
    # ... 字体和颜色设置 ...
    
    flags = 0x00000000 | 0x00000040  # DT_LEFT | DT_WORDBREAK
    
    # ✅ 关键修复：DrawTextW 需要 UTF-16 代码单元的数量
    # Python 的 len() 返回 Unicode 字符数，但 emoji 在 UTF-16 中占用 2 个代码单元
    utf16_length = len(text.encode('utf-16-le')) // 2
    
    user32.DrawTextW(ctypes.c_void_p(self.hdc), text, utf16_length, win_rect, flags)
```

#### 2. `measure_text` 方法

```python
def measure_text(self, text: str, font: Font) -> Tuple[float, float]:
    # ... 字体创建 ...
    
    size = SIZE()
    
    # ✅ 关键修复：GetTextExtentPoint32W 也需要 UTF-16 代码单元的数量
    utf16_length = len(text.encode('utf-16-le')) // 2
    
    # 获取文本尺寸（物理像素）
    gdi32.GetTextExtentPoint32W(
        ctypes.c_void_p(self.hdc),
        text,
        utf16_length,  # ✅ 使用 UTF-16 长度
        ctypes.byref(size)
    )
    
    # ... 返回测量结果 ...
```

## 技术细节

### UTF-16 编码说明

Unicode 字符根据码点范围分为：

1. **基本多语言平面（BMP）**：U+0000 - U+FFFF
   - 大部分常用字符
   - 在 UTF-16 中占用 **1 个代码单元**

2. **补充平面**：U+10000 - U+10FFFF
   - Emoji、罕见汉字、特殊符号等
   - 在 UTF-16 中占用 **2 个代码单元**（surrogate pair）

### Emoji 示例

```python
# 💡 (U+1F4A1) 的 UTF-16 编码
text = "💡"
len(text)                    # 1（Unicode 字符数）
len(text.encode('utf-16-le'))  # 4（字节数）
len(text.encode('utf-16-le')) // 2  # 2（UTF-16 代码单元数）
```

### Python 编码说明

- `'utf-16-le'`：UTF-16 Little Endian，不包含 BOM
- 除以 2：因为每个 UTF-16 代码单元是 2 字节

## 相关修复

### 1. 移除 DT_END_ELLIPSIS 标志

`DT_END_ELLIPSIS` 标志会导致文本在接近边界时被截断并显示省略号，对 emoji 有误判：

```python
# ❌ 错误：使用 DT_END_ELLIPSIS
flags = 0x00000000 | 0x00000040 | 0x00000080  # DT_LEFT | DT_WORDBREAK | DT_END_ELLIPSIS

# ✅ 正确：移除 DT_END_ELLIPSIS
flags = 0x00000000 | 0x00000040  # DT_LEFT | DT_WORDBREAK
```

### 2. 使用四舍五入的 DPI 缩放

避免浮点数精度损失：

```python
# ❌ 错误：直接截断
return int(value * self.dpi_scale)

# ✅ 正确：四舍五入
return round(value * self.dpi_scale)
```

### 3. 修正 Rect 转换算法

避免分别缩放 left/right 导致的精度损失：

```python
# ❌ 错误：分别缩放 left 和 right
return wintypes.RECT(
    self._scale(rect.left),
    self._scale(rect.top),
    self._scale(rect.right),
    self._scale(rect.bottom)
)

# ✅ 正确：先计算宽高再缩放
scaled_left = self._scale(rect.left)
scaled_top = self._scale(rect.top)
scaled_width = self._scale(rect.width)
scaled_height = self._scale(rect.height)

return wintypes.RECT(
    scaled_left,
    scaled_top,
    scaled_left + scaled_width,
    scaled_top + scaled_height
)
```

## 调试方法

### 启用边框调试

在测试代码中添加环境变量：

```python
import os
os.environ['DEBUG_TEXT_BORDERS'] = '1'
```

这会在每个文本区域绘制红色边框，方便对比文本和渲染区域的大小关系。

### 添加测量日志

在 `text.py` 中添加测量日志：

```python
print(f"[MEASURE] text='{text_str[:30]}...', text_only=({measured_width:.2f}, {measured_height:.2f}), with_padding=({new_width:.2f}, {new_height:.2f})")
```

## 测试用例

仓库中的自动化测试已覆盖 Emoji / 代理对场景：

- `tests/core/test_text_utils.py` — UTF-16 计数、文本簇边界与光标导航（含 Emoji / 组合字符）
- `tests/ui/display/test_text.py`（`TestCursorPosWithEmoji`）— 含 Emoji 文本的光标位置换算

如需可视化对比，可在本地临时创建调试脚本（无需入库），覆盖：

1. **不同长度的中文文本**
2. **混合中英文文本**
3. **纯英文文本**
4. **特殊字符和数字**
5. **包含 Emoji 的文本**（重点测试）
6. **不同字号的文本**

## 参考资源

- [Windows GDI DrawText documentation](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-drawtextw)
- [Unicode Standard - Supplementary Characters](https://www.unicode.org/versions/Unicode15.0.0/ch03.pdf)
- [UTF-16 Encoding](https://en.wikipedia.org/wiki/UTF-16)
- [Surrogate Pair](https://en.wikipedia.org/wiki/UTF-16#Surrogate_pairs)

## 总结

这是一个经典的 **Unicode 代理对（surrogate pair）问题**，在跨平台开发中经常遇到。解决方案的关键是：

1. **理解差异**：Python 的字符计数 vs Windows API 的 UTF-16 代码单元计数
2. **正确转换**：使用 `len(text.encode('utf-16-le')) // 2` 计算 UTF-16 长度
3. **全面应用**：在所有使用文本长度的 GDI API 调用中都要使用 UTF-16 长度

成熟的 Windows GUI 框架（如 Qt、DirectWrite）都正确处理了这个问题。

---

**相关文档：**
- [架构原则 - 平台无关性](../README.md#1-平台无关性-)
- [字体回退模块](../src/lyncui/platform/windows/font_fallback.py)

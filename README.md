# TopSnip

TopSnip 是一个轻量的 Windows 桌面截图工具，支持全局快捷键、矩形框选截图、自动复制到剪贴板，以及截图预览窗口置顶显示。

## 功能

- 全局快捷键：`Ctrl + Alt + A`
- 鼠标拖拽矩形框选截图区域
- `Esc` 取消截图
- 截图后自动复制到 Windows 剪贴板
- 预览窗口可手动再次复制到剪贴板
- 预览窗口支持“置顶”开关
- 支持窗口/任务栏/EXE 图标显示

## 运行环境

- Windows
- Python 3.13+
- Pillow

## 源码运行

```powershell
C:\Users\dev044\python-sdk\python3.13.2\python.exe -m pip install Pillow
C:\Users\dev044\python-sdk\python3.13.2\python.exe screenshot_tool.py
```

## 使用方法

1. 启动 TopSnip。
2. 按 `Ctrl + Alt + A` 开始截图。
3. 按住鼠标左键拖拽选择矩形区域。
4. 松开鼠标完成截图。
5. 截图会自动复制到剪贴板，并弹出预览窗口。
6. 在预览窗口中可切换“置顶”，或点击“复制到剪贴板”重新复制。

## 打包 EXE

```powershell
C:\Users\dev044\python-sdk\python3.13.2\python.exe -m pip install pyinstaller Pillow
C:\Users\dev044\python-sdk\python3.13.2\python.exe -m PyInstaller screenshot_tool.py --noconsole --onefile --clean --optimize=2 --name TopSnip --icon app.ico --add-data "app.ico;." --exclude-module tkinter.test --exclude-module unittest --exclude-module pydoc
```

打包结果：

```text
dist\TopSnip.exe
```

## 测试

```powershell
C:\Users\dev044\python-sdk\python3.13.2\python.exe -m unittest discover -s tests -v
```

## 文件说明

```text
screenshot_tool.py          主程序
app.ico                     应用图标
tests/test_screenshot_tool.py 测试代码
```

## 许可证

MIT

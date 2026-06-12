import ctypes
import ctypes.wintypes
import io
import os
import sys
import threading
import tkinter as tk
from collections.abc import Callable
from dataclasses import dataclass
from tkinter import ttk

from PIL import Image, ImageEnhance, ImageGrab, ImageTk


def normalize_rect(x0: int, y0: int, x1: int, y1: int) -> tuple[int, int, int, int]:
    """将任意两个点规范化为 (left, top, right, bottom) 的矩形坐标。"""
    left = min(x0, x1)
    top = min(y0, y1)
    right = max(x0, x1)
    bottom = max(y0, y1)
    return left, top, right, bottom


def get_virtual_screen_bounds() -> tuple[int, int, int, int]:
    """获取 Windows 虚拟屏幕的边界 (left, top, width, height)，用于多显示器场景。"""
    user32 = ctypes.windll.user32
    left = user32.GetSystemMetrics(76)
    top = user32.GetSystemMetrics(77)
    width = user32.GetSystemMetrics(78)
    height = user32.GetSystemMetrics(79)
    return int(left), int(top), int(width), int(height)


def image_to_dib_bytes(image: Image.Image) -> bytes:
    """将 PIL 图片转换为可写入剪贴板的 CF_DIB 字节（不含 BMP 文件头）。"""
    if image.mode != "RGB":
        image = image.convert("RGB")
    buf = io.BytesIO()
    image.save(buf, format="BMP")
    bmp_bytes = buf.getvalue()
    return bmp_bytes[14:]


def copy_image_to_clipboard(image: Image.Image) -> None:
    """将 PIL 图片复制到 Windows 剪贴板（以 CF_DIB 格式）。"""
    dib_bytes = image_to_dib_bytes(image)
    CF_DIB = 8
    GMEM_MOVEABLE = 0x0002

    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32

    user32.OpenClipboard.argtypes = [ctypes.wintypes.HWND]
    user32.OpenClipboard.restype = ctypes.wintypes.BOOL
    user32.EmptyClipboard.argtypes = []
    user32.EmptyClipboard.restype = ctypes.wintypes.BOOL
    user32.SetClipboardData.argtypes = [ctypes.wintypes.UINT, ctypes.wintypes.HANDLE]
    user32.SetClipboardData.restype = ctypes.wintypes.HANDLE
    user32.CloseClipboard.argtypes = []
    user32.CloseClipboard.restype = ctypes.wintypes.BOOL

    kernel32.GlobalAlloc.argtypes = [ctypes.wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = ctypes.wintypes.HGLOBAL
    kernel32.GlobalLock.argtypes = [ctypes.wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.wintypes.HGLOBAL]
    kernel32.GlobalUnlock.restype = ctypes.wintypes.BOOL
    kernel32.GlobalFree.argtypes = [ctypes.wintypes.HGLOBAL]
    kernel32.GlobalFree.restype = ctypes.wintypes.HGLOBAL

    h_global = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(dib_bytes))
    if not h_global:
        raise OSError("GlobalAlloc failed")

    ptr = kernel32.GlobalLock(h_global)
    if not ptr:
        kernel32.GlobalFree(h_global)
        raise OSError("GlobalLock failed")

    ctypes.memmove(ptr, dib_bytes, len(dib_bytes))
    kernel32.GlobalUnlock(h_global)

    if not user32.OpenClipboard(None):
        kernel32.GlobalFree(h_global)
        raise OSError("OpenClipboard failed")

    try:
        user32.EmptyClipboard()
        if not user32.SetClipboardData(CF_DIB, h_global):
            raise OSError("SetClipboardData failed")
        h_global = None
    finally:
        user32.CloseClipboard()
        if h_global:
            kernel32.GlobalFree(h_global)


def resource_path(relative_path: str) -> str:
    """获取开发环境或 PyInstaller 打包环境中的资源文件路径。"""
    base_path = getattr(sys, "_MEIPASS", os.path.abspath(os.path.dirname(__file__)))
    return os.path.join(base_path, relative_path)


def set_window_icon(window: tk.Tk | tk.Toplevel, ico_path: str) -> None:
    """为窗口设置 .ico 图标（用于任务栏/窗口标题显示）。"""
    try:
        icon_file = resource_path(ico_path)
        if os.path.exists(icon_file):
            window.iconbitmap(icon_file)
    except Exception:
        pass



@dataclass(frozen=True)
class HotkeyConfig:
    """全局快捷键配置。"""

    modifiers: int
    vk: int


class HotkeyListener:
    """使用 RegisterHotKey 监听全局快捷键，并在触发时回调。"""

    def __init__(self, config: HotkeyConfig, on_hotkey: Callable[[], None]) -> None:
        """创建监听器并绑定触发回调。"""
        self._config = config
        self._on_hotkey = on_hotkey
        self._thread = threading.Thread(target=self._message_loop, daemon=True)
        self._registered = threading.Event()
        self._stop_requested = threading.Event()
        self._hotkey_id = 1

    def start(self) -> None:
        """启动后台线程注册并监听快捷键。"""
        self._thread.start()
        self._registered.wait(timeout=3.0)

    def stop(self) -> None:
        """停止监听并注销快捷键。"""
        self._stop_requested.set()
        user32 = ctypes.windll.user32
        if self._thread.ident is not None:
            user32.PostThreadMessageW(self._thread.ident, 0x0012, 0, 0)

    def _message_loop(self) -> None:
        """Windows 消息循环：注册快捷键并处理 WM_HOTKEY。"""
        user32 = ctypes.windll.user32
        if not user32.RegisterHotKey(None, self._hotkey_id, self._config.modifiers, self._config.vk):
            self._registered.set()
            return

        self._registered.set()

        msg = ctypes.wintypes.MSG()
        while not self._stop_requested.is_set():
            result = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if result == 0:
                break
            if result == -1:
                break
            if msg.message == 0x0312 and msg.wParam == self._hotkey_id:
                try:
                    self._on_hotkey()
                except Exception:
                    pass
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

        user32.UnregisterHotKey(None, self._hotkey_id)


class SnipOverlay:
    """全屏遮罩层：支持矩形画框选区并返回截图。"""

    def __init__(self, root: tk.Tk, on_captured: Callable[[Image.Image], None]) -> None:
        """创建遮罩层控制器。"""
        self._root = root
        self._on_captured = on_captured
        self._overlay: tk.Toplevel | None = None
        self._canvas: tk.Canvas | None = None
        self._canvas_image_id: int | None = None
        self._rect_id: int | None = None
        self._start_x: int | None = None
        self._start_y: int | None = None
        self._virtual_left = 0
        self._virtual_top = 0
        self._bg_photo: ImageTk.PhotoImage | None = None
        self._src_image: Image.Image | None = None

    def open(self) -> None:
        """打开遮罩层并进入选区状态。"""
        if self._overlay is not None:
            return

        virtual_left, virtual_top, virtual_w, virtual_h = get_virtual_screen_bounds()
        self._virtual_left = virtual_left
        self._virtual_top = virtual_top

        src = ImageGrab.grab(all_screens=True)
        self._src_image = src
        dim = ImageEnhance.Brightness(src).enhance(0.65)
        self._bg_photo = ImageTk.PhotoImage(dim)

        overlay = tk.Toplevel(self._root)
        self._overlay = overlay
        overlay.withdraw()
        overlay.overrideredirect(True)
        overlay.attributes("-topmost", True)
        overlay.configure(cursor="crosshair")
        overlay.geometry(f"{virtual_w}x{virtual_h}+{virtual_left}+{virtual_top}")

        canvas = tk.Canvas(overlay, width=virtual_w, height=virtual_h, highlightthickness=0, bd=0)
        self._canvas = canvas
        canvas.pack(fill="both", expand=True)

        self._canvas_image_id = canvas.create_image(0, 0, anchor="nw", image=self._bg_photo)

        canvas.bind("<ButtonPress-1>", self._on_press)
        canvas.bind("<B1-Motion>", self._on_drag)
        canvas.bind("<ButtonRelease-1>", self._on_release)
        overlay.bind("<Escape>", self._cancel)

        overlay.deiconify()
        overlay.lift()
        overlay.focus_force()

    def _cancel(self, _event: tk.Event | None = None) -> None:
        """取消截图并关闭遮罩层。"""
        self._close()

    def _on_press(self, event: tk.Event) -> None:
        """处理鼠标按下：记录起点并准备绘制矩形。"""
        if self._canvas is None:
            return
        self._start_x = int(event.x)
        self._start_y = int(event.y)
        if self._rect_id is not None:
            self._canvas.delete(self._rect_id)
            self._rect_id = None
        self._rect_id = self._canvas.create_rectangle(
            self._start_x,
            self._start_y,
            self._start_x,
            self._start_y,
            outline="#ff3b30",
            width=2,
        )

    def _on_drag(self, event: tk.Event) -> None:
        """处理鼠标拖动：更新矩形画框。"""
        if self._canvas is None or self._rect_id is None or self._start_x is None or self._start_y is None:
            return
        self._canvas.coords(self._rect_id, self._start_x, self._start_y, int(event.x), int(event.y))

    def _on_release(self, event: tk.Event) -> None:
        """处理鼠标松开：裁剪选区并回调截图。"""
        if self._src_image is None or self._start_x is None or self._start_y is None:
            self._close()
            return

        left, top, right, bottom = normalize_rect(self._start_x, self._start_y, int(event.x), int(event.y))
        if right - left < 2 or bottom - top < 2:
            self._close()
            return

        crop = self._src_image.crop((left, top, right, bottom))
        self._close()
        self._on_captured(crop)

    def _close(self) -> None:
        """关闭遮罩层并释放相关资源。"""
        if self._overlay is None:
            return
        try:
            self._overlay.destroy()
        finally:
            self._overlay = None
            self._canvas = None
            self._canvas_image_id = None
            self._rect_id = None
            self._start_x = None
            self._start_y = None
            self._bg_photo = None
            self._src_image = None


class PreviewWindow:
    """截图预览窗口：支持“置顶”选项显示在最顶层。"""

    def __init__(self, root: tk.Tk) -> None:
        """创建预览窗口管理器。"""
        self._root = root
        self._win: tk.Toplevel | None = None
        self._photo: ImageTk.PhotoImage | None = None
        self._image: Image.Image | None = None
        self._topmost_var = tk.BooleanVar(value=True)
        self._status_var = tk.StringVar(value="")

    def show(self, image: Image.Image) -> None:
        """展示截图并提供置顶/复制到剪贴板开关。"""
        if self._win is not None:
            try:
                self._win.destroy()
            except Exception:
                pass
            self._win = None

        win = tk.Toplevel(self._root)
        self._win = win
        self._image = image
        win.title("TopSnip 预览")
        win.attributes("-topmost", True)
        set_window_icon(win, "app.ico")

        max_w = int(self._root.winfo_screenwidth() * 0.7)
        max_h = int(self._root.winfo_screenheight() * 0.7)
        display = self._fit_image(image, max_w=max_w, max_h=max_h)
        self._photo = ImageTk.PhotoImage(display)

        frame = ttk.Frame(win, padding=8)
        frame.grid(row=0, column=0, sticky="nsew")
        win.rowconfigure(0, weight=1)
        win.columnconfigure(0, weight=1)

        image_label = ttk.Label(frame, image=self._photo)
        image_label.grid(row=0, column=0, sticky="nsew")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)

        controls = ttk.Frame(frame)
        controls.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        controls.columnconfigure(0, weight=1)

        topmost_cb = ttk.Checkbutton(
            controls,
            text="置顶",
            variable=self._topmost_var,
            command=self._apply_topmost,
        )
        topmost_cb.grid(row=0, column=0, sticky="w")

        copy_btn = ttk.Button(controls, text="复制到剪贴板", command=self.copy_to_clipboard)
        copy_btn.grid(row=0, column=1, sticky="w", padx=(10, 0))

        status_label = ttk.Label(controls, textvariable=self._status_var)
        status_label.grid(row=0, column=2, sticky="w", padx=(10, 0))

        self._topmost_var.set(True)
        self._apply_topmost()
        self.copy_to_clipboard()
        win.lift()
        win.focus_force()

    def copy_to_clipboard(self) -> None:
        """将当前预览图片复制到剪贴板，并更新状态提示。"""
        if self._image is None:
            return
        try:
            copy_image_to_clipboard(self._image)
            self._status_var.set("已复制")
        except Exception:
            self._status_var.set("复制失败")

    def _apply_topmost(self) -> None:
        """应用置顶开关到预览窗口。"""
        if self._win is None:
            return
        self._win.attributes("-topmost", bool(self._topmost_var.get()))

    def _fit_image(self, image: Image.Image, max_w: int, max_h: int) -> Image.Image:
        """按最大宽高等比缩放截图用于预览显示。"""
        w, h = image.size
        scale = min(max_w / max(w, 1), max_h / max(h, 1), 1.0)
        if scale >= 1.0:
            return image
        new_w = max(int(w * scale), 1)
        new_h = max(int(h * scale), 1)
        return image.resize((new_w, new_h), Image.Resampling.LANCZOS)


class ScreenshotApp:
    """TopSnip 主程序：注册快捷键，打开矩形截图，并支持截图置顶预览。"""

    def __init__(self) -> None:
        """初始化 UI、快捷键监听与截图流程。"""
        self._root = tk.Tk()
        self._root.title("TopSnip")
        self._root.resizable(False, False)
        set_window_icon(self._root, "app.ico")

        container = ttk.Frame(self._root, padding=12)
        container.grid(row=0, column=0, sticky="nsew")

        tip = ttk.Label(container, text="快捷键：Ctrl + Alt + A\n按下后拖拽鼠标进行矩形截图，Esc 取消。")
        tip.grid(row=0, column=0, sticky="w")

        btn_row = ttk.Frame(container)
        btn_row.grid(row=1, column=0, sticky="ew", pady=(10, 0))

        quit_btn = ttk.Button(btn_row, text="退出", command=self._on_quit)
        quit_btn.grid(row=0, column=0, sticky="w")

        self._preview = PreviewWindow(self._root)
        self._overlay = SnipOverlay(self._root, on_captured=self._on_captured)

        mod_control = 0x0002
        mod_alt = 0x0001
        vk_a = 0x41
        config = HotkeyConfig(modifiers=mod_control | mod_alt, vk=vk_a)
        self._hotkey_listener = HotkeyListener(config=config, on_hotkey=self._on_hotkey_from_thread)

        self._root.protocol("WM_DELETE_WINDOW", self._on_quit)

    def run(self) -> None:
        """运行程序并进入消息循环。"""
        self._hotkey_listener.start()
        self._root.mainloop()

    def _on_quit(self) -> None:
        """退出程序并清理快捷键监听。"""
        try:
            self._hotkey_listener.stop()
        finally:
            self._root.destroy()

    def _on_hotkey_from_thread(self) -> None:
        """从快捷键线程触发截图（切回 Tk 主线程执行）。"""
        try:
            self._root.after(0, self.start_capture)
        except Exception:
            pass

    def start_capture(self) -> None:
        """开始截图：打开矩形画框遮罩层。"""
        self._overlay.open()

    def _on_captured(self, image: Image.Image) -> None:
        """完成截图后展示预览窗口，并提供置顶选项。"""
        self._preview.show(image)


def main() -> None:
    """程序入口。"""
    app = ScreenshotApp()
    app.run()


if __name__ == "__main__":
    main()

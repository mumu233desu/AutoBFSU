import sys
import time
import webbrowser
import customtkinter as ctk
from .theme import (
    COLOR_BG, COLOR_CARD, COLOR_BORDER, COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY,
    COLOR_TEXT_LIGHT, COLOR_TEXT_MUTED, COLOR_ACCENT, COLOR_ACCENT_HOVER,
    COLOR_BLUE, COLOR_RED, COLOR_ORANGE, get_font
)
from .core import gui_queue, get_root_coordinator, run_on_main_thread


# ====================================================================
# Windows Win32 Helpers (64-bit safe ctypes declarations)
# ====================================================================
_IS_WIN = sys.platform.startswith("win")
if _IS_WIN:
    import ctypes
    from ctypes import wintypes

    _user32 = ctypes.windll.user32
    _shcore = ctypes.windll.shcore

    class _POINT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

    class _RECT(ctypes.Structure):
        _fields_ = [
            ("left", ctypes.c_long),
            ("top", ctypes.c_long),
            ("right", ctypes.c_long),
            ("bottom", ctypes.c_long),
        ]

    class _MONITORINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("rcMonitor", _RECT),
            ("rcWork", _RECT),
            ("dwFlags", wintypes.DWORD),
        ]

    _user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    _user32.GetAncestor.restype = wintypes.HWND

    _user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.GetWindowLongW.restype = ctypes.c_long

    _user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
    _user32.SetWindowLongW.restype = ctypes.c_long

    _user32.SetWindowPos.argtypes = [
        wintypes.HWND, wintypes.HWND,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wintypes.UINT
    ]
    _user32.SetWindowPos.restype = wintypes.BOOL

    _user32.SetLayeredWindowAttributes.argtypes = [
        wintypes.HWND, wintypes.COLORREF, wintypes.BYTE, wintypes.DWORD
    ]
    _user32.SetLayeredWindowAttributes.restype = wintypes.BOOL

    _user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    _user32.MonitorFromWindow.restype = wintypes.HMONITOR

    _user32.MonitorFromPoint.argtypes = [_POINT, wintypes.DWORD]
    _user32.MonitorFromPoint.restype = wintypes.HMONITOR

    _user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(_MONITORINFO)]
    _user32.GetMonitorInfoW.restype = wintypes.BOOL

    _shcore.GetDpiForMonitor.argtypes = [
        wintypes.HMONITOR, ctypes.c_int,
        ctypes.POINTER(wintypes.UINT), ctypes.POINTER(wintypes.UINT)
    ]
    _shcore.GetDpiForMonitor.restype = ctypes.c_long

    GWL_STYLE = -16
    GWL_EXSTYLE = -20
    GA_ROOT = 2

    WS_MINIMIZEBOX = 0x00020000
    WS_SYSMENU = 0x00080000

    WS_EX_TOOLWINDOW = 0x00000080
    WS_EX_APPWINDOW = 0x00040000
    WS_EX_LAYERED = 0x00080000
    WS_EX_NOACTIVATE = 0x08000000

    LWA_ALPHA = 0x00000002

    HWND_TOPMOST = wintypes.HWND(-1)
    HWND_NOTOPMOST = wintypes.HWND(-2)
    HWND_BOTTOM = wintypes.HWND(1)

    SWP_NOSIZE = 0x0001
    SWP_NOMOVE = 0x0002
    SWP_NOZORDER = 0x0004
    SWP_NOACTIVATE = 0x0010
    SWP_FRAMECHANGED = 0x0020

    MONITOR_DEFAULTTOPRIMARY = 1
    MONITOR_DEFAULTTONEAREST = 2
    MDT_EFFECTIVE_DPI = 0


def _get_win32_monitor_work_and_dpi(hwnd=None):
    """Return ((work_left, work_top, work_right, work_bottom), dpi_scale) in live physical pixels."""
    if not _IS_WIN:
        return None, None
    try:
        hmonitor = None
        if hwnd:
            hmonitor = _user32.MonitorFromWindow(wintypes.HWND(hwnd), MONITOR_DEFAULTTONEAREST)
        if not hmonitor:
            hmonitor = _user32.MonitorFromPoint(_POINT(0, 0), MONITOR_DEFAULTTOPRIMARY)
        if not hmonitor:
            return None, None

        mi = _MONITORINFO()
        mi.cbSize = ctypes.sizeof(_MONITORINFO)
        if not _user32.GetMonitorInfoW(hmonitor, ctypes.byref(mi)):
            return None, None

        work = (mi.rcWork.left, mi.rcWork.top, mi.rcWork.right, mi.rcWork.bottom)

        x_dpi = wintypes.UINT(96)
        y_dpi = wintypes.UINT(96)
        dpi_scale = None
        if _shcore.GetDpiForMonitor(hmonitor, MDT_EFFECTIVE_DPI, ctypes.byref(x_dpi), ctypes.byref(y_dpi)) == 0:
            if x_dpi.value > 0 and y_dpi.value > 0:
                dpi_scale = (x_dpi.value + y_dpi.value) / 192.0

        return work, dpi_scale
    except Exception as e:
        print(f"[Notifier] Error querying monitor work area/DPI: {e}")
        return None, None


class NotificationPopup(ctk.CTkToplevel):
    # Frameless popup has no native titlebar. Disable CTkToplevel's titlebar color hack
    # (which otherwise withdraws/deiconifies at 5ms/10ms, racing with fade-in and Win32 styles).
    _deactivate_windows_window_header_manipulation = True

    LOGICAL_WIDTH = 500
    LOGICAL_HEIGHT = 390
    MARGIN_R = 24
    MARGIN_B = 20  # Offset above taskbar (using live monitor rcWork)
    FADE_IN_DURATION = 0.18
    FADE_OUT_DURATION = 0.14
    ANIM_INTERVAL_MS = 15

    def __init__(self, master, title: str, publisher: str, date_str: str, url: str, summary: str = "", category: str = "", relevance: int = -1, relevance_summary: str = "", source: str = "数字北外", notice_id: str = None, in_background: bool = False, is_llm: bool = None):
        super().__init__(master)
        # Keep hidden during initial layout, styling, and positioning to prevent flicker/artifacts
        self.withdraw()

        self.notice_id = notice_id
        self.in_background = in_background

        if is_llm is None:
            # Auto-detect: if relevance_summary contains typical rule phrases, or no LLM configured
            if "命中您的关注关键词" in (relevance_summary or "") or "未命中您的关注关键词" in (relevance_summary or ""):
                self.is_llm = False
            elif source in ("BB", "CS", "信科网站签到", "软件更新", "本地调试"):
                self.is_llm = False
            else:
                from ..config import Config
                self.is_llm = bool(Config.LLM_API_KEY and not any(p in Config.LLM_API_KEY.upper() for p in ["YOUR_", "PLACEHOLDER"]))
        else:
            self.is_llm = bool(is_llm)

        # Window settings
        short_title = (title or "").strip()
        if len(short_title) > 22:
            short_title = short_title[:22] + "..."
        self.title(f"{source}通知 - {short_title}" if short_title else f"{source}通知")
        self.resizable(False, False)
        self.overrideredirect(True)  # Remove title bar for a modern look
        self.configure(fg_color=COLOR_BG)

        # Lock logical dimensions so DPI transitions never drift
        self._current_width = self.LOGICAL_WIDTH
        self._current_height = self.LOGICAL_HEIGHT
        self._user_moved = False
        self._closing = False
        self._fade_after_id = None
        self._dpi_watch_after_id = None
        self._last_monitor_state = None
        self._hwnd = None
        self._taskbar_icon = None

        # Initialize dragging state variables
        self._drag_start_x_root = 0
        self._drag_start_y_root = 0

        self.url = url
        self.relevance = relevance
        self.current_alpha = 0.0

        # Build UI while hidden
        self._build_ui(title, publisher, date_str, summary, category, relevance_summary, source)

        # Set recognizable bell icon for taskbar (re-applied after 250ms to override CTk's 200ms default icon timer)
        self._apply_taskbar_icon()
        self.after(250, self._apply_taskbar_icon)

        # Compute initial scaling, size, and bottom-right position from live monitor work area
        self.update_idletasks()
        initial_scaling = self._get_window_scaling()
        if _IS_WIN:
            _, live_dpi = _get_win32_monitor_work_and_dpi(None)
            if live_dpi and abs(live_dpi - initial_scaling) > 0.01:
                initial_scaling = live_dpi
                try:
                    ctk.ScalingTracker.window_dpi_scaling_dict[self] = live_dpi
                    ctk.ScalingTracker.update_scaling_callbacks_for_window(self)
                except Exception:
                    pass

        phys_x, phys_y, phys_w, phys_h = self._apply_window_geometry(initial_scaling, force_anchor=True)

        # Configure taskbar visibility, Z-order, and initial 0-alpha layered state before showing
        if _IS_WIN:
            self._prepare_win32_window(phys_x, phys_y, phys_w, phys_h)
        else:
            self.attributes("-topmost", not self.in_background)
            self.attributes("-alpha", 0.0)
            self.deiconify()
            self.update_idletasks()
            self.update()
            if self.in_background:
                self.lower()

        # Start smooth time-based fade-in after the first frame is fully painted
        self._start_fade_in()

        # Monitor DPI scaling / work-area changes while popup is open
        self._dpi_watch_after_id = self.after(400, self._watch_display_changes)

    def _get_hwnd(self):
        if not _IS_WIN:
            return None
        try:
            wid = self.winfo_id()
            if not wid:
                return None
            hwnd = _user32.GetAncestor(wintypes.HWND(wid), GA_ROOT)
            self._hwnd = hwnd or wid
            return self._hwnd
        except Exception:
            return None

    def _apply_taskbar_icon(self):
        if not self.winfo_exists():
            return
        try:
            from PIL import ImageTk
            from .tray import create_bell_image
            if self._taskbar_icon is None:
                self._taskbar_icon = ImageTk.PhotoImage(create_bell_image(32, 32))
            self.wm_iconphoto(False, self._taskbar_icon)
        except Exception:
            pass

    def _prepare_win32_window(self, phys_x: int, phys_y: int, phys_w: int, phys_h: int):
        """
        Configure Win32 styles so the frameless popup:
        1. Always appears in the Windows taskbar (WS_EX_APPWINDOW, no WS_EX_TOOLWINDOW),
           even in fullscreen-avoidance background mode.
        2. Never steals focus on initial pop (temporarily WS_EX_NOACTIVATE during deiconify),
           then clears WS_EX_NOACTIVATE so clicking the taskbar button brings it to front.
        3. Starts at alpha=0 via WS_EX_LAYERED and fully paints before fade-in begins.
        """
        try:
            hwnd = self._get_hwnd()
            if not hwnd:
                self.deiconify()
                return

            # Allow taskbar click to minimize/restore cleanly
            style = _user32.GetWindowLongW(hwnd, GWL_STYLE)
            _user32.SetWindowLongW(hwnd, GWL_STYLE, style | WS_MINIMIZEBOX | WS_SYSMENU)

            # Force taskbar button + enable layered alpha + prevent focus stealing during initial map
            ex_style = _user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            ex_style = (ex_style & ~WS_EX_TOOLWINDOW) | WS_EX_APPWINDOW | WS_EX_LAYERED | WS_EX_NOACTIVATE
            _user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex_style)
            _user32.SetLayeredWindowAttributes(wintypes.HWND(hwnd), 0, 0, LWA_ALPHA)

            # Map window and paint all widgets completely while still invisible (alpha=0)
            self.deiconify()
            self.update_idletasks()
            self.update()

            # Apply Z-order and exact physical position without activating
            if self.in_background:
                self.attributes("-topmost", False)
                z_target = HWND_BOTTOM
                print("[Notifier] Fullscreen app active: popping notification in background (taskbar visible, non-topmost).")
            else:
                self.attributes("-topmost", True)
                z_target = HWND_TOPMOST

            _user32.SetWindowPos(
                wintypes.HWND(hwnd), z_target,
                phys_x, phys_y, phys_w, phys_h,
                SWP_NOACTIVATE | SWP_FRAMECHANGED
            )

            # Remove WS_EX_NOACTIVATE now that it is safely shown, so user clicks on the
            # taskbar icon or popup window activate and bring it to the foreground normally.
            ex_style_ready = (_user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & ~WS_EX_NOACTIVATE & ~WS_EX_TOOLWINDOW) | WS_EX_APPWINDOW | WS_EX_LAYERED
            _user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex_style_ready)
            _user32.SetWindowPos(
                wintypes.HWND(hwnd), 0, 0, 0, 0, 0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED
            )
        except Exception as e:
            print(f"[Notifier] Error configuring Win32 popup window: {e}")
            self.deiconify()

    def _set_win32_alpha(self, alpha_float: float):
        alpha_clamped = max(0.0, min(1.0, alpha_float))
        self.current_alpha = alpha_clamped
        if _IS_WIN:
            hwnd = self._get_hwnd()
            if hwnd:
                alpha_byte = int(round(alpha_clamped * 255))
                _user32.SetLayeredWindowAttributes(wintypes.HWND(hwnd), 0, alpha_byte, LWA_ALPHA)
                return
        self.attributes("-alpha", alpha_clamped)

    def _enable_layered_style(self, initial_alpha_byte: int):
        if not _IS_WIN:
            return
        hwnd = self._get_hwnd()
        if not hwnd:
            return
        ex_style = _user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        if not (ex_style & WS_EX_LAYERED):
            _user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex_style | WS_EX_LAYERED)
        _user32.SetLayeredWindowAttributes(wintypes.HWND(hwnd), 0, initial_alpha_byte, LWA_ALPHA)

    def _ensure_opaque_style(self):
        """Remove WS_EX_LAYERED once fully opaque to eliminate DWM bleed-through / underlying window artifacts."""
        if not _IS_WIN or self._closing or not self.winfo_exists():
            return
        if self._fade_after_id is not None:
            return
        hwnd = self._get_hwnd()
        if not hwnd:
            return
        try:
            ex_style = _user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            if ex_style & WS_EX_LAYERED:
                new_ex = (ex_style & ~WS_EX_LAYERED & ~WS_EX_TOOLWINDOW) | WS_EX_APPWINDOW
                _user32.SetWindowLongW(hwnd, GWL_EXSTYLE, new_ex)
                _user32.SetWindowPos(
                    wintypes.HWND(hwnd), 0, 0, 0, 0, 0,
                    SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED
                )
        except Exception:
            pass

    def _apply_window_geometry(self, scaling: float, force_anchor: bool = False):
        """Compute and apply exact physical size & position using live monitor work area."""
        scaling = max(0.5, float(scaling or 1.0))
        phys_w = int(round(self.LOGICAL_WIDTH * scaling))
        phys_h = int(round(self.LOGICAL_HEIGHT * scaling))
        margin_r = int(round(self.MARGIN_R * scaling))
        margin_b = int(round(self.MARGIN_B * scaling))

        work = None
        if _IS_WIN:
            hwnd = self._get_hwnd() if not force_anchor else None
            work, _ = _get_win32_monitor_work_and_dpi(hwnd)

        if work:
            work_left, work_top, work_right, work_bottom = work
        else:
            sw = self.winfo_screenwidth()
            sh = self.winfo_screenheight()
            work_left, work_top, work_right, work_bottom = 0, 0, int(round(sw * scaling)), int(round(sh * scaling)) - int(round(48 * scaling))

        if not self._user_moved or force_anchor:
            x_phys = max(work_left, work_right - phys_w - margin_r)
            y_phys = max(work_top, work_bottom - phys_h - margin_b)
        else:
            cur_x = self.winfo_x()
            cur_y = self.winfo_y()
            x_phys = max(work_left, min(cur_x, work_right - phys_w))
            y_phys = max(work_top, min(cur_y, work_bottom - phys_h))

        self._last_monitor_state = (round(scaling, 3), (work_left, work_top, work_right, work_bottom))
        self.wm_geometry(f"{phys_w}x{phys_h}+{x_phys}+{y_phys}")

        if _IS_WIN:
            hwnd = self._get_hwnd()
            if hwnd:
                _user32.SetWindowPos(
                    wintypes.HWND(hwnd), 0,
                    x_phys, y_phys, phys_w, phys_h,
                    SWP_NOZORDER | SWP_NOACTIVATE
                )

        return x_phys, y_phys, phys_w, phys_h

    def block_update_dimensions_event(self):
        self._block_update_dimensions_event = True

    def _update_dimensions_event(self, event=None):
        # Keep logical dimensions locked to LOGICAL_WIDTH x LOGICAL_HEIGHT
        self._current_width = self.LOGICAL_WIDTH
        self._current_height = self.LOGICAL_HEIGHT

    def _set_scaled_min_max(self):
        # Frameless fixed-size popup manages its physical geometry directly
        pass

    def _set_scaling(self, new_widget_scaling, new_window_scaling):
        self._current_width = self.LOGICAL_WIDTH
        self._current_height = self.LOGICAL_HEIGHT
        super()._set_scaling(new_widget_scaling, new_window_scaling)
        self._apply_window_geometry(new_window_scaling)
        # ScalingTracker briefly toggles -alpha on Windows; restore pure opaque style right after
        self.after(50, self._ensure_opaque_style)

    def _watch_display_changes(self):
        if self._closing or not self.winfo_exists():
            return
        try:
            if _IS_WIN:
                hwnd = self._get_hwnd()
                work, live_dpi = _get_win32_monitor_work_and_dpi(hwnd)
                cur_scaling = self._get_window_scaling()
                if live_dpi and abs(live_dpi - cur_scaling) > 0.01:
                    # Proactively trigger CTk scaling update for this window
                    try:
                        ctk.ScalingTracker.window_dpi_scaling_dict[self] = live_dpi
                        ctk.ScalingTracker.update_scaling_callbacks_for_window(self)
                    except Exception:
                        self._set_scaling(live_dpi, live_dpi)
                elif work:
                    state = (round(cur_scaling, 3), work)
                    if state != self._last_monitor_state:
                        self._apply_window_geometry(cur_scaling)
        except Exception:
            pass
        if not self._closing and self.winfo_exists():
            self._dpi_watch_after_id = self.after(400, self._watch_display_changes)

    def destroy(self):
        self._closing = True
        if self._fade_after_id is not None:
            try:
                self.after_cancel(self._fade_after_id)
            except Exception:
                pass
            self._fade_after_id = None
        if self._dpi_watch_after_id is not None:
            try:
                self.after_cancel(self._dpi_watch_after_id)
            except Exception:
                pass
            self._dpi_watch_after_id = None
        super().destroy()

    def _build_ui(self, title: str, publisher: str, date_str: str, summary: str, category: str, relevance_summary: str, source: str):
        # Master frame with border. Uses padx=0, pady=0 to fully cover the Toplevel and remove gap borders
        master_frame = ctk.CTkFrame(self, border_width=1, border_color=COLOR_BORDER, fg_color=COLOR_BG, corner_radius=12)
        master_frame.pack(fill="both", expand=True, padx=0, pady=0)

        # 1. Header Row
        header_frame = ctk.CTkFrame(master_frame, fg_color="transparent")
        header_frame.pack(fill="x", padx=18, pady=(15, 6))

        category_text = f"🏷️ {category}" if category else "📢 学校公告"
        category_label = ctk.CTkLabel(
            header_frame, 
            text=category_text, 
            font=get_font(size=15, weight="bold"),
            text_color=COLOR_BLUE
        )
        category_label.pack(side="left")
        
        # Bind dragging to header and empty spaces
        self._bind_drag(master_frame)
        self._bind_drag(header_frame)
        self._bind_drag(category_label)

        close_btn = ctk.CTkButton(
            header_frame, 
            text="✕", 
            width=24, 
            height=24, 
            fg_color="transparent",
            text_color=COLOR_TEXT_SECONDARY,
            hover_color=COLOR_CARD,
            font=get_font(size=13),
            command=self._fade_out
        )
        close_btn.pack(side="right")

        # 2. Notification Title (Scrollable/Wrap)
        title_label = ctk.CTkLabel(
            master_frame, 
            text=title, 
            font=get_font(size=20, weight="bold"),
            justify="left",
            wraplength=460,
            anchor="w"
        )
        title_label.pack(fill="x", padx=18, pady=(0, 4))

        # 3. Meta Row (Publisher & Date)
        meta_text = f"🏢 {publisher}   •   📅 {date_str}   •   来源: {source}"
        meta_label = ctk.CTkLabel(
            master_frame, 
            text=meta_text, 
            font=get_font(size=14),
            text_color=COLOR_TEXT_SECONDARY,
            anchor="w"
        )
        meta_label.pack(fill="x", padx=18, pady=(0, 12))

        # 4. AI Summary Card (If available)
        if summary:
            # Determine card color and relevance text based on relevance score
            card_border_color = COLOR_BORDER
            relevance_level = "低"
            rel_color = COLOR_TEXT_SECONDARY  # Gray for Low
            
            if self.relevance >= 80:
                card_border_color = COLOR_RED  # High relevance = Red
                relevance_level = "高"
                rel_color = COLOR_RED
            elif self.relevance >= 40:
                card_border_color = COLOR_ORANGE  # Medium relevance = Orange
                relevance_level = "中"
                rel_color = COLOR_ORANGE
            
            summary_card = ctk.CTkFrame(
                master_frame, 
                border_width=1, 
                border_color=card_border_color, 
                fg_color=COLOR_CARD, 
                corner_radius=8
            )
            summary_card.pack(fill="both", expand=True, padx=18, pady=(0, 15))

            if self.is_llm:
                summary_title = "🤖 AI 智能分析" if relevance_summary else "🤖 AI 摘要智能助手"
            else:
                summary_title = "📌 相关度分析" if relevance_summary else "📋 内容摘要"

            if self.relevance >= 0:
                summary_title += f" (🎯 相关度: {relevance_level})"

            summary_title_label = ctk.CTkLabel(
                summary_card, 
                text=summary_title, 
                font=get_font(size=14, weight="bold"),
                text_color=rel_color,
                anchor="w"
            )
            summary_title_label.pack(fill="x", padx=12, pady=(8, 3))

            summary_content = ctk.CTkLabel(
                summary_card, 
                text=f"摘要: {summary}", 
                font=get_font(size=15),
                justify="left",
                wraplength=440,
                text_color=COLOR_TEXT_LIGHT,
                anchor="nw"
            )
            summary_content.pack(fill="x", padx=12, pady=(0, 5))

            if relevance_summary:
                relevance_label = ctk.CTkLabel(
                    summary_card, 
                    text=f"分析: {relevance_summary}", 
                    font=get_font(size=14),
                    justify="left",
                    wraplength=440,
                    text_color=COLOR_TEXT_LIGHT if self.relevance >= 60 else COLOR_TEXT_MUTED,
                    anchor="nw"
                )
                relevance_label.pack(fill="x", padx=12, pady=(0, 8))

        # 5. Bottom Call to Action Button
        btn_frame = ctk.CTkFrame(master_frame, fg_color="transparent")
        btn_frame.pack(fill="x", padx=18, pady=(0, 15), anchor="s")

        self.ignore_btn = ctk.CTkButton(
            btn_frame, 
            text="✕ 忽略此通知", 
            width=130, 
            height=34, 
            font=get_font(size=14),
            fg_color=COLOR_CARD,
            hover_color=COLOR_BORDER,
            text_color=COLOR_TEXT_LIGHT,
            command=self._fade_out
        )
        self.ignore_btn.pack(side="left")

        self.details_btn = ctk.CTkButton(
            btn_frame, 
            text="🌐 查看通知详情", 
            width=160, 
            height=34, 
            font=get_font(size=14, weight="bold"),
            fg_color=COLOR_ACCENT,
            hover_color=COLOR_ACCENT_HOVER,
            text_color="#FFFFFF",
            command=self._open_url
        )
        self.details_btn.pack(side="right")

    def _open_url(self):
        if self.url:
            webbrowser.open(self.url)
        self._fade_out()

    def _cancel_fade_timer(self):
        if self._fade_after_id is not None:
            try:
                self.after_cancel(self._fade_after_id)
            except Exception:
                pass
            self._fade_after_id = None

    def _start_fade_in(self):
        self._cancel_fade_timer()
        self._fade_start_time = time.perf_counter()
        self._step_fade_in()

    def _step_fade_in(self):
        if self._closing or not self.winfo_exists():
            self._fade_after_id = None
            return
        elapsed = time.perf_counter() - self._fade_start_time
        progress = min(1.0, elapsed / self.FADE_IN_DURATION)
        # Cubic ease-out for smooth, responsive appearance
        eased = 1.0 - (1.0 - progress) ** 3
        self._set_win32_alpha(eased)

        if progress < 1.0:
            self._fade_after_id = self.after(self.ANIM_INTERVAL_MS, self._step_fade_in)
        else:
            self._fade_after_id = None
            self._set_win32_alpha(1.0)
            # Strip WS_EX_LAYERED once fully opaque to prevent underlying window bleed-through
            self._ensure_opaque_style()

    def _fade_out(self):
        if self._closing:
            return
        self._closing = True
        self._cancel_fade_timer()

        # Mark as acknowledged when explicitly dismissed by user interaction
        if self.notice_id:
            from ..utils.history import HistoryManager
            try:
                HistoryManager.mark_acknowledged(self.notice_id)
                print(f"[Notifier] Notification {self.notice_id} marked as acknowledged.")
            except Exception as e:
                print(f"[Notifier] Error marking acknowledged for {self.notice_id}: {e}")

        self._fade_out_start_alpha = max(0.05, self.current_alpha if self.current_alpha > 0 else 1.0)
        self._enable_layered_style(int(round(self._fade_out_start_alpha * 255)))
        self._fade_start_time = time.perf_counter()
        self._step_fade_out()

    def _step_fade_out(self):
        if not self.winfo_exists():
            self._fade_after_id = None
            return
        elapsed = time.perf_counter() - self._fade_start_time
        progress = min(1.0, elapsed / self.FADE_OUT_DURATION)
        # Smooth ease-out fade down to 0
        eased = 1.0 - (1.0 - progress) ** 2
        alpha = self._fade_out_start_alpha * (1.0 - eased)
        self._set_win32_alpha(alpha)

        if progress < 1.0:
            self._fade_after_id = self.after(self.ANIM_INTERVAL_MS, self._step_fade_out)
        else:
            self._fade_after_id = None
            self.destroy()

    def _start_move(self, event):
        self._drag_start_x_root = event.x_root
        self._drag_start_y_root = event.y_root

    def _do_move(self, event):
        dx = event.x_root - self._drag_start_x_root
        dy = event.y_root - self._drag_start_y_root
        if dx == 0 and dy == 0:
            return

        self._user_moved = True
        new_x = self.winfo_x() + dx
        new_y = self.winfo_y() + dy

        # Bypass CTk's logical scaling wrapper
        self.wm_geometry(f"+{new_x}+{new_y}")

        self._drag_start_x_root = event.x_root
        self._drag_start_y_root = event.y_root

    def _bind_drag(self, widget):
        widget.bind("<ButtonPress-1>", self._start_move)
        widget.bind("<B1-Motion>", self._do_move)


def show_notification(title: str, publisher: str, date_str: str, url: str, summary: str = "", category: str = "", relevance: int = -1, relevance_summary: str = "", source: str = "数字北外", notice_id: str = None, is_llm: bool = None):
    """Post a notification popup request to the GUI thread-safe queue."""
    import os
    if os.environ.get("AUTO_BFSU_NO_POPUP") == "1":
        print(f"[Notifier] [AUTO_BFSU_NO_POPUP=1] Suppressing GUI popup notification.")
        print(f"  - Source: {source}")
        print(f"  - Title: {title}")
        return

    root_ref = get_root_coordinator()
    if root_ref:
        run_on_main_thread(_spawn_notification_main, title, publisher, date_str, url, summary, category, relevance, relevance_summary, source, None, notice_id, is_llm)
    else:
        print("[Notifier] GUI loop not running, running standalone CTk instance...")
        standalone_root = ctk.CTk()
        standalone_root.withdraw()
        _spawn_notification_main(title, publisher, date_str, url, summary, category, relevance, relevance_summary, source, master=standalone_root, notice_id=notice_id, is_llm=is_llm)
        standalone_root.mainloop()

def _spawn_notification_main(title, publisher, date_str, url, summary, category, relevance, relevance_summary, source="数字北外", master=None, notice_id=None, is_llm=None):
    parent = master if master is not None else get_root_coordinator()
    
    # Check if full-screen application detection is enabled
    in_background = False
    from ..config import Config
    if getattr(Config, 'ENABLE_FULLSCREEN_CHECK', True):
        from ..utils.fullscreen import is_fullscreen_active
        try:
            if is_fullscreen_active():
                in_background = True
                print("[Notifier] Detected full-screen app/game. Notification will pop in background.")
        except Exception as e:
            print(f"[Notifier] Error during fullscreen detection: {e}")

    NotificationPopup(parent, title, publisher, date_str, url, summary, category, relevance, relevance_summary, source, notice_id, in_background=in_background, is_llm=is_llm)

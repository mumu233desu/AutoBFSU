import sys
import ctypes
from ctypes import wintypes

def is_fullscreen_active() -> bool:
    """
    Detects if a full-screen application, DirectX/Direct3D game, or presentation
    is currently active on Windows.
    Returns False on non-Windows platforms or in case of unexpected errors.
    """
    if not sys.platform.startswith("win"):
        return False

    try:
        user32 = ctypes.windll.user32
        shell32 = ctypes.windll.shell32
        kernel32 = ctypes.windll.kernel32

        # Ensure we are inspecting the user's interactive 'default' desktop
        hdesk = None
        need_close_desk = False
        try:
            cur_desk = user32.GetThreadDesktop(kernel32.GetCurrentThreadId())
            desk_name = ctypes.create_unicode_buffer(256)
            if user32.GetUserObjectInformationW(cur_desk, 2, desk_name, 256, None):
                if desk_name.value.lower() != "default":
                    hdesk = user32.OpenDesktopW("default", 0, False, 0x0100)
                    if hdesk:
                        if user32.SetThreadDesktop(hdesk):
                            need_close_desk = True
        except Exception:
            pass

        try:
            # 1. Check Windows Shell Notification State
            # 1 = QUNS_NOT_PRESENT (screensaver, locked)
            # 2 = QUNS_BUSY (fullscreen app, presentation)
            # 3 = QUNS_RUNNING_D3D_FULL_SCREEN (exclusive Direct3D game)
            # 4 = QUNS_PRESENTATION_MODE
            # 5 = QUNS_ACCEPTS_NOTIFICATIONS (normal desktop)
            # 6 = QUNS_QUIET_TIME
            # 7 = QUNS_APP (Windows Store app running full screen)
            state = wintypes.DWORD()
            hr = shell32.SHQueryUserNotificationState(ctypes.byref(state))
            if hr == 0 and state.value in (2, 3, 4, 7):
                return True

            # 2. Check active foreground window
            hwnd = user32.GetForegroundWindow()
            if not hwnd:
                return False

            # Minimized windows cannot be full-screen
            if user32.IsIconic(hwnd):
                return False

            # Exclude Windows desktop shell components
            class_name = ctypes.create_unicode_buffer(256)
            user32.GetClassNameW(hwnd, class_name, 256)
            if class_name.value in (
                "Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"
            ):
                return False

            # Check window style: exclude normal maximized windows with standard caption
            GWL_STYLE = -16
            style = user32.GetWindowLongW(hwnd, GWL_STYLE)
            WS_CAPTION = 0x00C00000
            WS_MAXIMIZE = 0x01000000
            has_caption = (style & WS_CAPTION) == WS_CAPTION
            is_maximized = bool(style & WS_MAXIMIZE)
            if has_caption and is_maximized:
                # Regular maximized window with title bar, not full-screen
                return False

            # Get foreground window bounding rectangle
            class RECT(ctypes.Structure):
                _fields_ = [
                    ("left", ctypes.c_long),
                    ("top", ctypes.c_long),
                    ("right", ctypes.c_long),
                    ("bottom", ctypes.c_long),
                ]

            rect = RECT()
            if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                return False

            # Compare with the monitor bounds the window resides on
            class MONITORINFO(ctypes.Structure):
                _fields_ = [
                    ("cbSize", wintypes.DWORD),
                    ("rcMonitor", RECT),
                    ("rcWork", RECT),
                    ("dwFlags", wintypes.DWORD),
                ]

            # MONITOR_DEFAULTTONEAREST = 2
            hmonitor = user32.MonitorFromWindow(hwnd, 2)
            if hmonitor:
                mi = MONITORINFO()
                mi.cbSize = ctypes.sizeof(MONITORINFO)
                if user32.GetMonitorInfoW(hmonitor, ctypes.byref(mi)):
                    m = mi.rcMonitor
                    # Window boundaries cover or exceed the physical monitor rectangle
                    if (
                        rect.left <= m.left
                        and rect.top <= m.top
                        and rect.right >= m.right
                        and rect.bottom >= m.bottom
                    ):
                        return True

            return False
        finally:
            if need_close_desk and hdesk:
                try:
                    user32.CloseDesktop(hdesk)
                except Exception:
                    pass

    except Exception as e:
        print(f"[FullscreenDetector] Detection check error: {e}")
        return False

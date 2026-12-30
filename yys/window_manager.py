"""查找、激活并获取阴阳师游戏窗口的屏幕坐标。"""
import time
import win32api
import win32con
import win32gui
import win32process
import pygetwindow as gw


def find_windows(titles, logger):
    """
    根据标题列表查找所有匹配的窗口。

    参数:
        titles: 窗口标题字符串列表（支持部分匹配）
        logger: 日志记录器
    返回:
        list: 去重后的窗口对象列表（按首次出现顺序）
    """
    found, seen = [], set()  # found 保存结果，seen 用于按句柄去重
    for title in titles:
        # 按标题查找所有匹配窗口
        matches = gw.getWindowsWithTitle(title)
        if not matches:
            logger.warning("找不到窗口：%s", title)
        for win in matches:
            # 同一窗口可能被多个标题匹配到，按 hwnd 去重
            if win._hWnd in seen:
                continue
            seen.add(win._hWnd)
            found.append(win)
            logger.info("找到窗口：%s hwnd=%s", win.title, win._hWnd)
    return found


def activate_window(hwnd, logger=None):
    """
    将指定窗口激活并置于前台。

    使用 AttachThreadInput 将当前线程与前台窗口线程的输入队列附加，
    以绕过 Windows 的前台锁定限制，确保 SetForegroundWindow 能生效。

    参数:
        hwnd: 目标窗口句柄
        logger: 可选日志记录器，用于记录激活失败信息
    返回:
        bool: 激活成功返回 True，失败返回 False
    """
    attached = False  # 标记是否已附加线程输入，便于 finally 中恢复
    try:
        # 若窗口最小化则先恢复
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)

        # 获取当前前台窗口及其所属线程
        fg = win32gui.GetForegroundWindow()
        fg_thread, _ = win32process.GetWindowThreadProcessId(fg)
        cur_thread = win32api.GetCurrentThreadId()

        # 若前台窗口线程与当前线程不同，附加线程输入
        if fg_thread != cur_thread:
            win32process.AttachThreadInput(cur_thread, fg_thread, True)
            attached = True

        # 将目标窗口置顶并设为前台
        win32gui.BringWindowToTop(hwnd)
        win32gui.SetForegroundWindow(hwnd)
        return True
    except Exception as exc:
        # 激活失败时记录告警（不抛出异常，保证调用方继续执行）
        if logger:
            logger.warning("窗口激活失败 hwnd=%s：%s", hwnd, exc)
        return False
    finally:
        # 无论成功与否都要解除线程输入附加，避免影响后续操作
        if attached:
            try:
                win32process.AttachThreadInput(cur_thread, fg_thread, False)
            except Exception:
                pass


def window_bbox(win):
    """
    计算窗口的边界框坐标。

    参数:
        win: 窗口对象（含 left、top、width、height 属性）
    返回:
        tuple: (left, top, right, bottom) 形式的矩形区域，
               可直接用于 ImageGrab.grab(bbox=...)
    """
    left, top = win.left, win.top
    return left, top, left + win.width, top + win.height
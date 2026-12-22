
"""线程运行状态控制：负责暂停、恢复和停止信号。"""
import threading


class ThreadController:
    """线程暂停/恢复/停止控制。"""
    def __init__(self):
        """初始化暂停事件和停止事件；新线程默认处于可运行状态。"""
        self._resume_event = threading.Event()
        self._resume_event.set()
        self._stop_event = threading.Event()

    def pause(self):
        """清除恢复事件，使工作线程在检查暂停状态时等待。"""
        self._resume_event.clear()

    def resume(self):
        """设置恢复事件，唤醒因暂停而等待的工作线程。"""
        self._resume_event.set()

    def stop(self):
        """设置停止信号，同时唤醒线程，避免停止请求被暂停状态阻塞。"""
        self._stop_event.set()
        self._resume_event.set()

    @property
    def stopped(self):
        """返回当前线程是否已经收到停止信号。"""
        return self._stop_event.is_set()

    def wait_if_paused(self):
        """等待恢复信号，并在唤醒后返回线程是否仍可继续运行。"""
        self._resume_event.wait()
        return not self.stopped

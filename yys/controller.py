
import threading


class ThreadController:
    """线程暂停/恢复/停止控制。"""
    def __init__(self):
        self._resume_event = threading.Event()
        self._resume_event.set()
        self._stop_event = threading.Event()

    def pause(self):
        self._resume_event.clear()

    def resume(self):
        self._resume_event.set()

    def stop(self):
        self._stop_event.set()
        self._resume_event.set()

    @property
    def stopped(self):
        return self._stop_event.is_set()

    def wait_if_paused(self):
        self._resume_event.wait()
        return not self.stopped

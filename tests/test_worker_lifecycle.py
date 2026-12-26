"""工作线程生命周期测试：重复完成通知只登记一次。"""
import threading
import unittest
from unittest.mock import Mock

from yys.worker import WindowWorker


class WorkerLifecycleTests(unittest.TestCase):
    def test_task_finished_is_reported_once(self):
        """窗口结束工作流后重复调用，不应重复登记。"""
        mark_finished = Mock()
        controller = Mock()
        worker = WindowWorker(
            win=type("FakeWindow", (), {"_hWnd": 100, "title": "test"})(),
            config=Mock(),
            controller=controller,
            matcher=Mock(),
            logger=Mock(),
            click_lock=threading.Lock(),
            shared={
                "lock": threading.Lock(),
                "controllers": {100: controller},
                "mark_worker_finished": mark_finished,
            },
        )

        worker._mark_task_finished()
        worker._mark_task_finished()

        mark_finished.assert_called_once_with(100)
        self.assertTrue(worker._task_finished)


if __name__ == "__main__":
    unittest.main()

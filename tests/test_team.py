"""组队协调器自动化测试：验证多窗口轮次同步和异常中止行为。"""
import threading
import unittest

from yys.team import TeamCoordinator


class TeamCoordinatorTests(unittest.TestCase):
    """验证多窗口组队时的准备、开局、轮次结束和超时处理。"""
    def _run_round(self, count):
        """启动指定数量的模拟窗口并验证一轮同步流程能够正常完成。"""
        handles = list(range(100, 100 + count))
        leader = handles[0]
        coordinator = TeamCoordinator(handles, leader, ready_timeout=2, round_timeout=2)
        errors = []

        def worker(hwnd):
            """模拟单个游戏窗口依次准备、等待队长开局并提交本轮完成状态。"""
            try:
                self.assertTrue(coordinator.wait_until_start(hwnd))
                if hwnd == leader:
                    self.assertTrue(coordinator.mark_started(hwnd))
                self.assertTrue(coordinator.complete_round(hwnd))
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(hwnd,)) for hwnd in handles]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(3)

        self.assertFalse(any(thread.is_alive() for thread in threads), "线程未能退出同步屏障")
        self.assertFalse(errors, errors)
        self.assertEqual(coordinator.round_number, 2)
        self.assertFalse(coordinator.aborted)

    def test_two_window_round(self):
        """验证双窗口组队能够完成一轮同步。"""
        self._run_round(2)

    def test_three_window_round(self):
        """验证三窗口组队能够完成一轮同步。"""
        self._run_round(3)

    def test_all_ready_becomes_true_only_after_every_window_registers(self):
        """队长只有在所有参与窗口都登记准备后，才会看到全员就绪。"""
        coordinator = TeamCoordinator(
            [101, 102], 101, ready_timeout=1.0, round_timeout=1.0
        )
        self.assertFalse(coordinator.all_ready)

        started = threading.Event()
        result = {}

        def teammate():
            started.set()
            result["teammate_ready"] = coordinator.wait_until_start(102)

        thread = threading.Thread(target=teammate)
        thread.start()
        self.assertTrue(started.wait(1.0))

        # 队长先登记；此时另一个窗口可能尚未完成登记，故不能误判全员到齐。
        leader_ready = coordinator.wait_until_start(101)
        self.assertTrue(leader_ready)
        self.assertTrue(coordinator.all_ready)
        self.assertTrue(coordinator.mark_started(101))

        thread.join(1.0)
        self.assertFalse(thread.is_alive())
        self.assertTrue(result.get("teammate_ready"))

    def test_all_ready_is_false_after_abort(self):
        """协调器中止后不能继续报告全员就绪。"""
        coordinator = TeamCoordinator([101, 102], 101)
        coordinator.abort("测试中止")
        self.assertFalse(coordinator.all_ready)

    def test_invalid_participant_count(self):
        """验证参与窗口少于两个或多于三个时会拒绝创建协调器。"""
        with self.assertRaises(ValueError):
            TeamCoordinator([1], 1)
        with self.assertRaises(ValueError):
            TeamCoordinator([1, 2, 3, 4], 1)

    def test_ready_timeout_aborts_waiters(self):
        """验证等待队员准备超时后会中止流程并唤醒等待方。"""
        coordinator = TeamCoordinator([1, 2], 1, ready_timeout=0.05, round_timeout=1)
        self.assertFalse(coordinator.wait_until_start(1))
        self.assertTrue(coordinator.aborted)
        self.assertIn("超时", coordinator.abort_reason)


if __name__ == "__main__":
    unittest.main()

import threading
import unittest

from yys.team import TeamCoordinator


class TeamCoordinatorTests(unittest.TestCase):
    def _run_round(self, count):
        handles = list(range(100, 100 + count))
        leader = handles[0]
        coordinator = TeamCoordinator(handles, leader, ready_timeout=2, round_timeout=2)
        errors = []

        def worker(hwnd):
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
        self._run_round(2)

    def test_three_window_round(self):
        self._run_round(3)

    def test_invalid_participant_count(self):
        with self.assertRaises(ValueError):
            TeamCoordinator([1], 1)
        with self.assertRaises(ValueError):
            TeamCoordinator([1, 2, 3, 4], 1)

    def test_ready_timeout_aborts_waiters(self):
        coordinator = TeamCoordinator([1, 2], 1, ready_timeout=0.05, round_timeout=1)
        self.assertFalse(coordinator.wait_until_start(1))
        self.assertTrue(coordinator.aborted)
        self.assertIn("超时", coordinator.abort_reason)


if __name__ == "__main__":
    unittest.main()

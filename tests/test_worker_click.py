"""工作线程点击回归测试：每次命中都必须点击当前模板的位置。"""
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from yys.matcher import MatchResult
from yys.worker import WindowWorker


class WorkerClickRegressionTests(unittest.TestCase):
    def _make_worker(self, image_name):
        worker = WindowWorker.__new__(WindowWorker)
        worker.win = SimpleNamespace(_hWnd=123)
        worker.cfg = SimpleNamespace(
            is_team=False,
            anchor_image="tiaozhan.png",
            click_retries=1,
            time_per_game=0,
            match=SimpleNamespace(threshold=0.7),
        )
        worker.controller = SimpleNamespace(wait_if_paused=lambda: True, stopped=False)
        worker.matcher = MagicMock()
        worker.matcher.match.side_effect = [
            MatchResult(0.95, 20, 30, 10, 10, 1.0, 1.0),
            None,
        ]
        worker.logger = MagicMock()
        worker.click_lock = threading.Lock()
        worker.shared = {
            "lock": threading.Lock(),
            "counts": {},
            "progress_callback": None,
        }
        worker.hwnd = 123
        worker.templates = {Path(image_name): object()}
        worker.coordinates = []
        worker.team_coordinator = None
        worker._last_team_status_log = 0.0
        worker._team_ready_streak = 0
        worker.empty_slot_plus_template = None
        # 模拟旧版本遗留的挑战按钮缓存坐标，确保不会污染当前模板点击。
        worker.anchor_center = (9999, 9999)
        worker.clicks = []
        worker._capture = lambda bbox: object()
        worker._click = lambda x, y: worker.clicks.append((x, y))
        return worker

    def test_each_recognized_template_clicks_its_own_match_center(self):
        """挑战、结算等不同模板均使用本次匹配坐标，而非旧缓存坐标。"""
        for name in ("tiaozhan.png", "shengli_1.png", "shengli_2.png", "jieshou.png"):
            with self.subTest(template=name):
                worker = self._make_worker(name)
                with patch("yys.worker.window_bbox", return_value=(100, 200, 500, 600)):
                    handled = worker._process_image(
                        (100, 200, 500, 600), Path(name), 3, 4
                    )
                self.assertTrue(handled)
                self.assertEqual(worker.clicks, [(128, 239)])

    def test_recognized_image_never_returns_without_attempting_click_in_normal_mode(self):
        """普通模式下命中非组队特殊模板后必须实际调用点击动作。"""
        worker = self._make_worker("confirm.png")
        with patch("yys.worker.window_bbox", return_value=(100, 200, 500, 600)):
            worker._process_image((100, 200, 500, 600), Path("confirm.png"), 0, 0)
        self.assertEqual(len(worker.clicks), 1)


if __name__ == "__main__":
    unittest.main()

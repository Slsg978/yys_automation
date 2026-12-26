"""组队房间空位检测测试：加号数量与本次运行人数共同决定是否允许开局。"""
import unittest

import cv2
import numpy as np

from yys.team_page import (
    count_remaining_team_slots,
    inspect_empty_team_slots,
    is_team_room_ready,
    load_empty_slot_template,
)


class TeamPageDetectionTests(unittest.TestCase):
    """验证加号计数、双人/三人组队规则及无效截图的安全处理。"""

    @classmethod
    def setUpClass(cls):
        cls.template = load_empty_slot_template()

    def _make_screen(self, empty_slots):
        """在三个成员栏位中放置指定数量的真实加号模板。"""
        height, width = 709, 1190
        screen = np.full((height, width), 35, dtype=np.uint8)
        x_centers = (195, 595, 990)
        y_center = 265
        for slot_index in empty_slots:
            x = x_centers[slot_index] - self.template.shape[1] // 2
            y = y_center - self.template.shape[0] // 2
            screen[y:y + self.template.shape[0], x:x + self.template.shape[1]] = self.template
        return screen

    def test_two_empty_slots_means_two_teammates_needed(self):
        """两个空位代表仍有两个人未入队。"""
        screen = self._make_screen((1, 2))
        self.assertEqual(count_remaining_team_slots(screen, self.template), 2)

    def test_one_empty_slot_means_one_teammate_needed(self):
        """一个空位代表仍有一个人未入队。"""
        screen = self._make_screen((2,))
        self.assertEqual(count_remaining_team_slots(screen, self.template), 1)

    def test_two_window_team_is_ready_with_one_intentional_empty_slot(self):
        """本次只有两个游戏窗口时，恰好一个空位是预期状态。"""
        screen = self._make_screen((2,))
        ready, remaining, _ = is_team_room_ready(screen, 2, self.template)
        self.assertTrue(ready)
        self.assertEqual(remaining, 1)

    def test_three_window_team_requires_no_empty_slot(self):
        """本次有三个游戏窗口时，必须找不到任何加号。"""
        screen = self._make_screen(())
        ready, remaining, _ = is_team_room_ready(screen, 3, self.template)
        self.assertTrue(ready)
        self.assertEqual(remaining, 0)

    def test_two_window_team_waits_when_two_slots_are_empty(self):
        """双窗口组队时，仍有两个加号说明至少还缺一位已配置队友。"""
        screen = self._make_screen((1, 2))
        ready, remaining, _ = is_team_room_ready(screen, 2, self.template)
        self.assertFalse(ready)
        self.assertEqual(remaining, 2)

    def test_three_window_team_waits_when_one_slot_is_empty(self):
        """三窗口组队时，只要还剩一个加号就不能开始。"""
        screen = self._make_screen((2,))
        ready, remaining, _ = is_team_room_ready(screen, 3, self.template)
        self.assertFalse(ready)
        self.assertEqual(remaining, 1)

    def test_two_window_team_rejects_unexpected_third_member(self):
        """双窗口任务检测到零空位，说明房间人数与本次控制窗口数不一致。"""
        screen = self._make_screen(())
        ready, remaining, _ = is_team_room_ready(screen, 2, self.template)
        self.assertFalse(ready)
        self.assertEqual(remaining, 0)

    def test_non_uniformly_stretched_plus_is_detected(self):
        """加号宽高被分别拉伸时仍能检测到空位。"""
        screen = np.full((709, 1190), 35, dtype=np.uint8)
        stretched = cv2.resize(
            self.template, (60, 38), interpolation=cv2.INTER_CUBIC
        )
        x = 990 - stretched.shape[1] // 2
        y = 265 - stretched.shape[0] // 2
        screen[y:y + stretched.shape[0], x:x + stretched.shape[1]] = stretched
        self.assertEqual(count_remaining_team_slots(screen, self.template), 1)

    def test_vertical_stretch_is_detected(self):
        """加号纵向拉伸时仍能检测到空位。"""
        screen = np.full((709, 1190), 35, dtype=np.uint8)
        stretched = cv2.resize(
            self.template, (38, 60), interpolation=cv2.INTER_CUBIC
        )
        x = 990 - stretched.shape[1] // 2
        y = 265 - stretched.shape[0] // 2
        screen[y:y + stretched.shape[0], x:x + stretched.shape[1]] = stretched
        self.assertEqual(count_remaining_team_slots(screen, self.template), 1)

    def test_unrelated_bright_shapes_are_not_counted_as_plus(self):
        """普通高亮线条不应被误识别成加号。"""
        screen = np.full((709, 1190), 35, dtype=np.uint8)
        screen[220:225, 100:1080] = 240
        screen[200:260, 400:405] = 240
        screen[200:260, 800:805] = 240
        remaining, scores = inspect_empty_team_slots(screen, self.template)
        self.assertEqual(remaining, 0)
        self.assertTrue(all(score < 0.72 for score in scores))

    def test_invalid_screenshot_fails_closed(self):
        """无效截图不能被当成队伍已满员。"""
        screen = np.zeros((0, 0), dtype=np.uint8)
        remaining = count_remaining_team_slots(screen, self.template)
        self.assertIsNone(remaining)
        ready, remaining, _ = is_team_room_ready(screen, 3, self.template)
        self.assertFalse(ready)
        self.assertIsNone(remaining)

    def test_invalid_expected_players_fails_closed(self):
        """只允许二人或三人组队，其他人数配置一律不放行。"""
        screen = self._make_screen(())
        ready, remaining, _ = is_team_room_ready(screen, 1, self.template)
        self.assertFalse(ready)
        self.assertIsNone(remaining)


if __name__ == "__main__":
    unittest.main()

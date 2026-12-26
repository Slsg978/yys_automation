"""组队房间空位检测测试：加号图标数量代表还需要入队的队友数量。"""
import unittest

import numpy as np

from yys.team_page import (
    count_remaining_team_slots,
    is_team_room_full,
    load_empty_slot_template,
)


class TeamPageDetectionTests(unittest.TestCase):
    """验证 0、1、2、3 个加号的计数以及错误页面的安全处理。"""

    @classmethod
    def setUpClass(cls):
        cls.template = load_empty_slot_template()

    def _make_screen(self, empty_slots):
        """在三个成员卡片区域内放置指定数量的加号图标。"""
        screen = np.full((709, 1190), 35, dtype=np.uint8)
        x_centers = (195, 595, 990)
        y_center = 265
        for slot_index in empty_slots:
            x = x_centers[slot_index] - self.template.shape[1] // 2
            y = y_center - self.template.shape[0] // 2
            screen[y:y + self.template.shape[0], x:x + self.template.shape[1]] = self.template
        return screen

    def test_two_empty_slots_means_two_teammates_needed(self):
        screen = self._make_screen((1, 2))
        self.assertEqual(count_remaining_team_slots(screen, self.template), 2)

    def test_one_empty_slot_means_one_teammate_needed(self):
        screen = self._make_screen((2,))
        self.assertEqual(count_remaining_team_slots(screen, self.template), 1)

    def test_no_plus_means_room_is_full(self):
        screen = self._make_screen(())
        self.assertEqual(count_remaining_team_slots(screen, self.template), 0)
        self.assertTrue(is_team_room_full(screen, self.template))

    def test_three_empty_slots_are_counted(self):
        screen = self._make_screen((0, 1, 2))
        self.assertEqual(count_remaining_team_slots(screen, self.template), 3)

    def test_invalid_screenshot_fails_closed(self):
        screen = np.zeros((0, 0), dtype=np.uint8)
        self.assertIsNone(count_remaining_team_slots(screen, self.template))
        self.assertFalse(is_team_room_full(screen, self.template))


if __name__ == "__main__":
    unittest.main()

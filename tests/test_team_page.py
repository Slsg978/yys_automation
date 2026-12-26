"""组队页面成员人数检测测试。"""
import unittest

import numpy as np

from yys.team_page import detect_occupied_team_slots, is_team_page_fully_occupied


class TeamPageDetectionTests(unittest.TestCase):
    """验证二人、三人组队和队员未到齐时的识别结果。"""

    @staticmethod
    def _make_screen(occupied):
        """生成模拟组队截图：已占用栏位绘制金棕色成员信息条。"""
        height, width = 709, 1190
        screen = np.full((height, width, 3), (80, 80, 85), dtype=np.uint8)
        y1, y2 = int(height * 0.140), int(height * 0.255)
        x_ranges = ((0.045, 0.265), (0.390, 0.620), (0.735, 0.985))
        for index, (x_start, x_end) in enumerate(x_ranges):
            if occupied[index]:
                x1, x2 = int(width * x_start), int(width * x_end)
                screen[y1:y2, x1:x2] = (150, 115, 65)
        return screen

    def test_two_players_left_and_middle_slots(self):
        """二人组队时不要求第三个栏位占用。"""
        screen = self._make_screen((True, True, False))
        self.assertEqual(detect_occupied_team_slots(screen), (True, True, False))
        ready, _ = is_team_page_fully_occupied(screen, 2)
        self.assertTrue(ready)

    def test_two_players_middle_and_right_slots(self):
        """二人组队时成员站位变化不影响人数判断。"""
        screen = self._make_screen((False, True, True))
        ready, slots = is_team_page_fully_occupied(screen, 2)
        self.assertEqual(slots, (False, True, True))
        self.assertTrue(ready)

    def test_three_players_must_fill_all_slots(self):
        """三人组队必须三个栏位全部占用。"""
        screen = self._make_screen((True, True, True))
        ready, _ = is_team_page_fully_occupied(screen, 3)
        self.assertTrue(ready)

    def test_missing_teammate_must_not_start(self):
        """三人配置中只到两人时禁止开始。"""
        screen = self._make_screen((True, True, False))
        ready, _ = is_team_page_fully_occupied(screen, 3)
        self.assertFalse(ready)

    def test_extra_member_must_not_start_two_player_run(self):
        """实际三人但本次只启动两个窗口时，不允许错误开局。"""
        screen = self._make_screen((True, True, True))
        ready, _ = is_team_page_fully_occupied(screen, 2)
        self.assertFalse(ready)


if __name__ == "__main__":
    unittest.main()

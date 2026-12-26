"""组队房间成员识别测试：使用真实截图提取的固定文字模板构造测试画面。"""
import unittest

import cv2
import numpy as np

from yys.team_page import (
    detect_occupied_team_slots,
    is_team_page_fully_occupied,
    load_team_header_templates,
)


class TeamPageDetectionTests(unittest.TestCase):
    """验证二人、三人、队员未到齐和不同栏位站位。"""

    @classmethod
    def setUpClass(cls):
        cls.templates = load_team_header_templates()

    def _make_screen(self, occupied):
        """将真实成员栏文字模板放入指定栏位，模拟组队大厅截图。"""
        screen = np.full((709, 1190), 35, dtype=np.uint8)
        slot_x = (112, 530, 940)
        template_index = 0
        for index, is_occupied in enumerate(occupied):
            if not is_occupied:
                continue
            template = self.templates[template_index % len(self.templates)]
            template_index += 1
            y, x = 108, slot_x[index]
            screen[y:y + template.shape[0], x:x + template.shape[1]] = template
        return screen

    def test_two_players_left_and_middle_slots(self):
        """二人组队时左侧和中间栏位均能识别。"""
        screen = self._make_screen((True, True, False))
        self.assertEqual(
            detect_occupied_team_slots(screen, self.templates),
            (True, True, False),
        )
        ready, slots, _ = is_team_page_fully_occupied(screen, 2, self.templates)
        self.assertTrue(ready)
        self.assertEqual(slots, (True, True, False))

    def test_two_players_can_use_other_slots(self):
        """二人组队出现在其他两个栏位时同样放行。"""
        screen = self._make_screen((False, True, True))
        ready, slots, _ = is_team_page_fully_occupied(screen, 2, self.templates)
        self.assertTrue(ready)
        self.assertEqual(slots, (False, True, True))

    def test_three_players_require_all_slots(self):
        """三人队伍必须识别到三个成员栏位。"""
        screen = self._make_screen((True, True, True))
        ready, slots, _ = is_team_page_fully_occupied(screen, 3, self.templates)
        self.assertTrue(ready)
        self.assertEqual(slots, (True, True, True))

    def test_missing_teammate_must_not_start(self):
        """三人队伍只识别到两人时禁止开局。"""
        screen = self._make_screen((True, True, False))
        ready, _, _ = is_team_page_fully_occupied(screen, 3, self.templates)
        self.assertFalse(ready)

    def test_unrelated_screen_must_not_start(self):
        """没有成员信息文字的普通页面不能被识别为组队满员。"""
        screen = np.full((709, 1190), 80, dtype=np.uint8)
        ready, slots, scores = is_team_page_fully_occupied(screen, 2, self.templates)
        self.assertFalse(ready)
        self.assertEqual(slots, (False, False, False))
        self.assertTrue(all(score < 0.45 for score in scores))


if __name__ == "__main__":
    unittest.main()

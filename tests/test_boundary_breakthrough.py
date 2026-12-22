import unittest

import numpy as np
import cv2

from yys.boundary_breakthrough import detect_cards


class BoundaryCardDetectionTests(unittest.TestCase):
    """验证结界卡片数量、排序和已突破状态识别。"""
    def _make_screen(self):
        """生成包含五张不规则排列卡片的测试截图，其中两张带已突破标记。"""
        """构造 2+3 个卡片的不规则行列布局，不使用固定 3x3。"""
        screen = np.full((720, 1280, 3), 45, dtype=np.uint8)
        rects = [
            (120, 160, 420, 145),
            (650, 160, 420, 145),
            (120, 350, 260, 95),
            (415, 350, 260, 95),
            (710, 350, 260, 95),
        ]
        for index, (x, y, w, h) in enumerate(rects):
            cv2.rectangle(screen, (x, y), (x + w, y + h), (190, 190, 190), 4)
            cv2.rectangle(screen, (x + 4, y + 4), (x + w - 4, y + h - 4), (115, 115, 115), -1)
            if index in (0, 3):
                # 在卡片右上角构造红色印章区域，模拟已突破标记。
                px1 = x + int(w * 0.73)
                py1 = y + int(h * 0.08)
                px2 = x + int(w * 0.96)
                py2 = y + int(h * 0.88)
                cv2.rectangle(screen, (px1, py1), (px2, py2), (245, 240, 230), -1)
                cv2.line(screen, (px1 + 8, py1 + 12), (px2 - 8, py2 - 10), (150, 25, 30), 9)
                cv2.line(screen, (px1 + 14, py2 - 12), (px2 - 14, py1 + 16), (150, 25, 30), 8)
                cv2.rectangle(screen, (px1, py1), (px2, py2), (180, 10, 10), 3)
        return screen

    def test_detects_dynamic_card_count_and_non_uniform_rows(self):
        """验证不固定行列布局时仍能识别全部卡片及已突破状态。"""
        cards = detect_cards(self._make_screen())
        self.assertEqual(len(cards), 5)
        self.assertEqual(sum(card.defeated for card in cards), 2)


    def test_detects_nine_small_cards_near_screen_edges(self):
        """验证靠近屏幕边缘的小尺寸卡片不会被尺寸和位置筛选漏掉。"""
        """较小卡片位于顶部/左右边缘时也应全部识别。"""
        screen = np.full((720, 1280, 3), 52, dtype=np.uint8)
        xs = (20, 580, 1140)
        ys = (45, 325, 605)
        for row, y in enumerate(ys):
            for col, x in enumerate(xs):
                width, height = 120, 70
                cv2.rectangle(
                    screen, (x, y), (x + width, y + height),
                    (210, 210, 210), 3,
                )
                cv2.rectangle(
                    screen, (x + 4, y + 4),
                    (x + width - 4, y + height - 4),
                    (90 + col * 8, 100 + row * 8, 120), -1,
                )
                cv2.putText(
                    screen, str(row * 3 + col + 1),
                    (x + 35, y + 45), cv2.FONT_HERSHEY_SIMPLEX,
                    0.7, (220, 220, 220), 2,
                )

        cards = detect_cards(screen)
        self.assertEqual(len(cards), 9)
        self.assertEqual(sum(card.defeated for card in cards), 0)

    def test_sorts_cards_from_top_to_bottom(self):
        """验证检测结果按从上到下的视觉顺序排列。"""
        cards = detect_cards(self._make_screen())
        self.assertLess(cards[0].y, cards[-1].y)


if __name__ == "__main__":
    unittest.main()

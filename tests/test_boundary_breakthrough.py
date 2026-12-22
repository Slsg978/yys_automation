import unittest

import numpy as np
import cv2

from yys.boundary_breakthrough import detect_cards


class BoundaryCardDetectionTests(unittest.TestCase):
    def _make_screen(self):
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
        cards = detect_cards(self._make_screen())
        self.assertEqual(len(cards), 5)
        self.assertEqual(sum(card.defeated for card in cards), 2)

    def test_sorts_cards_from_top_to_bottom(self):
        cards = detect_cards(self._make_screen())
        self.assertLess(cards[0].y, cards[-1].y)


if __name__ == "__main__":
    unittest.main()

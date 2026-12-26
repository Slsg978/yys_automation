"""组队房间检测：匹配每个成员栏位中的固定文字，避免仅凭背景颜色误判。"""
from pathlib import Path

import cv2
import numpy as np

from .paths import resource_path


# 三个成员栏位在游戏窗口截图中的横向范围（归一化坐标）。
# 支持双人队伍出现在任意两个栏位，也支持三人队伍占满三个栏位。
TEAM_SLOT_X_RANGES = (
    (0.035, 0.285),
    (0.355, 0.665),
    (0.695, 0.995),
)
# 搜索范围适当放宽，以兼容截图是否包含 Windows 标题栏的情况。
TEAM_SLOT_Y_RANGE = (0.075, 0.285)
REFERENCE_WIDTH = 1190
REFERENCE_HEIGHT = 709
TEAM_HEADER_MATCH_THRESHOLD = 0.45
TEAM_HEADER_FILES = (
    "img/team/team_header_1.png",
    "img/team/team_header_2.png",
)


def load_team_header_templates():
    """从程序资源目录加载成员栏固定文字模板；缺失模板时由调用方停止组队流程。"""
    templates = []
    for relative_path in TEAM_HEADER_FILES:
        path = resource_path(relative_path)
        image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
        if image is None:
            raise FileNotFoundError("无法加载组队成员栏模板：%s" % path)
        templates.append(image)
    return templates


def _to_gray(screenshot):
    """将 PIL 截图或 NumPy 图像统一转换为灰度图。"""
    if hasattr(screenshot, "convert"):
        return np.asarray(screenshot.convert("L"))
    image = np.asarray(screenshot)
    if image.ndim == 2:
        return image.astype(np.uint8, copy=False)
    if image.ndim == 3 and image.shape[2] >= 3:
        return cv2.cvtColor(image[:, :, :3], cv2.COLOR_RGB2GRAY)
    return np.empty((0, 0), dtype=np.uint8)


def inspect_team_slots(screenshot, header_templates):
    """识别三个栏位的固定成员文字，返回占用状态及各栏位最佳匹配分数。

    每个栏位必须匹配到“剩余共享次数”文字，而不是仅仅出现相似的金色背景。
    同时按截图尺寸调整模板大小，分别处理横向和纵向缩放。
    """
    screen = _to_gray(screenshot)
    if screen.size == 0 or len(header_templates or ()) < 2:
        return (False, False, False), (0.0, 0.0, 0.0)

    height, width = screen.shape[:2]
    if width < 300 or height < 200:
        return (False, False, False), (0.0, 0.0, 0.0)

    y1 = max(0, int(height * TEAM_SLOT_Y_RANGE[0]))
    y2 = min(height, int(height * TEAM_SLOT_Y_RANGE[1]))
    base_scale_x = width / float(REFERENCE_WIDTH)
    base_scale_y = height / float(REFERENCE_HEIGHT)
    scale_factors = (0.88, 0.96, 1.04, 1.12)

    scores = []
    for x_start, x_end in TEAM_SLOT_X_RANGES:
        x1 = max(0, int(width * x_start))
        x2 = min(width, int(width * x_end))
        roi = screen[y1:y2, x1:x2]
        best_score = 0.0

        for template in header_templates:
            if template is None or template.size == 0:
                continue
            for factor_x in scale_factors:
                for factor_y in scale_factors:
                    scaled_width = max(8, round(template.shape[1] * base_scale_x * factor_x))
                    scaled_height = max(8, round(template.shape[0] * base_scale_y * factor_y))
                    if scaled_width > roi.shape[1] or scaled_height > roi.shape[0]:
                        continue
                    interpolation = (
                        cv2.INTER_AREA
                        if scaled_width < template.shape[1] or scaled_height < template.shape[0]
                        else cv2.INTER_CUBIC
                    )
                    resized = cv2.resize(
                        template, (scaled_width, scaled_height),
                        interpolation=interpolation,
                    )
                    result = cv2.matchTemplate(roi, resized, cv2.TM_CCOEFF_NORMED)
                    _, score, _, _ = cv2.minMaxLoc(result)
                    if np.isfinite(score) and score > best_score:
                        best_score = float(score)
        scores.append(best_score)

    occupied = tuple(score >= TEAM_HEADER_MATCH_THRESHOLD for score in scores)
    return occupied, tuple(scores)


def detect_occupied_team_slots(screenshot, header_templates):
    """返回三个栏位的占用状态，从左到右排列。"""
    occupied, _ = inspect_team_slots(screenshot, header_templates)
    return occupied


def is_team_page_fully_occupied(screenshot, expected_players, header_templates):
    """只有成员文字匹配数与本次组队人数完全一致时才允许进入开局屏障。"""
    slots, scores = inspect_team_slots(screenshot, header_templates)
    if expected_players not in (2, 3):
        return False, slots, scores
    return sum(slots) == expected_players, slots, scores

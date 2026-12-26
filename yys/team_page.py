"""组队房间检测：通过队长房间空位上的加号图标统计待入队人数。"""
import cv2
import numpy as np

from .paths import resource_path


# 三个成员卡片的横向范围，按 1190 像素参考截图归一化。
# 每个卡片最多出现一个“+”空位图标，因此逐栏检测可避免同一图标重复计数。
TEAM_SLOT_X_RANGES = (
    (0.035, 0.295),
    (0.355, 0.665),
    (0.705, 0.995),
)
TEAM_SLOT_Y_RANGE = (0.18, 0.62)
PLUS_MATCH_THRESHOLD = 0.58
PLUS_TEMPLATE_FILE = "img/team/empty_slot_plus.png"
PLUS_SCALE_FACTORS = (0.72, 0.82, 0.92, 1.00, 1.10, 1.20, 1.30)


def load_empty_slot_template():
    """加载用户提供的空位加号图标模板。"""
    path = resource_path(PLUS_TEMPLATE_FILE)
    template = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if template is None:
        raise FileNotFoundError("无法加载组队空位加号模板：%s" % path)
    return template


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


def _best_plus_score(roi, template):
    """在单个成员栏中多尺度匹配加号，返回最高匹配分数。"""
    best_score = 0.0
    _, binary_roi = cv2.threshold(roi, 155, 255, cv2.THRESH_BINARY)
    for factor in PLUS_SCALE_FACTORS:
        target_w = max(12, round(template.shape[1] * factor))
        target_h = max(12, round(template.shape[0] * factor))
        if target_w > binary_roi.shape[1] or target_h > binary_roi.shape[0]:
            continue

        interpolation = cv2.INTER_AREA if factor < 1.0 else cv2.INTER_CUBIC
        resized = cv2.resize(template, (target_w, target_h), interpolation=interpolation)
        _, binary_template = cv2.threshold(resized, 145, 255, cv2.THRESH_BINARY)
        matched = cv2.matchTemplate(
            binary_roi, binary_template, cv2.TM_CCOEFF_NORMED
        )
        _, score, _, _ = cv2.minMaxLoc(matched)
        if np.isfinite(score) and score > best_score:
            best_score = float(score)
    return best_score


def inspect_empty_team_slots(screenshot, plus_template):
    """识别各成员栏中的加号空位，返回待入队人数和每栏匹配分数。

    remaining=2 表示还需要两名队友；remaining=1 表示还需要一名队友；
    remaining=0 表示找不到加号，队伍已满员。无效截图返回 None，禁止开局。
    """
    screen = _to_gray(screenshot)
    if (
        screen.size == 0
        or plus_template is None
        or plus_template.size == 0
        or screen.shape[1] < 300
        or screen.shape[0] < 200
    ):
        return None, (0.0, 0.0, 0.0)

    height, width = screen.shape[:2]
    y1 = max(0, int(height * TEAM_SLOT_Y_RANGE[0]))
    y2 = min(height, int(height * TEAM_SLOT_Y_RANGE[1]))
    roi_y = screen[y1:y2]

    scores = []
    for x_start, x_end in TEAM_SLOT_X_RANGES:
        x1 = max(0, int(width * x_start))
        x2 = min(width, int(width * x_end))
        scores.append(_best_plus_score(roi_y[:, x1:x2], plus_template))

    remaining = sum(score >= PLUS_MATCH_THRESHOLD for score in scores)
    return remaining, tuple(scores)


def count_remaining_team_slots(screenshot, plus_template):
    """只返回还需要队友入队的空位数量；识别失败返回 None。"""
    remaining, _ = inspect_empty_team_slots(screenshot, plus_template)
    return remaining


def is_team_room_full(screenshot, plus_template):
    """只有成功识别且三个成员栏均无加号时，才认为队伍已满员。"""
    remaining = count_remaining_team_slots(screenshot, plus_template)
    return remaining == 0 if remaining is not None else False

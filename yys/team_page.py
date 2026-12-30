"""组队房间空位检测：统计三个成员栏中的加号，计算还需要入队的人数。"""
import cv2
import numpy as np

from .paths import resource_path


# 阴阳师组队房间最多三个成员栏位，按 1190x709 参考截图归一化。
TEAM_SLOT_X_RANGES = (
    (0.035, 0.295),
    (0.355, 0.665),
    (0.705, 0.995),
)
# 三个加号均位于成员卡片中上部；该范围覆盖用户提供的两张截图。
TEAM_SLOT_Y_RANGE = (0.18, 0.62)

TEAM_CAPACITY = 3
PLUS_MATCH_THRESHOLD = 0.72
PLUS_TEMPLATE_FILE = "img/team/empty_slot_plus.png"
# 宽高分别缩放，兼容 MuMu 窗口发生非等比例拉伸的情况。
# 常用等比例尺寸 + 横向/纵向拉伸组合，控制每帧模板匹配开销。
PLUS_SCALE_PAIRS = (
    (0.72, 0.72),
    (0.86, 0.86),
    (1.00, 1.00),
    (1.14, 1.14),
    (1.28, 1.28),
    (1.28, 0.86),
    (0.86, 1.28),
    (1.28, 0.72),
    (0.72, 1.28),
    (1.14, 0.86),
    (0.86, 1.14),
    (1.00, 0.72),
    (0.72, 1.00),
)
SCREEN_BINARY_THRESHOLD = 155
TEMPLATE_BINARY_THRESHOLD = 145


def load_empty_slot_template():
    """加载用户提供的空位加号图标模板；文件缺失时禁止启动组队任务。"""
    path = resource_path(PLUS_TEMPLATE_FILE)
    template = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if template is None or template.size == 0:
        raise FileNotFoundError("无法加载组队空位加号模板：%s" % path)
    if template.ndim != 2 or min(template.shape) < 12:
        raise ValueError("组队空位加号模板尺寸异常：%s" % (template.shape,))
    return template


def _to_gray(screenshot):
    """将 PIL 截图或 NumPy 图像转换为 uint8 灰度图。"""
    if hasattr(screenshot, "convert"):
        image = np.asarray(screenshot.convert("L"))
    else:
        image = np.asarray(screenshot)
        if image.ndim == 3 and image.shape[2] >= 3:
            image = cv2.cvtColor(image[:, :, :3], cv2.COLOR_RGB2GRAY)
        elif image.ndim != 2:
            return np.empty((0, 0), dtype=np.uint8)

    if image.dtype != np.uint8:
        image = np.clip(image, 0, 255).astype(np.uint8)
    return image


def _prepare_plus_templates(template):
    """一次性生成宽、高独立缩放的二值模板，兼顾识别覆盖率和匹配速度。"""
    prepared = []
    for scale_x, scale_y in PLUS_SCALE_PAIRS:
        target_width = max(12, round(template.shape[1] * scale_x))
        target_height = max(12, round(template.shape[0] * scale_y))
        interpolation = (
            cv2.INTER_AREA
            if scale_x < 1.0 or scale_y < 1.0
            else cv2.INTER_CUBIC
        )
        resized = cv2.resize(
            template, (target_width, target_height),
            interpolation=interpolation,
        )
        _, binary = cv2.threshold(
            resized, TEMPLATE_BINARY_THRESHOLD, 255, cv2.THRESH_BINARY
        )

        # 模板必须同时包含前景和背景；否则相关系数匹配没有意义。
        foreground_pixels = int(cv2.countNonZero(binary))
        if 0 < foreground_pixels < binary.size:
            prepared.append(binary)
    return prepared


def _best_plus_score(binary_roi, prepared_templates):
    """在单个成员栏中匹配加号，返回最高相关分数。"""
    if binary_roi.size == 0 or cv2.countNonZero(binary_roi) == 0:
        return 0.0

    best_score = 0.0
    roi_height, roi_width = binary_roi.shape[:2]
    for template in prepared_templates:
        template_height, template_width = template.shape[:2]
        if template_width > roi_width or template_height > roi_height:
            continue

        matched = cv2.matchTemplate(
            binary_roi, template, cv2.TM_CCOEFF_NORMED
        )
        if matched.size == 0:
            continue

        _, score, _, _ = cv2.minMaxLoc(matched)
        if np.isfinite(score) and score > best_score:
            best_score = float(score)
    return best_score


def inspect_empty_team_slots(screenshot, plus_template):
    """识别三个成员栏中的加号，返回空位数和每栏匹配分数。

    返回值：
    - remaining=2：还有两个空位，需要两名队友入队；
    - remaining=1：还有一个空位，需要一名队友入队；
    - remaining=0：未检测到加号；
    - remaining=None：截图或模板无效，必须按未就绪处理。
    """
    screen = _to_gray(screenshot)
    if (
        screen.size == 0
        or plus_template is None
        or not isinstance(plus_template, np.ndarray)
        or plus_template.size == 0
        or screen.shape[1] < 300
        or screen.shape[0] < 200
    ):
        return None, (0.0, 0.0, 0.0)

    template = plus_template
    if template.ndim == 3:
        template = cv2.cvtColor(template[:, :, :3], cv2.COLOR_BGR2GRAY)
    if template.ndim != 2:
        return None, (0.0, 0.0, 0.0)

    height, width = screen.shape[:2]
    y1 = max(0, min(height, int(height * TEAM_SLOT_Y_RANGE[0])))
    y2 = max(y1 + 1, min(height, int(height * TEAM_SLOT_Y_RANGE[1])))
    if y2 - y1 < 20:
        return None, (0.0, 0.0, 0.0)

    _, binary_screen = cv2.threshold(
        screen[y1:y2, :], SCREEN_BINARY_THRESHOLD, 255, cv2.THRESH_BINARY
    )
    prepared_templates = _prepare_plus_templates(template)
    if not prepared_templates:
        return None, (0.0, 0.0, 0.0)

    scores = []
    for x_start, x_end in TEAM_SLOT_X_RANGES:
        x1 = max(0, min(width, int(width * x_start)))
        x2 = max(x1 + 1, min(width, int(width * x_end)))
        roi = binary_screen[:, x1:x2]
        scores.append(_best_plus_score(roi, prepared_templates))

    remaining = sum(score >= PLUS_MATCH_THRESHOLD for score in scores)
    return remaining, tuple(scores)


def count_remaining_team_slots(screenshot, plus_template):
    """只返回空位加号数量；识别失败返回 None。"""
    remaining, _ = inspect_empty_team_slots(screenshot, plus_template)
    return remaining


def is_team_room_ready(screenshot, expected_players, plus_template):
    """按本次参与窗口数判断队伍是否到齐。

    房间最多三个栏位：
    - 本次运行两个窗口：允许恰好一个空位（一个加号）；
    - 本次运行三个窗口：必须没有空位（找不到加号）。
    必须是“恰好”匹配，人数过少或出现未受本次任务控制的额外成员都不放行。
    """
    if expected_players not in (2, 3):
        return False, None, (0.0, 0.0, 0.0)

    remaining, scores = inspect_empty_team_slots(screenshot, plus_template)
    if remaining is None:
        return False, None, scores

    expected_empty_slots = TEAM_CAPACITY - expected_players
    return remaining == expected_empty_slots, remaining, scores

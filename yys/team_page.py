"""组队页面检测：通过三个队伍栏位的金色成员信息条判断实际入队人数。"""
import numpy as np


# 相对于游戏窗口截图的三个队伍栏位横向范围。
# 截图包含模拟器标题栏，因此使用归一化坐标适配不同窗口尺寸。
TEAM_SLOT_X_RANGES = (
    (0.045, 0.265),
    (0.390, 0.620),
    (0.735, 0.985),
)
# 成员信息条位于窗口截图上方约 14%～25% 的区域。
TEAM_SLOT_Y_RANGE = (0.140, 0.255)
# 成员信息条为金棕色横幅；空位背景没有连续的金色横幅。
TEAM_SLOT_GOLD_RATIO_THRESHOLD = 0.08


def detect_occupied_team_slots(screenshot):
    """返回三个队伍栏位的占用状态，顺序为从左到右。

    组队界面中每个已加入成员的栏位顶部都有金棕色信息条，
    空位只显示加号或半透明背景。通过颜色占比检测，避免依赖
    队员头像、昵称或左右站位，适配队长与队员位置互换。
    """
    image = np.asarray(
        screenshot.convert("RGB") if hasattr(screenshot, "convert") else screenshot
    )
    if image.ndim != 3 or image.shape[2] < 3:
        return (False, False, False)

    height, width = image.shape[:2]
    if width < 100 or height < 100:
        return (False, False, False)

    y1 = max(0, min(height, int(height * TEAM_SLOT_Y_RANGE[0])))
    y2 = max(y1 + 1, min(height, int(height * TEAM_SLOT_Y_RANGE[1])))
    occupied = []

    for x_start, x_end in TEAM_SLOT_X_RANGES:
        x1 = max(0, min(width, int(width * x_start)))
        x2 = max(x1 + 1, min(width, int(width * x_end)))
        roi = image[y1:y2, x1:x2, :3].astype(np.int16)

        red = roi[:, :, 0]
        green = roi[:, :, 1]
        blue = roi[:, :, 2]
        # 使用多通道颜色约束，减少木地板、灰色背景和普通高亮文字误判。
        gold_mask = (
            (red > 100)
            & (green > 65)
            & (red > green * 1.05)
            & (green > blue * 1.15)
            & (red > blue * 1.35)
        )
        gold_ratio = float(np.mean(gold_mask)) if gold_mask.size else 0.0
        occupied.append(gold_ratio >= TEAM_SLOT_GOLD_RATIO_THRESHOLD)

    return tuple(occupied)


def is_team_page_fully_occupied(screenshot, expected_players):
    """只有检测到的已占用栏位数与本次组队窗口数完全一致时才放行。"""
    if expected_players not in (2, 3):
        return False, detect_occupied_team_slots(screenshot)

    slots = detect_occupied_team_slots(screenshot)
    return sum(slots) == expected_players, slots

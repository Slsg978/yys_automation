"""结界突破卡片识别与自动挑战工作器。

卡片数量、列数和行数均由截图轮廓实时检测，不假设固定 3x3 布局。
已突破状态根据卡片右上角红色“破”标记区域的红色像素占比识别。
"""
from dataclasses import dataclass
import random
import time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


@dataclass(frozen=True)
class BoundaryCard:
    """一张突破对象卡片在截图中的矩形区域。"""
    x: int
    y: int
    width: int
    height: int
    red_ratio: float
    defeated: bool

    @property
    def center(self):
        return self.x + self.width // 2, self.y + self.height // 2


def _to_rgb_array(screenshot):
    """将 PIL 或 numpy 截图统一转换为 RGB uint8 数组。"""
    if isinstance(screenshot, Image.Image):
        return np.asarray(screenshot.convert("RGB"))
    frame = np.asarray(screenshot)
    if frame.ndim == 2:
        return cv2.cvtColor(frame, cv2.COLOR_GRAY2RGB)
    if frame.shape[2] == 4:
        return cv2.cvtColor(frame, cv2.COLOR_RGBA2RGB)
    return frame.astype(np.uint8, copy=False)


def _intersection_over_union(a, b):
    """计算两个矩形的 IoU，用于去除轮廓产生的重复卡片框。"""
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    x1, y1 = max(ax, bx), max(ay, by)
    x2, y2 = min(ax + aw, bx + bw), min(ay + ah, by + bh)
    intersection = max(0, x2 - x1) * max(0, y2 - y1)
    union = aw * ah + bw * bh - intersection
    return intersection / float(union) if union else 0.0


def _red_marker_ratio(rgb, rect):
    """统计卡片右上角标记区内红色像素比例。

    截图样例中，已突破卡片右上角出现白底红色“破”印章；
    未突破卡片的同一区域只有边角装饰，红色比例明显更低。
    """
    x, y, width, height = rect
    x1 = max(0, x + int(width * 0.69))
    x2 = min(rgb.shape[1], x + int(width * 0.99))
    y1 = max(0, y + int(height * 0.02))
    y2 = min(rgb.shape[0], y + int(height * 0.90))
    patch = rgb[y1:y2, x1:x2]
    if patch.size == 0:
        return 0.0

    hsv = cv2.cvtColor(patch, cv2.COLOR_RGB2HSV)
    hue = hsv[:, :, 0]
    saturation = hsv[:, :, 1]
    value = hsv[:, :, 2]
    red_mask = ((hue <= 12) | (hue >= 168)) & (saturation >= 70) & (value >= 60)
    return float(np.count_nonzero(red_mask)) / float(red_mask.size)


def _sort_row_major(rectangles):
    """按视觉行列排序；行数和每行卡片数量都可以变化。"""
    if not rectangles:
        return []

    heights = [rect[3] for rect in rectangles]
    row_tolerance = max(12.0, float(np.median(heights)) * 0.58)
    by_y = sorted(rectangles, key=lambda r: r[1] + r[3] / 2.0)

    rows = []
    for rect in by_y:
        center_y = rect[1] + rect[3] / 2.0
        if not rows or abs(center_y - rows[-1]["center_y"]) > row_tolerance:
            rows.append({"center_y": center_y, "items": [rect]})
        else:
            row = rows[-1]
            row["items"].append(rect)
            row["center_y"] = sum(
                item[1] + item[3] / 2.0 for item in row["items"]
            ) / len(row["items"])

    ordered = []
    for row in rows:
        ordered.extend(sorted(row["items"], key=lambda r: r[0]))
    return ordered


def detect_cards(screenshot, defeated_red_ratio=0.065):
    """从游戏截图中检测所有卡片，并标注已突破状态。

    通过边缘闭运算连接卡片边框，再筛选符合卡片长宽比的轮廓。
    只按截图比例和轮廓尺寸筛选，不固定卡片总数或网格行列数。
    """
    rgb = _to_rgb_array(screenshot)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    screen_height, screen_width = gray.shape[:2]

    edges = cv2.Canny(gray, 35, 110)
    kernel_width = max(5, int(round(screen_width / 180.0)))
    kernel_height = max(3, int(round(screen_height / 145.0)))
    kernel = cv2.getStructuringElement(
        cv2.MORPH_RECT, (kernel_width, kernel_height)
    )
    connected_edges = cv2.morphologyEx(
        edges, cv2.MORPH_CLOSE, kernel, iterations=2
    )
    contours, _ = cv2.findContours(
        connected_edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE
    )

    candidates = []
    min_width = max(80, int(screen_width * 0.10))
    min_height = max(38, int(screen_height * 0.055))
    for contour in contours:
        x, y, width, height = cv2.boundingRect(contour)
        ratio = width / float(height or 1)

        # 排除顶部标题、底部按钮及整块背景，只保留卡片尺寸范围。
        if width < min_width or height < min_height:
            continue
        if width > screen_width * 0.60 or height > screen_height * 0.30:
            continue
        if not 1.70 <= ratio <= 4.60:
            continue
        if y < screen_height * 0.14 or y + height > screen_height * 0.86:
            continue
        if x < screen_width * 0.04 or x + width > screen_width * 0.96:
            continue
        if width * height < screen_width * screen_height * 0.009:
            continue
        candidates.append((x, y, width, height))

    # 轮廓层级会为同一张卡片产生多个近似矩形，按 IoU 去重。
    candidates.sort(key=lambda rect: rect[2] * rect[3], reverse=True)
    unique_rectangles = []
    for candidate in candidates:
        if all(
            _intersection_over_union(candidate, kept) < 0.62
            for kept in unique_rectangles
        ):
            unique_rectangles.append(candidate)

    ordered = _sort_row_major(unique_rectangles)
    cards = []
    for x, y, width, height in ordered:
        red_ratio = _red_marker_ratio(rgb, (x, y, width, height))
        cards.append(
            BoundaryCard(
                x=x,
                y=y,
                width=width,
                height=height,
                red_ratio=red_ratio,
                defeated=red_ratio >= defeated_red_ratio,
            )
        )
    return cards


class BoundaryBreakthroughWorker:
    """逐个挑战当前突破列表中的未突破对象。"""

    def __init__(self, win, config, controller, matcher, logger, click_lock, shared):
        self.win = win
        self.cfg = config
        self.controller = controller
        self.matcher = matcher
        self.logger = logger
        self.click_lock = click_lock
        self.shared = shared
        self.hwnd = int(win._hWnd)
        self.templates = {}
        self.coordinates = []

    def _bbox(self):
        from .window_manager import window_bbox
        return window_bbox(self.win)

    def _capture(self, bbox):
        from PIL import ImageGrab
        return ImageGrab.grab(bbox=bbox)

    def _click(self, x, y):
        import pyautogui
        from .window_manager import activate_window
        activate_window(self.hwnd, self.logger)
        with self.click_lock:
            pyautogui.moveTo(int(x), int(y), duration=0)
            pyautogui.click()

    def _offset(self, name):
        item = next((row for row in self.coordinates if row.get("name") == name), None)
        if item:
            try:
                x1, x2, y1, y2 = map(int, item["coordinate"].split(","))
                return random.randint(x1, x2), random.randint(y1, y2)
            except (ValueError, KeyError):
                self.logger.warning("坐标配置格式错误：%s", name)
        radius = max(0, int(self.cfg.default_random_offset))
        return random.randint(-radius, radius), random.randint(-radius, radius)

    def _match(self, image_name, screenshot):
        path = Path(self.cfg.image_dir) / image_name
        template = self.templates.get(path)
        if template is None:
            return None
        result = self.matcher.match(screenshot, template)
        if result is None or result.score < self.cfg.match.threshold:
            return None
        return result

    def _wait_and_click(self, image_name, timeout):
        """等待指定按钮出现并点击；超时返回 False，不进行盲点。"""
        deadline = time.monotonic() + timeout
        ox, oy = self._offset(Path(image_name).stem)
        while time.monotonic() < deadline:
            if not self.controller.wait_if_paused():
                return False
            bbox = self._bbox()
            screenshot = self._capture(bbox)
            result = self._match(image_name, screenshot)
            if result is not None:
                left, top, _, _ = bbox
                self.logger.info(
                    "识别到操作按钮 %s score=%.3f", image_name, result.score
                )
                self._click(
                    left + result.center[0] + ox,
                    top + result.center[1] + oy,
                )
                return True
            time.sleep(self.cfg.scan_interval)
        self.logger.error("等待按钮 %s 超时（%.1f 秒）", image_name, timeout)
        return False

    def _wait_battle_return(self):
        """等待结算按钮处理完毕并返回突破列表页面。"""
        timeout = float(self.cfg.boundary_battle_timeout)
        deadline = time.monotonic() + timeout
        start = time.monotonic()
        end_markers = ("shengli_1.png", "shengli_2.png")
        clicked_markers = set()
        saw_result = False

        while time.monotonic() < deadline:
            if not self.controller.wait_if_paused():
                return False

            bbox = self._bbox()
            screenshot = self._capture(bbox)

            # 结算流程可能有多个连续按钮，识别到哪个就点击哪个。
            for marker in end_markers:
                if marker in clicked_markers:
                    continue
                result = self._match(marker, screenshot)
                if result is not None:
                    left, top, _, _ = bbox
                    ox, oy = self._offset(Path(marker).stem)
                    self.logger.info(
                        "识别到结算按钮 %s score=%.3f", marker, result.score
                    )
                    self._click(
                        left + result.center[0] + ox,
                        top + result.center[1] + oy,
                    )
                    clicked_markers.add(marker)
                    saw_result = True
                    time.sleep(self.cfg.click_retry_interval)
                    break

            # 重新检测卡片布局；卡片重新出现且已经离开战斗页面才算返回。
            if saw_result or time.monotonic() - start >= 12.0:
                cards = detect_cards(
                    screenshot, self.cfg.boundary_defeated_red_ratio
                )
                if len(cards) >= 1:
                    self.logger.info("已返回结界突破列表，检测到 %s 张卡片", len(cards))
                    return True

            time.sleep(self.cfg.scan_interval)

        self.logger.error(
            "挑战后未能在 %.1f 秒内识别到结算并返回突破列表",
            timeout,
        )
        return False


    def _detect_character_bars(self, screenshot, side):
        """按阵营血条颜色动态检测角色位置，按屏幕横坐标排序。"""
        rgb = _to_rgb_array(screenshot)
        hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
        if side == "enemy":
            mask = (((hsv[:, :, 0] <= 12) | (hsv[:, :, 0] >= 168))
                    & (hsv[:, :, 1] >= 90) & (hsv[:, :, 2] >= 90))
            y1, y2 = int(rgb.shape[0] * 0.12), int(rgb.shape[0] * 0.58)
        else:
            mask = ((hsv[:, :, 0] >= 8) & (hsv[:, :, 0] <= 38)
                    & (hsv[:, :, 1] >= 80) & (hsv[:, :, 2] >= 100))
            y1, y2 = int(rgb.shape[0] * 0.38), int(rgb.shape[0] * 0.90)
        mask[:y1, :] = 0
        mask[y2:, :] = 0
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (9, 3))
        mask = cv2.morphologyEx(mask.astype(np.uint8) * 255, cv2.MORPH_CLOSE, kernel)
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        bars = []
        h, w = mask.shape
        for contour in contours:
            x, y, bw, bh = cv2.boundingRect(contour)
            if bw < w * 0.035 or bw > w * 0.20 or bh < 3 or bh > 22:
                continue
            if bw / float(max(1, bh)) < 3.0:
                continue
            if any(abs(x - bx) < 10 and abs(y - by) < 8 for bx, by, _, _ in bars):
                continue
            bars.append((x, y, bw, bh))
        return sorted(bars, key=lambda item: item[0])

    def _mark_selected_character(self):
        """点击 UI 选择的单个角色；无法可靠定位时安全停止。"""
        if not getattr(self.cfg, "boundary_mark_enabled", False):
            return True
        side = getattr(self.cfg, "boundary_mark_side", "enemy")
        position = int(getattr(self.cfg, "boundary_mark_position", 1))
        deadline = time.monotonic() + float(getattr(self.cfg, "boundary_mark_timeout", 20.0))
        while time.monotonic() < deadline:
            if not self.controller.wait_if_paused():
                return False
            bbox = self._bbox()
            screenshot = self._capture(bbox)
            bars = self._detect_character_bars(screenshot, side)
            if 1 <= position <= len(bars):
                x, y, width, height = bars[position - 1]
                click_x = bbox[0] + x + width // 2
                click_y = bbox[1] + y + max(28, int(height * 5))
                self.logger.info("标记%s第%s个角色，候选数量=%s，点击=(%s,%s)",
                                 "敌方" if side == "enemy" else "己方",
                                 position, len(bars), click_x, click_y)
                self._click(click_x, click_y)
                time.sleep(0.7)
                return True
            self.logger.info("等待角色血条：side=%s position=%s candidates=%s",
                             side, position, len(bars))
            time.sleep(self.cfg.scan_interval)
        self.logger.error("角色位置识别超时，取消标记，避免盲点")
        return False

    def _load_resources(self):
        image_dir = Path(self.cfg.image_dir)
        if not image_dir.exists():
            raise FileNotFoundError("结界突破模板目录不存在：%s" % image_dir)

        coordinate_file = image_dir / "img.json"
        if coordinate_file.exists():
            import json
            self.coordinates = json.loads(
                coordinate_file.read_text(encoding="utf-8")
            )

        required = (
            "tiaozhan.png",
            "shengli_1.png",
            "shengli_2.png",
        )
        missing = []
        for name in required:
            path = image_dir / name
            if not path.exists():
                missing.append(name)
                continue
            self.templates[path] = self.matcher.load_template(path)

        if missing:
            raise FileNotFoundError(
                "结界突破缺少战斗模板：%s" % ", ".join(missing)
            )

    def run(self):
        """读取突破列表，逐个选择尚未出现红色“破”标记的卡片。"""
        self.logger.info("开始结界突破任务 hwnd=%s", self.hwnd)
        try:
            self._load_resources()
        except Exception as exc:
            self.logger.exception("初始化结界突破资源失败：%s", exc)
            return

        from .window_manager import activate_window
        activate_window(self.hwnd, self.logger)
        time.sleep(0.5)
        completed = 0
        empty_scans = 0

        while self.controller.wait_if_paused() and completed < self.cfg.max_games:
            bbox = self._bbox()
            screenshot = self._capture(bbox)
            cards = detect_cards(
                screenshot, self.cfg.boundary_defeated_red_ratio
            )

            if not cards:
                empty_scans += 1
                if empty_scans >= 10:
                    self.logger.error(
                        "连续 10 次未检测到结界突破卡片，请确认当前处于个人突破列表页面"
                    )
                    return
                time.sleep(self.cfg.scan_interval)
                continue

            empty_scans = 0
            available = [card for card in cards if not card.defeated]
            self.logger.info(
                "当前页面检测到 %s 张卡片，其中未突破 %s 张",
                len(cards), len(available),
            )

            if not available:
                self.logger.info("当前突破列表已没有可挑战目标，任务结束")
                return

            # 动态检测后按从上到下、从左到右选择，不依赖 3x3 行列数。
            target = available[0]
            left, top, _, _ = bbox
            target_x, target_y = target.center
            self.logger.info(
                "挑战目标 #%s：位置=(%s,%s)，卡片大小=%sx%s，红色标记比例=%.3f",
                completed + 1, target_x, target_y,
                target.width, target.height, target.red_ratio,
            )
            self._click(left + target_x, top + target_y)

            # 点卡片后等待阵容/挑战界面的挑战按钮；没有识别到时安全停止。
            if not self._wait_and_click(
                "tiaozhan.png", self.cfg.boundary_challenge_timeout
            ):
                return

            if not self._mark_selected_character():
                self.logger.error("角色标记失败，停止本轮任务")
                return

            if not self._wait_battle_return():
                return

            completed += 1
            self.logger.info(
                "结界突破本次已完成 %s 次（目标上限 %s）",
                completed, self.cfg.max_games,
            )

        self.logger.info("结界突破任务结束，共完成 %s 次挑战", completed)

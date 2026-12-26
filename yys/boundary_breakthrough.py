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

from .paths import writable_path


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
        """返回卡片矩形中心点在当前截图中的坐标。"""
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
    # “破”印章位于卡片右上角；只采样右上区域，避免把卡片
    # 其他位置的红色装饰、头像或文字误判成已突破。
    y1 = max(0, y + int(height * 0.02))
    y2 = min(rgb.shape[0], y + int(height * 0.55))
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
    """联合多尺度边缘和横竖边框线检测列表中的所有卡片。

    不再只依赖一组 Canny 轮廓。不同尺寸的闭运算、水平/垂直边线
    分别生成候选框，再通过重叠率去重，降低窗口缩放和卡片装饰差异
    对识别结果的影响。
    """
    rgb = _to_rgb_array(screenshot)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    screen_height, screen_width = gray.shape[:2]

    blurred = cv2.GaussianBlur(gray, (3, 3), 0)
    edges = cv2.Canny(blurred, 25, 105)

    # 不同尺寸卡片使用不同闭运算核，避免单一核尺寸漏掉细边框。
    edge_maps = []
    for width_ratio, height_ratio in (
        (1.0 / 320.0, 1.0 / 260.0),
        (1.0 / 220.0, 1.0 / 180.0),
        (1.0 / 160.0, 1.0 / 130.0),
    ):
        kernel_width = max(3, int(round(screen_width * width_ratio)))
        kernel_height = max(3, int(round(screen_height * height_ratio)))
        kernel = cv2.getStructuringElement(
            cv2.MORPH_RECT, (kernel_width, kernel_height)
        )
        edge_maps.append(
            cv2.morphologyEx(edges, cv2.MORPH_CLOSE, kernel, iterations=1)
        )

    # 单独提取较长的水平线和垂直线。卡片边框即使被人物/背景纹理打断，
    # 仍有机会通过横竖边线组合恢复矩形轮廓。
    horizontal_length = max(12, screen_width // 36)
    vertical_length = max(8, screen_height // 30)
    horizontal = cv2.morphologyEx(
        edges,
        cv2.MORPH_OPEN,
        cv2.getStructuringElement(
            cv2.MORPH_RECT, (horizontal_length, 1)
        ),
    )
    vertical = cv2.morphologyEx(
        edges,
        cv2.MORPH_OPEN,
        cv2.getStructuringElement(
            cv2.MORPH_RECT, (1, vertical_length)
        ),
    )
    line_map = cv2.dilate(
        cv2.bitwise_or(horizontal, vertical),
        np.ones((3, 3), dtype=np.uint8),
        iterations=1,
    )
    edge_maps.append(line_map)

    # 放宽尺寸/边界限制：原先 10% 屏宽、5.5% 屏高的下限会漏掉
    # 部分分辨率下较小的卡片，4%～14% 区域限制也会漏掉边缘卡片。
    min_width = max(55, int(screen_width * 0.055))
    min_height = max(28, int(screen_height * 0.035))
    max_width = int(screen_width * 0.52)
    max_height = int(screen_height * 0.36)
    min_area = screen_width * screen_height * 0.0025

    candidates = []
    for edge_map in edge_maps:
        contours, _ = cv2.findContours(
            edge_map, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE
        )
        for contour in contours:
            x, y, width, height = cv2.boundingRect(contour)
            ratio = width / float(height or 1)

            if width < min_width or height < min_height:
                continue
            if width > max_width or height > max_height:
                continue
            if not 1.30 <= ratio <= 5.80:
                continue
            if x < 0 or y < screen_height * 0.035:
                continue
            if x + width > screen_width or y + height > screen_height * 0.97:
                continue
            if width * height < min_area:
                continue
            candidates.append((x, y, width, height))

    # 大框优先；IoU 和“交集/较小框面积”双重判重，清理同一张卡片
    # 因外框、内框、边线图而产生的多份候选。
    candidates.sort(key=lambda rect: rect[2] * rect[3], reverse=True)
    unique_rectangles = []
    for candidate in candidates:
        duplicate = False
        for kept in unique_rectangles:
            if _intersection_over_union(candidate, kept) >= 0.48:
                duplicate = True
                break

            cx, cy, cw, ch = candidate
            kx, ky, kw, kh = kept
            intersection = (
                max(0, min(cx + cw, kx + kw) - max(cx, kx))
                * max(0, min(cy + ch, ky + kh) - max(cy, ky))
            )
            smaller_area = min(cw * ch, kw * kh)
            if smaller_area and intersection / float(smaller_area) >= 0.82:
                duplicate = True
                break

        if not duplicate:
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


def _save_detection_debug(screenshot, cards, directory="logs"):
    """保存带检测框和卡片状态的截图，便于定位漏检/误判。"""
    try:
        debug = _to_rgb_array(screenshot).copy()
        for index, card in enumerate(cards, start=1):
            color = (255, 70, 70) if card.defeated else (40, 230, 80)
            cv2.rectangle(
                debug,
                (card.x, card.y),
                (card.x + card.width, card.y + card.height),
                color,
                3,
            )
            label = "%s %s %.3f" % (
                index, "done" if card.defeated else "ready", card.red_ratio
            )
            cv2.putText(
                debug, label, (card.x + 4, max(18, card.y - 6)),
                cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2, cv2.LINE_AA,
            )

        output_dir = writable_path(directory)
        output_dir.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        output = output_dir / ("boundary_detection_%s_%03d.png" % (
            stamp, int(time.time() * 1000) % 1000
        ))
        Image.fromarray(debug).save(output)
        return str(output.resolve())
    except Exception:
        return None


class BoundaryBreakthroughWorker:
    """逐个挑战当前突破列表中的未突破对象。"""

    def __init__(self, win, config, controller, matcher, logger, click_lock, shared):
        """保存窗口、配置、匹配器及线程控制对象，初始化模板缓存。"""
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
        """获取当前游戏窗口在桌面屏幕中的边界坐标。"""
        from .window_manager import window_bbox
        return window_bbox(self.win)

    def _capture(self, bbox):
        """截取指定窗口区域，返回 PIL 图片对象。"""
        from PIL import ImageGrab
        return ImageGrab.grab(bbox=bbox)

    def _click(self, x, y):
        """激活游戏窗口，并在共享点击锁保护下执行鼠标单击。"""
        import pyautogui
        from .window_manager import activate_window
        activate_window(self.hwnd, self.logger)
        with self.click_lock:
            pyautogui.moveTo(int(x), int(y), duration=0)
            pyautogui.click()

    def _mark_task_finished(self):
        """当前窗口完成突破任务后登记；所有窗口都完成后停止整项工作流。"""
        callback = self.shared.get("mark_worker_finished")
        if callback is not None:
            callback(self.hwnd)

    def _offset(self, name):
        """读取指定模板的随机点击偏移；未配置时使用默认偏移范围。"""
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
        """匹配指定模板；匹配分数未达到阈值时返回空值。"""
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
                minimum_cards = max(
                    1, int(getattr(self.cfg, "boundary_min_detected_cards", 3))
                )
                if len(cards) >= minimum_cards:
                    self.logger.info(
                        "已返回结界突破列表，检测到 %s 张卡片（最低要求 %s 张）",
                        len(cards), minimum_cards,
                    )
                    return True

            time.sleep(self.cfg.scan_interval)

        self.logger.error(
            "挑战后未能在 %.1f 秒内识别到结算并返回突破列表",
            timeout,
        )
        return False


    def _mark_selected_character(self):
        """按详情页面固定六人阵型点击角色身体区域，不点击血条或右下角头像。

        坐标为相对于游戏窗口截图的归一化锚点，适配窗口分辨率变化。
        敌方按截图上方六个角色的视觉位置编号；己方按下方六个角色编号。
        """
        if not getattr(self.cfg, "boundary_mark_enabled", False):
            return True

        side = getattr(self.cfg, "boundary_mark_side", "enemy")
        position = int(getattr(self.cfg, "boundary_mark_position", 1))
        if not 1 <= position <= 6:
            self.logger.error("角色编号必须在 1～6 之间，当前=%s", position)
            return False

        # 参考 img/jiejie/详情页面.png 与 标记完成.png 的六人阵型。
        # 每个点落在角色躯干/主体区域，避开头顶血条和屏幕底部头像栏。
        anchors = {
            "enemy": (
                (0.286, 0.337),  # 1：敌方最左
                (0.385, 0.365),  # 2：敌方左中
                (0.493, 0.225),  # 3：敌方中央后排（紫色角色）
                (0.500, 0.365),  # 4：敌方中央前排
                (0.610, 0.365),  # 5：敌方右中
                (0.720, 0.365),  # 6：敌方最右
            ),
            "ally": (
                (0.035, 0.700),  # 1：己方最左
                (0.185, 0.700),  # 2：己方左侧
                (0.365, 0.625),  # 3：己方左中
                (0.490, 0.735),  # 4：己方中央
                (0.635, 0.675),  # 5：己方右中
                (0.805, 0.700),  # 6：己方最右
            ),
        }
        if side not in anchors:
            self.logger.error("未知标记阵营：%s", side)
            return False

        deadline = time.monotonic() + float(
            getattr(self.cfg, "boundary_mark_timeout", 20.0)
        )
        while time.monotonic() < deadline:
            if not self.controller.wait_if_paused():
                return False

            bbox = self._bbox()
            screenshot = self._capture(bbox)
            width, height = screenshot.size
            nx, ny = anchors[side][position - 1]
            click_x = bbox[0] + int(width * nx)
            click_y = bbox[1] + int(height * ny)

            self.logger.info(
                "按六人阵型标记%s第%s号角色，窗口尺寸=%sx%s，点击=(%s,%s)",
                "敌方" if side == "enemy" else "己方",
                position, width, height, click_x, click_y,
            )
            self._click(click_x, click_y)
            time.sleep(0.7)
            return True

        self.logger.error("等待角色标记超时，取消本次标记")
        return False

    def _load_resources(self):
        """读取坐标配置并加载挑战按钮、结算按钮所需的模板图片。"""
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
        insufficient_card_scans = 0
        minimum_cards = max(
            1, int(getattr(self.cfg, "boundary_min_detected_cards", 3))
        )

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

            # 正常个人突破列表至少包含多张卡片。若只识别到一两张，
            # 不立即点击可疑坐标，而是重新截图数次并保存识别框诊断图。
            if len(cards) < minimum_cards:
                insufficient_card_scans += 1
                if insufficient_card_scans == 1:
                    debug_path = _save_detection_debug(screenshot, cards)
                    self.logger.warning(
                        "当前只检测到 %s 张结界卡片，低于最低要求 %s 张；"
                        "暂不点击，已保存诊断截图：%s",
                        len(cards), minimum_cards, debug_path or "保存失败",
                    )
                if insufficient_card_scans >= 5:
                    self.logger.error(
                        "连续 5 次检测到的卡片数量不足（当前 %s 张，最低要求 %s 张），"
                        "为避免误点已停止。请检查 logs 中的 boundary_detection 截图。",
                        len(cards), minimum_cards,
                    )
                    return
                time.sleep(self.cfg.scan_interval)
                continue

            insufficient_card_scans = 0
            available = [card for card in cards if not card.defeated]
            self.logger.info(
                "当前页面检测到 %s 张卡片，其中未突破 %s 张",
                len(cards), len(available),
            )
            for index, card in enumerate(cards, start=1):
                self.logger.info(
                    "卡片#%s：位置=(%s,%s)，尺寸=%sx%s，红色比例=%.4f，状态=%s",
                    index, card.x, card.y, card.width, card.height,
                    card.red_ratio, "已突破" if card.defeated else "未突破",
                )

            if not available:
                self.logger.info("当前突破列表已没有可挑战目标，任务结束")
                self._mark_task_finished()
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
            progress_callback = self.shared.get("progress_callback")
            if progress_callback is not None:
                progress_callback(self.hwnd, completed)

        self.logger.info("结界突破任务结束，共完成 %s 次挑战", completed)
        if completed >= self.cfg.max_games and not self.controller.stopped:
            self._mark_task_finished()

import random
import time
from pathlib import Path
from PIL import ImageGrab, Image
import pyautogui

from .window_manager import activate_window, window_bbox


class WindowWorker:
    """
    单个游戏窗口的工作线程类。
    负责：激活窗口、截图匹配模板、执行点击、统计挑战次数、控制暂停/恢复。
    """

    def __init__(self, win, config, controller, matcher, logger, click_lock, shared):
        """
        初始化窗口工作器。

        参数:
            win: 窗口对象（含 title、_hWnd 等属性）
            config: 全局配置对象
            controller: 暂停/恢复控制器
            matcher: 图像匹配器
            logger: 日志记录器
            click_lock: 多线程共享的点击锁，避免并发点击冲突
            shared: 多线程共享状态字典（含 lock、counts、controllers）
        """
        self.win = win
        self.cfg = config
        self.controller = controller
        self.matcher = matcher
        self.logger = logger
        self.click_lock = click_lock
        self.shared = shared
        self.hwnd = win._hWnd          # 窗口句柄
        self.anchor_center = None      # 锚点图片匹配到的中心坐标（用于后续相对偏移点击）
        self.templates = {}            # 缓存已加载的模板图片，避免重复磁盘 I/O

    def _capture(self, bbox):
        """按指定区域截图并返回 PIL Image 对象。"""
        return ImageGrab.grab(bbox=bbox)

    def _click(self, x, y):
        """
        激活窗口后在指定坐标执行一次点击。
        使用 click_lock 保证多线程下点击操作串行执行。
        """
        activate_window(self.hwnd, self.logger)
        with self.click_lock:
            pyautogui.moveTo(x, y, duration=0)
            pyautogui.click()

    def _process_image(self, bbox, image_path, offset_x, offset_y):
        """
        对单张模板图片执行：截图 → 匹配 → 点击 → 重试验证 → 计数/等待。

        参数:
            bbox: 截图区域 (left, top, right, bottom)
            image_path: 模板图片路径
            offset_x, offset_y: 相对匹配中心的点击偏移量（随机化）
        返回:
            bool: 是否成功匹配并处理
        """
        # 从缓存获取模板；未加载则告警并返回
        template = self.templates.get(image_path)
        if template is None:
            self.logger.warning("模板未加载：%s", image_path)
            return False

        # 截图并在其中匹配模板
        result = self.matcher.match(self._capture(bbox), template)
        if result is None or result.score < self.cfg.match.threshold:
            return False

        # 匹配成功，记录日志（分数与缩放比例）
        self.logger.info(
            "匹配 %s score=%.3f scale=(%.3f, %.3f)",
            image_path.name, result.score, result.scale_x, result.scale_y
        )
        left, top, _, _ = bbox

        # 若当前是锚点图片且尚未记录锚点中心，则记录其绝对坐标
        if image_path.name == self.cfg.anchor_image and self.anchor_center is None:
            cx, cy = result.center
            self.anchor_center = (left + cx, top + cy)

        # 计算点击坐标：有锚点时以锚点中心为基准加偏移，否则以当前匹配中心为基准加偏移
        if self.anchor_center is not None:
            click_x = self.anchor_center[0] + offset_x
            click_y = self.anchor_center[1] + offset_y
        else:
            cx, cy = result.center
            click_x = left + cx + offset_x
            click_y = top + cy + offset_y

        # 点击后重新截图验证；只有目标仍存在时才重试
        for attempt in range(self.cfg.click_retries):
            if not self.controller.wait_if_paused():
                return False
            self._click(click_x, click_y)
            # 锚点图片点击后额外等待，确保界面响应
            if image_path.name == self.cfg.anchor_image:
                time.sleep(self.cfg.click_retry_interval)
            # 重新截图匹配，若目标已消失则跳出重试循环
            check = self.matcher.match(self._capture(bbox), template)
            if check is None or check.score < self.cfg.match.threshold:
                break

        # 如果是锚点图片，说明完成了一次挑战，需要计数并等待
        if image_path.name == self.cfg.anchor_image:
            with self.shared["lock"]:
                count = self.shared["counts"].get(self.hwnd, 0) + 1
                self.shared["counts"][self.hwnd] = count
            self.logger.info("挑战计数 hwnd=%s：%s", self.hwnd, count)

            # 组队模式：暂停所有控制器 → 等待本局时间 → 恢复所有控制器
            if self.cfg.is_team:
                for ctrl in self.shared["controllers"].values():
                    ctrl.pause()
                time.sleep(self.cfg.time_per_game)
                for ctrl in self.shared["controllers"].values():
                    ctrl.resume()
            else:
                # 单人模式：直接等待本局时间
                time.sleep(self.cfg.time_per_game)
        return True

    def run(self):
        """
        主循环：初始化（激活窗口、加载模板与坐标配置）→ 循环扫描模板并处理，
        直到达到挑战上限或被暂停/停止。
        """
        self.logger.info("开始处理窗口 %s hwnd=%s", self.win.title, self.hwnd)

        # 激活窗口并稍作等待，确保窗口处于前台
        activate_window(self.hwnd, self.logger)
        time.sleep(0.5)

        # 检查图片目录是否存在
        image_dir = Path(self.cfg.image_dir)
        if not image_dir.exists():
            self.logger.error("图片目录不存在：%s", image_dir.resolve())
            return

        # 读取坐标配置文件 img.json（可选）
        coordinate_file = image_dir / "img.json"
        if coordinate_file.exists():
            import json
            coordinates = json.loads(coordinate_file.read_text(encoding="utf-8"))
        else:
            coordinates = []
            self.logger.warning("未找到 img.json，将使用默认随机偏移")

        # 收集目录下所有 PNG 模板文件（排序保证顺序稳定）
        image_files = sorted(p for p in image_dir.iterdir() if p.suffix.lower() == ".png")
        if not image_files:
            self.logger.error("图片目录中没有 PNG 模板：%s", image_dir.resolve())
            return

        # 模板只在启动时读取一次，避免每轮扫描重复进行磁盘 I/O 和解码
        for image_path in image_files:
            try:
                self.templates[image_path] = self.matcher.load_template(image_path)
            except Exception as exc:
                self.logger.exception("加载模板失败 %s：%s", image_path, exc)
        # 过滤掉加载失败的模板
        image_files = [p for p in image_files if p in self.templates]
        if not image_files:
            self.logger.error("没有成功加载任何模板")
            return

        self.logger.info("已缓存 %s 张模板图片", len(image_files))

        # 主循环：只要未被暂停/停止且未达挑战上限就持续扫描
        while self.controller.wait_if_paused():
            with self.shared["lock"]:
                games = self.shared["counts"].get(self.hwnd, 0)
            if games >= self.cfg.max_games:
                self.logger.info("窗口 %s 已达到挑战上限 %s", self.hwnd, self.cfg.max_games)
                break

            # 获取当前窗口区域（每轮重新计算，适应窗口移动）
            bbox = window_bbox(self.win)

            # 遍历所有模板图片，逐个尝试匹配
            for image_path in image_files:
                if not self.controller.wait_if_paused():
                    return

                name = image_path.stem
                # 从坐标配置中查找该模板对应的随机偏移范围
                item = next((x for x in coordinates if x.get("name") == name), None)
                if item:
                    try:
                        # 配置格式："x1,x2,y1,y2"
                        x1, x2, y1, y2 = map(int, item["coordinate"].split(","))
                        ox, oy = random.randint(x1, x2), random.randint(y1, y2)
                    except (ValueError, KeyError):
                        self.logger.warning("坐标配置格式错误：%s", name)
                        ox = oy = 0
                else:
                    # 未配置则使用默认随机偏移范围
                    ox = random.randint(-self.cfg.default_random_offset, self.cfg.default_random_offset)
                    oy = random.randint(-self.cfg.default_random_offset, self.cfg.default_random_offset)

                # 处理当前模板图片
                self._process_image(bbox, image_path, ox, oy)
                # 每次扫描后休眠，避免 CPU 占用过高
                time.sleep(self.cfg.scan_interval)
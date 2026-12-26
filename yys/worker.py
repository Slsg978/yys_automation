"""普通任务工作线程：负责图片模板扫描、窗口点击和组队轮次配合。"""
import random
import time
from pathlib import Path
from PIL import ImageGrab
import pyautogui

from .team_page import is_team_page_fully_occupied
from .window_manager import activate_window, window_bbox


class WindowWorker:
    """单窗口任务线程；组队模式通过 TeamCoordinator 同步每轮挑战。"""

    def __init__(self, win, config, controller, matcher, logger, click_lock, shared):
        """初始化当前窗口任务，并接收共享状态、鼠标锁和组队协调器。"""
        self.win = win
        self.cfg = config
        self.controller = controller
        self.matcher = matcher
        self.logger = logger
        self.click_lock = click_lock
        self.shared = shared
        self.hwnd = int(win._hWnd)
        self.anchor_center = None
        self.templates = {}
        self.coordinates = []
        self.team_coordinator = shared.get("team_coordinator")
        self._last_team_status_log = 0.0

    def _capture(self, bbox):
        """按指定屏幕坐标截取游戏窗口，供后续模板匹配使用。"""
        return ImageGrab.grab(bbox=bbox)

    def _click(self, x, y):
        """激活当前游戏窗口，并在共享点击锁内移动鼠标和单击。"""
        activate_window(self.hwnd, self.logger)
        with self.click_lock:
            pyautogui.moveTo(x, y, duration=0)
            pyautogui.click()

    def _random_offset(self, name):
        """读取 img.json 中当前模板的随机点击偏移量。"""
        item = next((row for row in self.coordinates if row.get("name") == name), None)
        if item:
            try:
                x1, x2, y1, y2 = map(int, item["coordinate"].split(","))
                return random.randint(x1, x2), random.randint(y1, y2)
            except (ValueError, KeyError):
                self.logger.warning("坐标配置格式错误：%s", name)
                return 0, 0
        offset = self.cfg.default_random_offset
        return random.randint(-offset, offset), random.randint(-offset, offset)

    def _stop_team_workers(self, reason):
        """组队同步失败时中止协调器并停止所有参与窗口，避免状态不一致。"""
        if self.team_coordinator:
            self.team_coordinator.abort(reason)
        for controller in self.shared["controllers"].values():
            controller.stop()
        self.logger.error("组队流程中止：%s", reason)

    def _increment_game_count(self):
        """增加当前窗口的挑战轮数，并将最新进度通知图形界面。"""
        with self.shared["lock"]:
            count = self.shared["counts"].get(self.hwnd, 0) + 1
            self.shared["counts"][self.hwnd] = count
        self.logger.info("挑战计数 hwnd=%s：%s", self.hwnd, count)
        progress_callback = self.shared.get("progress_callback")
        if progress_callback is not None:
            progress_callback(self.hwnd, count)

    def _click_team_challenge(self):
        """全员准备后由队长重新识别挑战按钮、点击最新坐标并通知其他窗口。"""
        anchor_path = Path(self.cfg.image_dir) / self.cfg.anchor_image
        template = self.templates.get(anchor_path)
        if template is None:
            self._stop_team_workers("队长找不到挑战模板：%s" % anchor_path)
            return False

        offset_x, offset_y = self._random_offset(anchor_path.stem)
        deadline = time.monotonic() + self.cfg.team_ready_timeout

        while time.monotonic() < deadline:
            if not self.controller.wait_if_paused():
                self._stop_team_workers("队长在发起挑战前已停止")
                return False

            bbox = window_bbox(self.win)
            screenshot = self._capture(bbox)
            result = self.matcher.match(screenshot, template)
            if result is not None and result.score >= self.cfg.match.threshold:
                # 进入同步屏障后再次确认所有队伍栏位仍然有人，防止队员离队后误开局。
                expected_players = len(self.team_coordinator.participants)
                full, slots = is_team_page_fully_occupied(screenshot, expected_players)
                if not full:
                    self._stop_team_workers(
                        "全员准备后队伍人数发生变化，检测栏位=%s，要求人数=%s；为避免误开局已停止"
                        % (slots, expected_players)
                    )
                    return False

                left, top, _, _ = bbox
                click_x = left + result.center[0] + offset_x
                click_y = top + result.center[1] + offset_y

                for _ in range(self.cfg.click_retries):
                    if not self.controller.wait_if_paused():
                        self._stop_team_workers("队长点击挑战时任务已停止")
                        return False
                    self._click(click_x, click_y)
                    time.sleep(self.cfg.click_retry_interval)
                    check_bbox = window_bbox(self.win)
                    check_screen = self._capture(check_bbox)
                    check = self.matcher.match(check_screen, template)
                    if check is not None and check.score >= self.cfg.match.threshold:
                        still_full, current_slots = is_team_page_fully_occupied(
                            check_screen, expected_players
                        )
                        if not still_full:
                            self._stop_team_workers(
                                "点击挑战前检测到队员离开组队页面，栏位=%s；已取消开局"
                                % (current_slots,)
                            )
                            return False
                    if check is None or check.score < self.cfg.match.threshold:
                        break

                if not self.team_coordinator.mark_started(self.hwnd):
                    self._stop_team_workers(
                        self.team_coordinator.abort_reason or "队长开局同步失败"
                    )
                    return False
                self.logger.info(
                    "队长 hwnd=%s 已发起第 %s 轮挑战",
                    self.hwnd, self.team_coordinator.round_number,
                )
                return True

            time.sleep(self.cfg.scan_interval)

        self._stop_team_workers(
            "全员准备后，队长在 %.1f 秒内未找到挑战按钮 %s"
            % (self.cfg.team_ready_timeout, self.cfg.anchor_image)
        )
        return False

    def _process_team_ready(self):
        """当前窗口识别到准备标识后登记状态，并等待队长统一发起挑战。"""
        if self.team_coordinator is None:
            self._stop_team_workers("组队协调器未初始化")
            return False

        self.logger.info("窗口 hwnd=%s 已准备，等待其他窗口", self.hwnd)
        ready = self.team_coordinator.wait_until_start(
            self.hwnd, is_stopped=lambda: self.controller.stopped
        )
        if not ready:
            self._stop_team_workers(
                self.team_coordinator.abort_reason or "等待全员准备失败"
            )
            return False

        if self.hwnd == self.team_coordinator.leader_hwnd:
            if not self._click_team_challenge():
                return False

        self._increment_game_count()
        return True

    def _process_image(self, bbox, image_path, offset_x, offset_y):
        """处理一次模板匹配结果，并按普通任务或组队模式执行点击和同步。"""
        template = self.templates.get(image_path)
        if template is None:
            self.logger.warning("模板未加载：%s", image_path)
            return False

        screenshot = self._capture(bbox)
        result = self.matcher.match(screenshot, template)
        if result is None or result.score < self.cfg.match.threshold:
            return False

        self.logger.info(
            "匹配 %s score=%.3f scale=(%.3f, %.3f)",
            image_path.name, result.score, result.scale_x, result.scale_y,
        )

        if self.cfg.is_team and image_path.name == self.cfg.team_ready_image:
            # 挑战按钮只代表当前窗口看到了组队界面，还必须确认所有成员栏位均已占用。
            expected_players = len(self.team_coordinator.participants)
            full, slots = is_team_page_fully_occupied(screenshot, expected_players)
            if not full:
                now = time.monotonic()
                if now - self._last_team_status_log >= 3.0:
                    self.logger.info(
                        "窗口 hwnd=%s 已看到挑战按钮，但队伍尚未满员：已占用栏位=%s，"
                        "当前人数=%s/%s；继续等待队友进入组队页面",
                        self.hwnd, slots, sum(slots), expected_players,
                    )
                    self._last_team_status_log = now
                return False
            self.logger.info(
                "窗口 hwnd=%s 检测到组队页面满员：栏位=%s，人数=%s/%s",
                self.hwnd, slots, sum(slots), expected_players,
            )
            return self._process_team_ready()

        # 组队挑战由队长在全员准备屏障后统一点击，禁止各窗口自行点击。
        if self.cfg.is_team and image_path.name == self.cfg.anchor_image:
            return False

        left, top, _, _ = bbox
        if image_path.name == self.cfg.anchor_image and self.anchor_center is None:
            cx, cy = result.center
            self.anchor_center = (left + cx, top + cy)

        if self.anchor_center is not None:
            click_x = self.anchor_center[0] + offset_x
            click_y = self.anchor_center[1] + offset_y
        else:
            cx, cy = result.center
            click_x = left + cx + offset_x
            click_y = top + cy + offset_y

        for _ in range(self.cfg.click_retries):
            if not self.controller.wait_if_paused():
                return False
            self._click(click_x, click_y)
            check = self.matcher.match(self._capture(window_bbox(self.win)), template)
            if check is None or check.score < self.cfg.match.threshold:
                break

        if self.cfg.is_team and image_path.name == self.cfg.team_finish_image:
            completed = self.team_coordinator.complete_round(
                self.hwnd, is_stopped=lambda: self.controller.stopped
            )
            if not completed:
                self._stop_team_workers(
                    self.team_coordinator.abort_reason or "等待全员完成本轮失败"
                )
                return False
            # 计数在队长开局时已由每个窗口各自增加；最后一轮完成后，
            # 所有线程都从 complete_round 返回，因此此处可以一致停止，
            # 避免 max_games 达到上限后误触发下一轮。
            with self.shared["lock"]:
                completed_games = self.shared["counts"].get(self.hwnd, 0)
            if completed_games >= self.cfg.max_games:
                self.logger.info(
                    "窗口 hwnd=%s 已完成最大挑战次数 %s，组队任务正常结束",
                    self.hwnd, self.cfg.max_games,
                )
                for controller in self.shared["controllers"].values():
                    controller.stop()
                return True

            self.logger.info(
                "第 %s 轮已由所有窗口完成，允许进入下一轮",
                self.team_coordinator.round_number - 1,
            )

        if not self.cfg.is_team and image_path.name == self.cfg.anchor_image:
            self._increment_game_count()
            time.sleep(self.cfg.time_per_game)

        return True

    def run(self):
        """加载模板并循环扫描，直到达到次数上限或收到停止信号。"""
        self.logger.info("开始处理窗口 %s hwnd=%s", self.win.title, self.hwnd)
        activate_window(self.hwnd, self.logger)
        time.sleep(0.5)

        image_dir = Path(self.cfg.image_dir)
        if not image_dir.exists():
            self.logger.error("图片目录不存在：%s", image_dir.resolve())
            if self.cfg.is_team:
                self._stop_team_workers("图片目录不存在：%s" % image_dir)
            return

        coordinate_file = image_dir / "img.json"
        if coordinate_file.exists():
            import json
            self.coordinates = json.loads(coordinate_file.read_text(encoding="utf-8"))
        else:
            self.logger.warning("未找到 img.json，将使用默认随机偏移")

        image_files = sorted(
            path for path in image_dir.iterdir() if path.suffix.lower() == ".png"
        )
        if self.cfg.is_team:
            # 组队流程只需要准备/挑战按钮和战斗结束模板。
            # 目录中的侧边栏、活动图标等图片在组队大厅也可能出现，不能当作点击目标。
            team_image_names = {
                self.cfg.team_ready_image,
                self.cfg.anchor_image,
                self.cfg.team_finish_image,
            }
            image_files = [
                path for path in image_files if path.name in team_image_names
            ]
            self.logger.info("组队模式仅扫描必要模板：%s", sorted(team_image_names))
        if not image_files:
            self.logger.error("图片目录中没有 PNG 模板：%s", image_dir.resolve())
            if self.cfg.is_team:
                self._stop_team_workers("图片目录中没有 PNG 模板")
            return

        for image_path in image_files:
            try:
                self.templates[image_path] = self.matcher.load_template(image_path)
            except Exception as exc:
                self.logger.exception("加载模板失败 %s：%s", image_path, exc)

        image_files = [path for path in image_files if path in self.templates]
        if not image_files:
            self.logger.error("没有成功加载任何模板")
            if self.cfg.is_team:
                self._stop_team_workers("没有成功加载任何模板")
            return

        if self.cfg.is_team:
            required = {
                self.cfg.team_ready_image,
                self.cfg.anchor_image,
                self.cfg.team_finish_image,
            }
            available = {path.name for path in image_files}
            missing = sorted(required - available)
            if missing:
                self._stop_team_workers(
                    "组队模式缺少必要模板：%s（请检查 image_dir 和配置）" % missing
                )
                return

        self.logger.info("已缓存 %s 张模板图片", len(image_files))

        while self.controller.wait_if_paused():
            if self.cfg.is_team and self.team_coordinator.aborted:
                self._stop_team_workers(
                    self.team_coordinator.abort_reason or "组队协调器已中止"
                )
                return

            with self.shared["lock"]:
                games = self.shared["counts"].get(self.hwnd, 0)
            if games >= self.cfg.max_games:
                self.logger.info(
                    "窗口 %s 已达到挑战上限 %s", self.hwnd, self.cfg.max_games
                )
                break

            bbox = window_bbox(self.win)
            for image_path in image_files:
                if not self.controller.wait_if_paused():
                    return

                offset_x, offset_y = self._random_offset(image_path.stem)
                self._process_image(bbox, image_path, offset_x, offset_y)

                if self.controller.stopped:
                    return
                time.sleep(self.cfg.scan_interval)

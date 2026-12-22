import threading
import time
import keyboard

from .config import AppConfig
from .controller import ThreadController
from .logger import setup_logger
from .matcher import MultiScaleMatcher
from .team import TeamCoordinator
from .window_manager import find_windows
from .worker import WindowWorker


def _keyboard_listener(controllers, logger, stop_event):
    """全局快捷键：P 暂停、R 恢复、Q 停止所有窗口。"""
    logger.info("快捷键：P 暂停，R 恢复，Q 退出")
    while not stop_event.is_set():
        try:
            if keyboard.is_pressed("q"):
                logger.info("收到 Q，停止所有任务")
                stop_event.set()
                for controller in controllers.values():
                    controller.stop()
                return
            if keyboard.is_pressed("p"):
                for controller in controllers.values():
                    controller.pause()
                logger.info("已暂停")
                time.sleep(0.5)
            elif keyboard.is_pressed("r"):
                for controller in controllers.values():
                    controller.resume()
                logger.info("已恢复")
                time.sleep(0.5)
        except Exception as exc:
            logger.warning("键盘监听异常：%s", exc)
            time.sleep(1)
        time.sleep(0.1)


def main():
    """加载配置、检查窗口、创建工作线程并等待所有任务结束。"""
    cfg = AppConfig.load()
    logger = setup_logger()

    windows = find_windows(cfg.window_titles, logger)
    if not windows:
        logger.error("没有找到可处理的窗口，程序退出。")
        return

    # 固定排序，确保 team_leader_index 对应的窗口不随枚举顺序变化。
    windows = sorted(windows, key=lambda win: int(win._hWnd))

    if cfg.is_team:
        # 组队只接受 2 或 3 个窗口；其余数量立即退出，防止永远等不到队友。
        if len(windows) not in (2, 3):
            logger.error(
                "组队模式只支持 2 或 3 个窗口，当前检测到 %s 个，程序退出。",
                len(windows),
            )
            return
        if not 0 <= cfg.team_leader_index < len(windows):
            logger.error(
                "team_leader_index=%s 无效；当前窗口数量=%s，有效索引为 0 到 %s。",
                cfg.team_leader_index, len(windows), len(windows) - 1,
            )
            return

    controllers = {win._hWnd: ThreadController() for win in windows}
    shared = {"lock": threading.Lock(), "counts": {}, "controllers": controllers}

    if cfg.is_team:
        leader_hwnd = int(windows[cfg.team_leader_index]._hWnd)
        try:
            shared["team_coordinator"] = TeamCoordinator(
                participants=[int(win._hWnd) for win in windows],
                leader_hwnd=leader_hwnd,
                ready_timeout=cfg.team_ready_timeout,
                round_timeout=cfg.team_round_timeout,
            )
        except ValueError as exc:
            logger.error("组队配置错误：%s", exc)
            return
        logger.info(
            "组队模式：%s 个窗口，队长 hwnd=%s，准备标识=%s，结束标识=%s",
            len(windows), leader_hwnd, cfg.team_ready_image, cfg.team_finish_image,
        )

    matcher = MultiScaleMatcher(cfg.match)
    click_lock = threading.Lock()
    stop_event = threading.Event()
    listener = threading.Thread(
        target=_keyboard_listener,
        args=(controllers, logger, stop_event),
        name="KeyboardListener",
        daemon=True,
    )
    listener.start()

    threads = []
    try:
        for win in windows:
            worker = WindowWorker(
                win, cfg, controllers[win._hWnd], matcher, logger, click_lock, shared
            )
            thread = threading.Thread(
                target=worker.run, name="Window-%s" % win._hWnd
            )
            thread.start()
            threads.append(thread)
            time.sleep(0.5)

        for thread in threads:
            thread.join()
    except KeyboardInterrupt:
        logger.info("收到 Ctrl+C，停止任务")
    finally:
        stop_event.set()
        for controller in controllers.values():
            controller.stop()
        logger.info("所有任务结束")


if __name__ == "__main__":
    main()

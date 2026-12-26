"""应用任务入口：负责窗口发现、工作线程启动和外部控制信号管理。"""
import threading
import time
import keyboard

from .boundary_breakthrough import BoundaryBreakthroughWorker
from .config import AppConfig
from .controller import ThreadController
from .logger import setup_logger
from .matcher import MultiScaleMatcher
from .team import TeamCoordinator
from .window_manager import find_windows
from .worker import WindowWorker


def _keyboard_listener(controllers, logger, stop_event, external_stop_event=None):
    """全局快捷键：P 暂停、R 恢复、Q 停止所有窗口。"""
    logger.info("快捷键：P 暂停，R 恢复，Q 退出")
    while not stop_event.is_set():
        try:
            if keyboard.is_pressed("q"):
                logger.info("收到 Q，停止所有任务")
                stop_event.set()
                if external_stop_event is not None:
                    external_stop_event.set()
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


def main(
    config=None,
    external_stop_event=None,
    external_pause_event=None,
    ui_log_handler=None,
    progress_callback=None,
):
    """运行任务。

    config 可由图形启动器传入；external_stop_event 用于接收 UI 的停止命令。
    """
    cfg = config or AppConfig.load()
    logger = setup_logger()
    if ui_log_handler is not None and ui_log_handler not in logger.handlers:
        logger.addHandler(ui_log_handler)

    if cfg.task_mode == "boundary_breakthrough" and cfg.is_team:
        logger.error("结界突破模式暂不支持组队同步，请在界面中关闭组队模式。")
        return False

    windows = find_windows(cfg.window_titles, logger)
    if not windows:
        logger.error("没有找到可处理的窗口，程序退出。")
        return False

    windows = sorted(windows, key=lambda win: int(win._hWnd))
    if cfg.is_team:
        if len(windows) not in (2, 3):
            logger.error(
                "组队模式只支持 2 或 3 个窗口，当前检测到 %s 个，程序退出。",
                len(windows),
            )
            return False
        if not 0 <= cfg.team_leader_index < len(windows):
            logger.error(
                "team_leader_index=%s 无效；当前窗口数量=%s，有效索引为 0 到 %s。",
                cfg.team_leader_index, len(windows), len(windows) - 1,
            )
            return False

    controllers = {win._hWnd: ThreadController() for win in windows}
    stop_event = threading.Event()
    completion_event = threading.Event()
    monitor_stop_event = threading.Event()

    shared = {
        "lock": threading.Lock(),
        "counts": {},
        "controllers": controllers,
        "progress_callback": progress_callback,
        "finished_workers": set(),
    }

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
            return False
        logger.info(
            "组队模式：%s 个窗口，队长 hwnd=%s，准备标识=%s，结束标识=%s",
            len(windows), leader_hwnd, cfg.team_ready_image, cfg.team_finish_image,
        )

    # 工作流完成只停止当前任务的模拟器线程，不设置 UI 队列的 external_stop_event，
    # 因此 UI 仍可以继续执行用户排在后面的任务。
    def stop_all_workers(reason, completed=False):
        """统一停止本次任务的所有窗口；成功结束与异常中止分开记录。"""
        coordinator = shared.get("team_coordinator")
        if completed:
            completion_event.set()
            logger.info("工作流完成：%s；正在停止所有窗口", reason)
        else:
            if coordinator is not None:
                coordinator.abort(reason)
            logger.error("工作流中止：%s", reason)

        stop_event.set()
        for worker_controller in controllers.values():
            worker_controller.stop()

    def mark_worker_finished(hwnd):
        """记录窗口已完成任务；仅当所有窗口完成后才停止整项工作流。"""
        with shared["lock"]:
            shared["finished_workers"].add(int(hwnd))
            finished = len(shared["finished_workers"])
            total = len(controllers)

        logger.info(
            "窗口 hwnd=%s 已完成本窗口任务（%s/%s）",
            hwnd, finished, total,
        )
        if finished >= total:
            stop_all_workers(
                "所有 %s 个窗口均完成设定挑战次数" % total,
                completed=True,
            )

    shared["stop_all_workers"] = stop_all_workers
    shared["mark_worker_finished"] = mark_worker_finished

    matcher = MultiScaleMatcher(cfg.match)
    click_lock = threading.Lock()

    listener = threading.Thread(
        target=_keyboard_listener,
        args=(controllers, logger, stop_event, external_stop_event),
        name="KeyboardListener",
        daemon=True,
    )
    listener.start()

    # UI 停止时，统一唤醒并停止全部工作线程。
    def monitor_external_controls():
        """监控图形界面传入的暂停和停止事件，并同步控制所有窗口线程。"""
        paused = False
        while not monitor_stop_event.wait(0.1):
            if external_stop_event is not None and external_stop_event.is_set():
                stop_event.set()
                coordinator = shared.get("team_coordinator")
                if coordinator is not None:
                    coordinator.abort("用户从图形界面停止任务")
                for controller in controllers.values():
                    controller.stop()
                return

            requested_pause = (
                external_pause_event is not None and external_pause_event.is_set()
            )
            if requested_pause != paused:
                for controller in controllers.values():
                    if requested_pause:
                        controller.pause()
                    else:
                        controller.resume()
                paused = requested_pause
                logger.info("收到图形界面暂停命令" if paused else "收到图形界面继续命令")

    monitor = threading.Thread(
        target=monitor_external_controls, name="UiControlMonitor", daemon=True
    )
    monitor.start()

    threads = []
    worker_errors = []
    task_successful = False

    def run_worker(worker):
        """捕获后台工作线程异常，并停止同一工作流中的其他窗口。"""
        try:
            worker.run()
        except Exception as exc:
            worker_errors.append(exc)
            logger.exception("工作线程执行异常：%s", exc)
            stop_all_workers("工作线程执行异常：%s" % exc, completed=False)

    worker_class = (
        BoundaryBreakthroughWorker
        if cfg.task_mode == "boundary_breakthrough"
        else WindowWorker
    )
    try:
        for win in windows:
            worker = worker_class(
                win, cfg, controllers[win._hWnd], matcher, logger, click_lock, shared
            )
            thread = threading.Thread(
                target=run_worker, args=(worker,), name="Window-%s" % win._hWnd
            )
            thread.start()
            threads.append(thread)
            time.sleep(0.5)

        for thread in threads:
            thread.join()
        coordinator = shared.get("team_coordinator")
        user_stopped = (
            external_stop_event is not None and external_stop_event.is_set()
        )
        task_successful = (
            completion_event.is_set()
            or (
                not stop_event.is_set()
                and not user_stopped
                and not worker_errors
                and (coordinator is None or not coordinator.aborted)
            )
        )
    except KeyboardInterrupt:
        logger.info("收到 Ctrl+C，停止任务")
    finally:
        stop_event.set()
        monitor_stop_event.set()
        for controller in controllers.values():
            controller.stop()
        logger.info("所有任务结束")

    return task_successful


if __name__ == "__main__":
    main()

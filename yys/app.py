import threading
import time
import keyboard

from .config import AppConfig
from .controller import ThreadController
from .logger import setup_logger
from .matcher import MultiScaleMatcher
from .window_manager import find_windows
from .worker import WindowWorker


def _keyboard_listener(controllers, logger, stop_event):
    """
    全局键盘快捷键监听线程。

    快捷键:
        P: 暂停所有窗口控制器
        R: 恢复所有窗口控制器
        Q: 停止所有任务并退出监听

    参数:
        controllers: {hwnd: ThreadController} 字典
        logger: 日志记录器
        stop_event: threading.Event，置位后监听线程退出
    """
    logger.info("快捷键：P 暂停，R 恢复，Q 退出")
    while not stop_event.is_set():
        try:
            # 按下 Q：置位停止事件，通知所有控制器停止，然后退出监听
            if keyboard.is_pressed("q"):
                logger.info("收到 Q，停止所有任务")
                stop_event.set()
                for c in controllers.values():
                    c.stop()
                return

            # 按下 P：暂停所有控制器（sleep 防抖，避免重复触发）
            if keyboard.is_pressed("p"):
                for c in controllers.values():
                    c.pause()
                logger.info("已暂停")
                time.sleep(0.5)

            # 按下 R：恢复所有控制器（sleep 防抖，避免重复触发）
            elif keyboard.is_pressed("r"):
                for c in controllers.values():
                    c.resume()
                logger.info("已恢复")
                time.sleep(0.5)
        except Exception as exc:
            # 键盘监听异常不应导致程序崩溃，记录后稍作等待继续
            logger.warning("键盘监听异常：%s", exc)
            time.sleep(1)
        time.sleep(0.1)  # 轮询间隔，降低 CPU 占用


def main():
    """
    程序入口：加载配置 → 查找窗口 → 启动键盘监听 → 为每个窗口启动工作线程 → 等待结束。
    """
    # 加载配置与日志
    cfg = AppConfig.load()
    logger = setup_logger()

    # 查找所有匹配标题的游戏窗口
    windows = find_windows(cfg.window_titles, logger)
    if not windows:
        logger.error("没有找到可处理的窗口，程序退出。")
        return

    # 为每个窗口创建独立的控制器（暂停/恢复/停止）
    controllers = {w._hWnd: ThreadController() for w in windows}

    # 多线程共享状态：锁、各窗口挑战计数、控制器字典
    shared = {"lock": threading.Lock(), "counts": {}, "controllers": controllers}

    # 匹配器全局共享（无状态，可多线程复用）
    matcher = MultiScaleMatcher(cfg.match)

    # 点击锁：保证多窗口并发时点击操作串行化，避免鼠标冲突
    click_lock = threading.Lock()

    # 全局停止事件，供键盘监听与主线程协同
    stop_event = threading.Event()

    # 启动键盘监听线程（daemon=True，主线程退出时自动结束）
    listener = threading.Thread(
        target=_keyboard_listener,
        args=(controllers, logger, stop_event),
        name="KeyboardListener",
        daemon=True
    )
    listener.start()

    # 为每个窗口启动一个工作线程
    threads = []
    for win in windows:
        worker = WindowWorker(win, cfg, controllers[win._hWnd], matcher, logger, click_lock, shared)
        thread = threading.Thread(target=worker.run, name=f"Window-{win._hWnd}")
        thread.start()
        threads.append(thread)
        time.sleep(0.5)  # 错峰启动，避免多窗口同时操作导致资源争抢

    try:
        # 等待所有工作线程结束
        for thread in threads:
            thread.join()
    except KeyboardInterrupt:
        # 支持 Ctrl+C 中断
        logger.info("收到 Ctrl+C，停止任务")
    finally:
        # 无论正常结束还是异常中断，都通知所有控制器停止并置位停止事件
        stop_event.set()
        for controller in controllers.values():
            controller.stop()
        logger.info("所有任务结束")


if __name__ == "__main__":
    main()
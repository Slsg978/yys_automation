
import logging
from pathlib import Path

from .paths import writable_path


def setup_logger(log_file="logs/clicker.log"):
    log_file = writable_path(log_file)
    Path(log_file).parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("yys")
    logger.setLevel(logging.INFO)
    # 队列中每个任务都会重新初始化文件日志；关闭旧文件句柄，
    # 但保留 UI 的队列日志 handler，由 app.main 再次挂载。
    for old_handler in logger.handlers[:]:
        logger.removeHandler(old_handler)
        if not getattr(old_handler, "_preserve_on_reset", False):
            old_handler.close()
    fmt = logging.Formatter("%(asctime)s [%(threadName)s] %(levelname)s: %(message)s", "%H:%M:%S")
    file_handler = logging.FileHandler(log_file, mode="a", encoding="utf-8")
    stream_handler = logging.StreamHandler()
    file_handler.setFormatter(fmt)
    stream_handler.setFormatter(fmt)
    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)
    return logger

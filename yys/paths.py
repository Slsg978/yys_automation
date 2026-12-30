"""统一处理源码运行和 PyInstaller 打包后的资源、配置及日志路径。"""
from pathlib import Path
import sys


def resource_root():
    """返回只读资源根目录，打包后指向 PyInstaller 解包目录。"""
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent.parent


def writable_root():
    """返回可写目录；打包后使用 exe 所在目录保存配置和日志。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def resource_path(path):
    """解析图片模板等资源路径，优先使用打包时携带的资源目录。"""
    candidate = Path(path)
    if candidate.is_absolute():
        return candidate

    # 优先查找 PyInstaller 资源目录中的文件。
    bundled = resource_root() / candidate
    if bundled.exists():
        return bundled

    # 兼容用户从项目目录或其他工作目录启动源码程序的情况。
    current = Path.cwd() / candidate
    if current.exists():
        return current

    return bundled


def writable_path(path):
    """解析配置、日志和输出路径；打包后统一放在 exe 同级目录。"""
    candidate = Path(path)
    if candidate.is_absolute():
        return candidate
    return writable_root() / candidate

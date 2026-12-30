"""程序入口：默认打开功能选择 UI；使用 --headless 可按 config.json 直接运行。"""
import os
import sys
from pathlib import Path

# 打包为 exe 后将工作目录定位到 exe 同级目录，使 config.json 和 logs 可读写。
if getattr(sys, "frozen", False):
    os.chdir(Path(sys.executable).resolve().parent)

from yys.app import main


if __name__ == "__main__":
    if "--headless" in sys.argv:
        main()
    else:
        from yys.ui import launch_ui
        launch_ui()

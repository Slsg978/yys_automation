"""程序入口：默认打开功能选择 UI；使用 --headless 可按 config.json 直接运行。"""
import sys

from yys.app import main


if __name__ == "__main__":
    if "--headless" in sys.argv:
        main()
    else:
        from yys.ui import launch_ui
        launch_ui()

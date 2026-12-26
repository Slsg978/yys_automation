# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 目录式打包配置：配置文件与 exe 同级，图片模板随程序一起打包。"""
from pathlib import Path

# 以 spec 文件所在目录作为项目根目录，保证从任意工作目录打包都能找到资源。
ROOT = Path(SPECPATH).resolve()

# 需要随 exe 一起发布的全部任务图片目录。
IMAGE_DIRS = (
    "huodong",
    "jiejie",
    "yuanyehuo",
    "yuhun",
    "yuling",
    "team",
)

# 将图片模板目录加入打包数据，运行时由路径工具定位。
datas = [
    (str(ROOT / "img" / folder), str(Path("img") / folder))
    for folder in IMAGE_DIRS
]

# 部分依赖通过动态导入加载，显式声明以避免打包后缺少模块。
hiddenimports = [
    "cv2",
    "numpy",
    "PIL",
    "PIL.Image",
    "PIL.ImageGrab",
    "pyautogui",
    "pyscreeze",
    "pygetwindow",
    "keyboard",
    "win32api",
    "win32con",
    "win32gui",
    "win32timezone",
]

# 分析入口文件及依赖，收集 Python 模块、二进制库和资源文件。
a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)

# 将纯 Python 模块打包成 PYZ 归档。
pyz = PYZ(a.pure)

# 生成无控制台窗口的图形程序启动文件。
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="YysAutomation",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
)

# 收集 exe、运行库和图片资源，生成可整体分发的目录。
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="YysAutomation",
)

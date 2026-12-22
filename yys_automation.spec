# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller onedir build: keep editable config beside EXE and bundle image assets."""
from pathlib import Path

ROOT = Path(SPECPATH).resolve()

IMAGE_DIRS = (
    "huodong",
    "jiejie",
    "yuanyehuo",
    "yuhun",
    "yuling",
)

datas = [
    (str(ROOT / "img" / folder), str(Path("img") / folder))
    for folder in IMAGE_DIRS
]

hiddenimports = [
    "cv2",
    "numpy",
    "PIL",
    "PIL.Image",
    "PIL.ImageGrab",
    "PIL._tkinter_finder",
    "pyautogui",
    "pyscreeze",
    "pygetwindow",
    "keyboard",
    "win32api",
    "win32con",
    "win32gui",
    "win32timezone",
]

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

pyz = PYZ(a.pure)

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

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="YysAutomation",
)

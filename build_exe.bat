@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

REM 以下步骤会自动创建虚拟环境、安装依赖并生成 Windows 可执行程序。
echo ==========================================
echo      阴阳师自动化程序 - Windows 打包工具
echo ==========================================

if not exist ".venv\Scripts\python.exe" (
    REM 优先使用 Python 3.11；如果未安装，则尝试 Python 3.10。
    echo [1/5] 正在创建 Python 虚拟环境...
    py -3.11 -m venv .venv
    if errorlevel 1 (
        echo 未检测到 Python 3.11，尝试使用 Python 3.10...
        py -3.10 -m venv .venv
    )
    if errorlevel 1 (
        echo [错误] 请安装 Python 3.10 或 3.11 的 64 位版本。
        pause
        exit /b 1
    )
)

REM 激活本项目独立的 Python 环境，避免污染系统 Python。
call ".venv\Scripts\activate.bat"
if errorlevel 1 (
    echo [错误] 虚拟环境激活失败。
    pause
    exit /b 1
)

echo [2/5] 正在安装项目运行依赖和打包依赖...
REM 更新 pip 后安装运行程序和打包工具所需的全部依赖。
python -m pip install --upgrade pip
if errorlevel 1 goto :failed
python -m pip install -r requirements-build.txt
if errorlevel 1 goto :failed

echo [3/5] 正在清理上一次构建产生的文件...
REM 删除旧构建缓存和旧发布目录，避免残留文件混入本次结果。
if exist "build" rmdir /s /q "build"
if exist "dist\YysAutomation" rmdir /s /q "dist\YysAutomation"

echo [4/5] 正在生成 Windows 程序...
REM 按项目 spec 文件生成包含图片模板和依赖库的目录式程序。
python -m PyInstaller --noconfirm --clean yys_automation.spec
if errorlevel 1 goto :failed

echo [5/5] 正在复制可编辑配置文件...
REM 将可由用户自行修改的配置文件复制到 exe 同级目录。
copy /Y "config.json" "dist\YysAutomation\config.json" >nul
if errorlevel 1 goto :failed
if not exist "dist\YysAutomation\logs" mkdir "dist\YysAutomation\logs"

echo.
echo [成功] Windows 程序构建完成：
echo %CD%\dist\YysAutomation\YysAutomation.exe
echo.
echo 发布时请复制或压缩整个 dist\YysAutomation 文件夹。
echo config.json 位于 YysAutomation.exe 同级目录，可直接修改。
echo 图片模板已打包在 _internal 目录中，请勿单独移动。
pause
exit /b 0

:failed
echo.
echo [错误] 构建失败，请向上查看具体错误信息。
pause
exit /b 1

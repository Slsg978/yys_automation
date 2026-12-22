# 阴阳师 PC 自动化脚本

## 启动方式

安装 Python 3.10/3.11 和依赖后运行：

~~~bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
~~~

默认启动桌面功能选择界面；如需读取 config.json 直接运行，可使用：

~~~bash
python main.py --headless
~~~

快捷键：P 暂停，R 恢复，Q 停止。

## 功能选择 UI

启动后可从界面选择原野火、御魂、御灵、活动或结界突破，并设置最大挑战次数。普通单窗口任务还可以在 UI 中设置“每轮等待时间（秒）”，对应 config.json 的 time_per_game；组队模式和结界突破模式不使用该参数，界面会自动禁用输入框。普通任务沿用各自 img 目录中的原模板和点击逻辑。

结界突破模式会使用 img/jiejie 目录中的卡片识别与战斗模板。第一次使用前，请打开游戏并进入“结界突破 - 个人”列表页，再启动任务。

## 结界突破动态卡片识别

结界突破不会假定卡片列表固定为 3×3。程序使用 OpenCV 边缘检测、形态学闭运算和轮廓筛选识别矩形卡片，再按卡片中心点进行动态行列排序。已突破状态通过卡片右上角红色“破”标记区域的红色像素比例判定；没有标记的卡片会作为候选挑战目标。

程序每次挑战后都会重新截图、重新识别列表，不会保存固定的九宫格坐标。当前页面没有可挑战目标时，任务会安全结束，不会自动点击“刷新”。

## 结界突破执行流程

1. 读取当前列表截图，检测实际存在的卡片数量和位置。
2. 排除右上角带红色“破”标记的已突破对象。
3. 点击第一张未突破卡片。
4. 等待并识别挑战按钮模板 tiaozhan.png，识别成功后才点击。
5. 等待结算模板 shengli_1.png / shengli_2.png，并处理结算按钮。
6. 识别到卡片列表重新出现后，刷新截图并继续下一名目标。

如果任一步骤未识别到预期按钮或页面，程序会记录日志并停止，不会盲目点击。结算等待时间由 config.json 中 boundary_battle_timeout 控制。

## 结界突破配置

config.json 中可调整：

- boundary_defeated_red_ratio：已突破红色标记的识别阈值，默认 0.065。
- boundary_challenge_timeout：等待挑战按钮的秒数，默认 45。
- boundary_battle_timeout：等待战斗结算并返回列表的秒数，默认 240。
- max_games：本次最多挑战次数。

如果游戏主题、窗口缩放或画质变化导致已突破状态误判，可根据运行日志调整 boundary_defeated_red_ratio。建议先设置 max_games 为 1 或 2 验证点击位置和结算流程。

## 组队模式

普通任务保留 2～3 窗口组队同步功能。启动时会检查窗口数量；队长由 team_leader_index 指定，窗口按 HWND 升序排列。结界突破模式暂不支持组队同步，UI 会自动关闭组队选项。

## 图片模板

img/jiejie 中的 tiaozhan.png、shengli_1.png、shengli_2.png 复用项目现有战斗模板；如游戏界面更新，请替换为当前客户端截图中的模板。模板坐标偏移使用 img/jiejie/img.json。

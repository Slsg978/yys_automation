# 阴阳师 PC 自动化脚本

## 项目结构

~~~
yys_automation/
├─ main.py
├─ config.json
├─ requirements.txt
├─ yys/
│  ├─ app.py
│  ├─ config.py
│  ├─ controller.py
│  ├─ logger.py
│  ├─ matcher.py
│  ├─ team.py              # 组队准备、开局和轮次同步
│  ├─ window_manager.py
│  └─ worker.py
├─ img/                    # 游戏模板图片
└─ logs/                   # 运行日志
~~~

## 安装与运行

建议 Windows + Python 3.10/3.11：

~~~bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
~~~

## 快捷键

- P：暂停所有窗口
- R：恢复所有窗口
- Q：停止所有任务并退出

## 组队模式（2～3 个窗口）

将配置项 is_team 设置为 true。组队模式启动时会检查窗口数量，必须恰好检测到 2 个或 3 个窗口；少于 2 个或多于 3 个都会退出，不会进入等待状态。

配置示例：

~~~json
{
  "is_team": true,
  "team_leader_index": 0,
  "team_ready_image": "tiaozhan.png",
  "team_finish_image": "shengli_2.png",
  "team_ready_timeout": 90,
  "team_round_timeout": 240
}
~~~

- team_leader_index：队长索引，从 0 开始。程序按窗口句柄 hwnd 升序排列，因此索引稳定；0 表示排序后的第一个窗口。
- team_ready_image：每个窗口识别到该图片，表示该窗口已准备好。默认使用 tiaozhan.png；若实际用于表示“已准备”的图片不同，请改成对应 PNG 文件名，并确保图片存在于 image_dir。
- team_finish_image：每个窗口完成本轮后应出现的结束图片。默认是 shengli_2.png；请确认它是本轮最后一个需要点击的结算/胜利标识。若实际结束标识不同，应改成对应模板文件名。
- team_ready_timeout：等待所有窗口准备就绪的最长秒数。超时会中止所有窗口。
- team_round_timeout：开局后等待所有窗口完成本轮的最长秒数。超时会中止所有窗口。

同步流程：

1. 所有参与窗口分别识别到 team_ready_image 后，进入同一轮准备屏障。
2. 全员准备完成后，仅队长重新匹配 anchor_image 并点击挑战；队员等待队长发出开局信号。
3. 每个窗口继续识别和处理本窗口的战斗/结算画面。
4. 每个窗口处理到 team_finish_image 后登记本轮完成；必须等全部窗口完成，才允许下一轮开始。
5. 任一阶段超时或用户按 Q 停止，都会唤醒并停止所有组队窗口。

单人模式（is_team=false）仍按单人流程执行。建议先将 max_games 设为较小值，并确认准备图片和结束图片与实际游戏画面一致后再长时间运行。

## 图像模板配置

模板图片放在 image_dir 指定目录，img.json 用于配置点击偏移：

~~~json
[
  {
    "name": "tiaozhan",
    "coordinate": "-3,2,-3,2"
  }
]
~~~

name 不带 .png，坐标顺序为 左偏移,右偏移,上偏移,下偏移。

## 注意事项

1. team_ready_image 与 team_finish_image 必须是每个参与窗口都能识别到的本地界面标识；不能只在队长窗口出现。
2. team_finish_image 必须是本轮真正结束、可以进入下一轮的最终标识，不要选中间结算步骤。
3. 初次使用组队模式请先小次数测试，确认窗口标题、队长索引和模板匹配阈值正确。
4. 组队任一窗口缺少必要模板、等待超时或发生停止事件时，整个组队任务会停止。

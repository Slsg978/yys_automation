
# 阴阳师 PC 自动化脚本（模块化项目）

## 项目结构

```text
yys_automation/
├─ main.py                 # 程序入口
├─ config.json             # 窗口、挑战次数、匹配参数等配置
├─ requirements.txt        # Python 依赖
├─ yys/
│  ├─ app.py               # 应用启动、线程编排、快捷键
│  ├─ config.py            # 配置加载
│  ├─ controller.py        # 暂停/恢复/停止控制
│  ├─ logger.py            # 日志
│  ├─ matcher.py           # 非等比例多尺度模板匹配
│  ├─ window_manager.py    # 窗口发现、激活、截图区域
│  └─ worker.py            # 单个模拟器窗口的任务执行
├─ img/yuanyehuo/
│  ├─ img.json             # 模板点击偏移配置
│  └─ *.png                # 你原来使用的模板图片（需要复制进来）
└─ logs/                   # 运行日志自动生成
```

## 安装与运行

建议 Windows + Python 3.10/3.11：

```bash
python -m venv .venv
.venv\\Scripts\\activate
pip install -r requirements.txt
python main.py
```

## 快捷键

- `P`：暂停所有窗口
- `R`：恢复
- `Q`：停止任务并退出

## 配置说明

修改 `config.json` 即可调整窗口标题、挑战次数、每局等待时间、是否组队、匹配阈值和缩放范围。

`img/yuanyehuo/img.json` 示例：

```json
[
  {
    "name": "tiaozhan",
    "coordinate": "-10,10,-5,5"
  }
]
```

其中 `name` 不带 `.png`，坐标顺序为 `左偏移,右偏移,上偏移,下偏移`。

## 注意

1. 本次只收到 Python 脚本，没有收到原 `img/yuanyehuo` 下的 PNG 模板图片；请将原图片复制到同名目录。
2. 运行前先用小次数测试，确认窗口标题、模板匹配阈值和点击偏移正确。
3. `click_retries` 默认 3，点击后若目标仍存在才会继续重试。
4. 多尺度匹配会增加 CPU 开销。若窗口较大或同时运行多个模拟器，可适当缩小缩放范围，或增大 `coarse_step`。

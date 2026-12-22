"""阴阳师自动化图形启动器（仅使用 Python 标准库 Tkinter）。"""
import threading
import tkinter as tk
from tkinter import ttk, messagebox
from dataclasses import replace

from .app import main
from .config import AppConfig


TASKS = {
    "原野火": {
        "task_mode": "normal",
        "image_dir": "img/yuanyehuo",
        "description": "使用原野火模板目录，执行原有自动识别与点击流程。",
    },
    "御魂": {
        "task_mode": "normal",
        "image_dir": "img/yuhun",
        "description": "使用御魂模板目录，执行原有自动识别与点击流程。",
    },
    "御灵": {
        "task_mode": "normal",
        "image_dir": "img/yuling",
        "description": "使用御灵模板目录，执行原有自动识别与点击流程。",
    },
    "活动": {
        "task_mode": "normal",
        "image_dir": "img/huodong",
        "description": "使用活动模板目录，执行原有自动识别与点击流程。",
    },
    "结界突破": {
        "task_mode": "boundary_breakthrough",
        "image_dir": "img/jiejie",
        "description": "自动识别突破列表卡片，跳过带红色“破”标识的目标，并逐个发起挑战。",
    },
}


class AutomationLauncher:
    """选择任务、设置挑战次数并启动/停止自动化程序。"""

    def __init__(self, root):
        self.root = root
        self.root.title("阴阳师自动化控制台")
        self.root.geometry("540x430")
        self.root.minsize(520, 410)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        self.base_config = AppConfig.load()
        self.worker_thread = None
        self.stop_event = None

        self.task_var = tk.StringVar(value="原野火")
        self.games_var = tk.StringVar(value=str(self.base_config.max_games))
        self.time_per_game_var = tk.StringVar(value=str(self.base_config.time_per_game))
        self.team_var = tk.BooleanVar(value=self.base_config.is_team)
        self.status_var = tk.StringVar(value="就绪：请选择要执行的功能")

        self._build_ui()
        self._update_task_description()

    def _build_ui(self):
        """构建功能选择和任务控制界面。"""
        container = ttk.Frame(self.root, padding=20)
        container.pack(fill=tk.BOTH, expand=True)

        title = ttk.Label(
            container, text="阴阳师自动化控制台", font=("Microsoft YaHei UI", 16, "bold")
        )
        title.pack(anchor=tk.W)

        ttk.Label(container, text="选择自动化功能").pack(anchor=tk.W, pady=(22, 6))
        self.task_combo = ttk.Combobox(
            container,
            textvariable=self.task_var,
            values=list(TASKS.keys()),
            state="readonly",
            font=("Microsoft YaHei UI", 11),
        )
        self.task_combo.pack(fill=tk.X)
        self.task_combo.bind("<<ComboboxSelected>>", self._update_task_description)

        self.description_label = ttk.Label(
            container, text="", wraplength=470, foreground="#555555"
        )
        self.description_label.pack(anchor=tk.W, pady=(8, 14))

        settings = ttk.Frame(container)
        settings.pack(fill=tk.X)
        ttk.Label(settings, text="最大挑战次数").grid(row=0, column=0, sticky=tk.W)
        self.games_spin = ttk.Spinbox(
            settings, from_=1, to=10000, width=10, textvariable=self.games_var
        )
        self.games_spin.grid(row=0, column=1, sticky=tk.W, padx=(12, 30))

        ttk.Label(settings, text="每轮等待时间（秒）").grid(
            row=1, column=0, sticky=tk.W, pady=(12, 0)
        )
        self.time_spin = ttk.Spinbox(
            settings, from_=0.1, to=3600, increment=0.5,
            width=10, textvariable=self.time_per_game_var,
        )
        self.time_spin.grid(row=1, column=1, sticky=tk.W, padx=(12, 30), pady=(12, 0))

        self.team_check = ttk.Checkbutton(
            settings, text="启用组队同步（仅支持 2～3 个窗口）",
            variable=self.team_var, command=self._update_timing_state,
        )
        self.team_check.grid(row=0, column=2, rowspan=2, sticky=tk.W)

        ttk.Separator(container).pack(fill=tk.X, pady=18)

        buttons = ttk.Frame(container)
        buttons.pack(fill=tk.X)
        self.start_button = ttk.Button(
            buttons, text="启动任务", command=self._start_task
        )
        self.start_button.pack(side=tk.LEFT, ipadx=18, ipady=5)
        self.stop_button = ttk.Button(
            buttons, text="停止任务", command=self._stop_task, state=tk.DISABLED
        )
        self.stop_button.pack(side=tk.LEFT, padx=12, ipadx=18, ipady=5)

        ttk.Label(
            container,
            text="快捷键：P 暂停  |  R 恢复  |  Q 停止\n"
                 "请先打开游戏并进入对应功能页面，再启动自动化。",
            foreground="#666666",
            justify=tk.LEFT,
        ).pack(anchor=tk.W, pady=(18, 8))

        ttk.Label(
            container, textvariable=self.status_var, foreground="#176b3a"
        ).pack(anchor=tk.W, pady=(6, 0))

    def _update_task_description(self, _event=None):
        """切换功能时更新说明，并按任务类型控制组队选项。"""
        task = TASKS[self.task_var.get()]
        self.description_label.configure(text=task["description"])
        is_boundary = task["task_mode"] == "boundary_breakthrough"
        self.team_check.configure(state=tk.DISABLED if is_boundary else tk.NORMAL)
        if is_boundary:
            self.team_var.set(False)
        self._update_timing_state()

    def _update_timing_state(self):
        """单轮等待时间只对普通单窗口任务生效。"""
        task = TASKS[self.task_var.get()]
        enabled = task["task_mode"] == "normal" and not self.team_var.get()
        self.time_spin.configure(state=tk.NORMAL if enabled else tk.DISABLED)

    def _start_task(self):
        """构造本次运行配置，并在后台线程启动自动化任务。"""
        if self.worker_thread is not None and self.worker_thread.is_alive():
            return
        try:
            max_games = int(self.games_var.get())
            if max_games <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("配置错误", "最大挑战次数必须是大于 0 的整数。")
            return

        try:
            time_per_game = float(self.time_per_game_var.get())
            if not 0.1 <= time_per_game <= 3600:
                raise ValueError
        except ValueError:
            messagebox.showerror(
                "配置错误", "每轮等待时间必须是 0.1～3600 秒之间的数字。"
            )
            return

        task = TASKS[self.task_var.get()]
        config = replace(self.base_config)
        config.task_mode = task["task_mode"]
        config.image_dir = task["image_dir"]
        config.max_games = max_games
        config.time_per_game = time_per_game
        config.is_team = bool(self.team_var.get())
        if config.task_mode == "boundary_breakthrough":
            config.is_team = False

        self.stop_event = threading.Event()
        self.status_var.set("任务启动中……")
        self.start_button.configure(state=tk.DISABLED)
        self.stop_button.configure(state=tk.NORMAL)

        self.worker_thread = threading.Thread(
            target=self._run_task,
            args=(config, self.stop_event),
            name="AutomationMain",
            daemon=True,
        )
        self.worker_thread.start()

    def _run_task(self, config, stop_event):
        try:
            main(config=config, external_stop_event=stop_event)
        except Exception as exc:
            try:
                self.root.after(
                    0, lambda error=exc: messagebox.showerror("任务异常", str(error))
                )
            except tk.TclError:
                pass
        finally:
            try:
                self.root.after(0, self._task_finished)
            except tk.TclError:
                # 用户可能在后台线程结束前关闭窗口。
                pass

    def _task_finished(self):
        self.start_button.configure(state=tk.NORMAL)
        self.stop_button.configure(state=tk.DISABLED)
        self.status_var.set("任务已结束")

    def _stop_task(self):
        if self.stop_event is not None:
            self.stop_event.set()
            self.status_var.set("正在停止任务……")
            self.stop_button.configure(state=tk.DISABLED)

    def _on_close(self):
        if self.stop_event is not None:
            self.stop_event.set()
        self.root.destroy()


def launch_ui():
    """启动桌面图形界面。"""
    root = tk.Tk()
    AutomationLauncher(root)
    root.mainloop()

"""阴阳师自动化图形启动器：支持配置多个任务并按顺序执行。"""
import logging
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox
from dataclasses import replace

from .app import main
from .config import AppConfig
from .paths import resource_path


class QueueLogHandler(logging.Handler):
    """将后台日志线程安全地转发给 Tkinter 主线程。"""

    def __init__(self, event_queue):
        """保存事件队列，供日志线程将日志内容转交给界面主线程。"""
        super().__init__()
        self.event_queue = event_queue
        # setup_logger 每个队列项都会重建文件/控制台 handler；
        # 此 UI handler 要保留对象并在每次任务启动后重新挂载。
        self._preserve_on_reset = True

    def emit(self, record):
        """格式化一条日志记录，并放入界面事件队列等待显示。"""
        try:
            self.event_queue.put(("log", self.format(record)))
        except Exception:
            self.handleError(record)


# 界面支持的任务名称、运行模式和各自使用的图片模板目录。
TASKS = {
    "业原火": {
        "task_mode": "normal",
        "image_dir": "img/yuanyehuo",
        "description": "使用业原火模板目录，执行原有自动识别与点击流程。",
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
        "description": "动态识别突破卡片，跳过已突破目标并逐个挑战。",
    },
}


class AutomationLauncher:
    """配置任务队列，并在后台线程中串行执行。"""

    def __init__(self, root):
        """初始化主窗口、任务队列、日志转发器和界面统计状态。"""
        self.root = root
        self.root.title("阴阳师自动化控制台")
        self.root.geometry("1240x860")
        self.root.minsize(1080, 740)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        self.base_config = AppConfig.load()
        self.worker_thread = None
        self.stop_event = None
        self.pause_event = None
        self.task_queue = []
        self.ui_events = queue.Queue()
        self.ui_log_handler = QueueLogHandler(self.ui_events)
        self.ui_log_handler.setFormatter(logging.Formatter(
            "%(asctime)s [%(threadName)s] %(levelname)s: %(message)s",
            "%H:%M:%S",
        ))
        self.current_task_index = None
        self.current_task_started_at = None
        self.current_task_window_counts = {}
        self.queue_started_at = None

        self.task_var = tk.StringVar(value="业原火")
        self.games_var = tk.StringVar(value=str(self.base_config.max_games))
        self.time_per_game_var = tk.StringVar(
            value=str(self.base_config.time_per_game)
        )
        self.team_var = tk.BooleanVar(value=self.base_config.is_team)
        self.mark_side_var = tk.StringVar(value="敌方")
        self.mark_position_var = tk.StringVar(value="1")
        self.status_var = tk.StringVar(value="就绪：配置任务并添加到执行队列")
        # 默认关闭；只有用户明确勾选后才会在完整工作流结束时关机。
        self.shutdown_after_queue_var = tk.BooleanVar(value=False)

        self._build_ui()
        self._update_task_description()
        self.root.after(100, self._drain_ui_events)

    def _build_ui(self):
        """创建左侧任务配置区、执行队列和右侧实时日志统计区。"""
        outer = ttk.Frame(self.root, padding=16)
        outer.pack(fill=tk.BOTH, expand=True)

        ttk.Label(
            outer, text="阴阳师自动化控制台",
            font=("Microsoft YaHei UI", 16, "bold"),
        ).pack(anchor=tk.W)

        body = ttk.Frame(outer)
        body.pack(fill=tk.BOTH, expand=True, pady=(12, 0))

        # 左侧保留任务配置和队列，右侧独立显示实时日志及统计信息。
        container = ttk.Frame(body)
        container.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        log_panel = ttk.LabelFrame(body, text="运行日志 / 执行详情", padding=8)
        log_panel.pack(side=tk.RIGHT, fill=tk.BOTH, padx=(14, 0))
        log_panel.configure(width=470)
        log_panel.pack_propagate(False)

        summary = ttk.LabelFrame(log_panel, text="本次执行统计", padding=8)
        summary.pack(fill=tk.X, pady=(0, 8))
        self.current_task_var = tk.StringVar(value="等待启动")
        self.elapsed_var = tk.StringVar(value="00:00:00")
        self.execution_count_var = tk.StringVar(value="0")
        self.queue_summary_var = tk.StringVar(value="尚未执行")

        ttk.Label(summary, text="当前任务：").grid(row=0, column=0, sticky=tk.W)
        ttk.Label(summary, textvariable=self.current_task_var, width=24).grid(
            row=0, column=1, sticky=tk.W
        )
        ttk.Label(summary, text="本次耗时：").grid(row=1, column=0, sticky=tk.W, pady=(5, 0))
        ttk.Label(summary, textvariable=self.elapsed_var).grid(
            row=1, column=1, sticky=tk.W, pady=(5, 0)
        )
        ttk.Label(summary, text="执行次数：").grid(row=2, column=0, sticky=tk.W, pady=(5, 0))
        ttk.Label(summary, textvariable=self.execution_count_var).grid(
            row=2, column=1, sticky=tk.W, pady=(5, 0)
        )
        ttk.Label(summary, text="工作流汇总：").grid(row=3, column=0, sticky=tk.W, pady=(5, 0))
        ttk.Label(
            summary, textvariable=self.queue_summary_var, wraplength=330
        ).grid(row=3, column=1, sticky=tk.W, pady=(5, 0))

        log_toolbar = ttk.Frame(log_panel)
        log_toolbar.pack(fill=tk.X, pady=(0, 5))
        ttk.Label(log_toolbar, text="实时运行输出").pack(side=tk.LEFT)
        ttk.Button(log_toolbar, text="清空日志", command=self._clear_logs).pack(
            side=tk.RIGHT
        )

        log_text_frame = ttk.Frame(log_panel)
        log_text_frame.pack(fill=tk.BOTH, expand=True)
        self.log_text = tk.Text(
            log_text_frame, wrap=tk.WORD, state=tk.DISABLED,
            font=("Consolas", 9), background="#101820", foreground="#D7E2EA",
            insertbackground="#FFFFFF", padx=8, pady=8,
        )
        self.log_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        log_scrollbar = ttk.Scrollbar(
            log_text_frame, orient=tk.VERTICAL, command=self.log_text.yview
        )
        log_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.log_text.configure(yscrollcommand=log_scrollbar.set)

        ttk.Label(container, text="1. 配置任务").pack(anchor=tk.W, pady=(4, 6))
        self.task_combo = ttk.Combobox(
            container, textvariable=self.task_var, values=list(TASKS.keys()),
            state="readonly", font=("Microsoft YaHei UI", 10),
        )
        self.task_combo.pack(fill=tk.X)
        self.task_combo.bind("<<ComboboxSelected>>", self._update_task_description)

        self.description_label = ttk.Label(
            container, text="", wraplength=610, foreground="#555555"
        )
        self.description_label.pack(anchor=tk.W, pady=(6, 10))

        settings = ttk.Frame(container)
        settings.pack(fill=tk.X)
        ttk.Label(settings, text="最大挑战次数").grid(row=0, column=0, sticky=tk.W)
        self.games_spin = ttk.Spinbox(
            settings, from_=1, to=10000, width=10, textvariable=self.games_var
        )
        self.games_spin.grid(row=0, column=1, sticky=tk.W, padx=(8, 24))

        ttk.Label(settings, text="每轮等待时间（秒）").grid(
            row=0, column=2, sticky=tk.W
        )
        self.time_spin = ttk.Spinbox(
            settings, from_=0.1, to=3600, increment=0.5,
            width=10, textvariable=self.time_per_game_var,
        )
        self.time_spin.grid(row=0, column=3, sticky=tk.W, padx=(8, 24))

        self.team_check = ttk.Checkbutton(
            settings, text="组队同步（2～3 窗口）",
            variable=self.team_var, command=self._update_timing_state,
        )
        self.team_check.grid(row=1, column=0, columnspan=4, sticky=tk.W, pady=(10, 0))
        self.mark_frame = ttk.LabelFrame(container, text="结界突破：战斗标记角色（每方单选）")
        self.mark_frame.pack(fill=tk.X, pady=(12, 4))
        ttk.Label(self.mark_frame, text="标记阵营").grid(row=0, column=0, padx=8, pady=8, sticky=tk.W)
        self.mark_side_combo = ttk.Combobox(self.mark_frame, textvariable=self.mark_side_var, values=["敌方", "己方"], state="readonly", width=10)
        self.mark_side_combo.grid(row=0, column=1, padx=8, pady=8, sticky=tk.W)
        ttk.Label(self.mark_frame, text="角色位置（按截图六人编号）").grid(row=0, column=2, padx=8, pady=8, sticky=tk.W)
        self.mark_position_combo = ttk.Combobox(self.mark_frame, textvariable=self.mark_position_var, values=[str(i) for i in range(1, 7)], state="readonly", width=5)
        self.mark_position_combo.grid(row=0, column=3, padx=8, pady=8, sticky=tk.W)
        ttk.Label(self.mark_frame, text="每方单选；按详情页面六人阵型点击角色主体，不点击右下角头像。", foreground="#666666").grid(row=1, column=0, columnspan=4, padx=8, pady=(0, 8), sticky=tk.W)


        ttk.Button(
            container, text="添加到执行队列", command=self._add_task
        ).pack(anchor=tk.W, pady=(12, 8))

        ttk.Separator(container).pack(fill=tk.X, pady=8)
        ttk.Label(container, text="2. 执行队列（从上到下依次执行）").pack(
            anchor=tk.W, pady=(2, 6)
        )

        queue_frame = ttk.Frame(container)
        queue_frame.pack(fill=tk.BOTH, expand=True)
        self.queue_list = tk.Listbox(
            queue_frame, height=9, activestyle="dotbox",
            font=("Microsoft YaHei UI", 10), exportselection=False,
        )
        self.queue_list.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar = ttk.Scrollbar(
            queue_frame, orient=tk.VERTICAL, command=self.queue_list.yview
        )
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.queue_list.configure(yscrollcommand=scrollbar.set)

        queue_actions = ttk.Frame(container)
        queue_actions.pack(fill=tk.X, pady=(8, 10))
        ttk.Button(queue_actions, text="上移", command=lambda: self._move_task(-1)).pack(
            side=tk.LEFT
        )
        ttk.Button(queue_actions, text="下移", command=lambda: self._move_task(1)).pack(
            side=tk.LEFT, padx=6
        )
        ttk.Button(queue_actions, text="删除选中", command=self._remove_task).pack(
            side=tk.LEFT
        )
        ttk.Button(queue_actions, text="清空队列", command=self._clear_queue).pack(
            side=tk.LEFT, padx=6
        )

        self.shutdown_check = ttk.Checkbutton(
            container,
            text="工作流全部执行完成后自动关机（60 秒倒计时，可取消）",
            variable=self.shutdown_after_queue_var,
        )
        self.shutdown_check.pack(anchor=tk.W, pady=(2, 8))

        ttk.Separator(container).pack(fill=tk.X, pady=8)
        buttons = ttk.Frame(container)
        buttons.pack(fill=tk.X)
        self.start_button = ttk.Button(
            buttons, text="启动执行队列", command=self._start_queue
        )
        self.start_button.pack(side=tk.LEFT, ipadx=16, ipady=5)
        self.pause_button = ttk.Button(
            buttons, text="暂停", command=self._pause_task, state=tk.DISABLED
        )
        self.pause_button.pack(side=tk.LEFT, padx=10, ipadx=16, ipady=5)
        self.resume_button = ttk.Button(
            buttons, text="继续", command=self._resume_task, state=tk.DISABLED
        )
        self.resume_button.pack(side=tk.LEFT, ipadx=16, ipady=5)
        self.stop_button = ttk.Button(
            buttons, text="停止", command=self._stop_task, state=tk.DISABLED
        )
        self.stop_button.pack(side=tk.LEFT, padx=10, ipadx=16, ipady=5)

        ttk.Label(
            container,
            text="快捷键：P 暂停  |  R 恢复  |  Q 停止当前任务及后续队列",
            foreground="#666666",
        ).pack(anchor=tk.W, pady=(12, 4))
        ttk.Label(
            container, textvariable=self.status_var, foreground="#176b3a"
        ).pack(anchor=tk.W, pady=(4, 0))

    def _update_task_description(self, _event=None):
        """根据当前任务类型更新说明，并启用或禁用相关配置项。"""
        task = TASKS[self.task_var.get()]
        self.description_label.configure(text=task["description"])
        is_boundary = task["task_mode"] == "boundary_breakthrough"
        self.team_check.configure(state=tk.DISABLED if is_boundary else tk.NORMAL)
        if is_boundary:
            self.team_var.set(False)
        mark_state = "readonly" if is_boundary else tk.DISABLED
        self.mark_side_combo.configure(state=mark_state)
        self.mark_position_combo.configure(state=mark_state)
        self._update_timing_state()

    def _update_timing_state(self):
        """仅在普通单窗口任务中允许设置每轮等待时间。"""
        task = TASKS[self.task_var.get()]
        enabled = task["task_mode"] == "normal" and not self.team_var.get()
        self.time_spin.configure(state=tk.NORMAL if enabled else tk.DISABLED)

    def _build_task_config(self):
        """校验界面输入，并生成当前任务独立使用的配置副本。"""
        try:
            max_games = int(self.games_var.get())
            if max_games <= 0:
                raise ValueError
        except ValueError:
            raise ValueError("最大挑战次数必须是大于 0 的整数。")

        try:
            time_per_game = float(self.time_per_game_var.get())
            if not 0.1 <= time_per_game <= 3600:
                raise ValueError
        except ValueError:
            raise ValueError("每轮等待时间必须是 0.1～3600 秒之间的数字。")

        task_name = self.task_var.get()
        task = TASKS[task_name]
        config = replace(self.base_config)
        config.task_mode = task["task_mode"]
        config.image_dir = str(resource_path(task["image_dir"]))
        config.max_games = max_games
        config.time_per_game = time_per_game
        config.is_team = bool(self.team_var.get())
        if config.task_mode == "boundary_breakthrough":
            config.is_team = False
            config.boundary_mark_enabled = True
            config.boundary_mark_side = "enemy" if self.mark_side_var.get() == "敌方" else "ally"
            config.boundary_mark_position = int(self.mark_position_var.get())
        return task_name, config

    def _add_task(self):
        """将当前配置保存为一项任务并加入执行队列。"""
        if self.worker_thread is not None and self.worker_thread.is_alive():
            return
        try:
            task_name, config = self._build_task_config()
        except ValueError as exc:
            messagebox.showerror("配置错误", str(exc))
            return

        item = {"name": task_name, "config": config}
        self.task_queue.append(item)
        self._refresh_queue()
        self.status_var.set("已添加任务：%s（队列共 %s 项）" % (
            task_name, len(self.task_queue)
        ))

    def _refresh_queue(self):
        """根据任务队列数据重新绘制左侧队列列表。"""
        self.queue_list.delete(0, tk.END)
        for index, item in enumerate(self.task_queue, 1):
            cfg = item["config"]
            mode = "组队" if cfg.is_team else "单窗口"
            self.queue_list.insert(
                tk.END,
                "%s. %s | 上限 %s 次 | 等待 %.1f 秒 | %s" % (
                    index, item["name"], cfg.max_games, cfg.time_per_game, mode
                ),
            )

    def _move_task(self, direction):
        """按指定方向移动选中的队列项，并更新列表选中位置。"""
        selection = self.queue_list.curselection()
        if not selection:
            return
        old_index = selection[0]
        new_index = old_index + direction
        if not 0 <= new_index < len(self.task_queue):
            return
        self.task_queue[old_index], self.task_queue[new_index] = (
            self.task_queue[new_index], self.task_queue[old_index]
        )
        self._refresh_queue()
        self.queue_list.selection_set(new_index)

    def _remove_task(self):
        """从执行队列中删除当前选中的任务。"""
        selection = self.queue_list.curselection()
        if not selection:
            return
        del self.task_queue[selection[0]]
        self._refresh_queue()

    def _clear_queue(self):
        """清空尚未运行的执行队列；执行期间不允许清空。"""
        if self.worker_thread is not None and self.worker_thread.is_alive():
            return
        self.task_queue.clear()
        self._refresh_queue()
        self.status_var.set("执行队列已清空")

    def _start_queue(self):
        """复制当前队列快照并启动后台串行执行线程。"""
        if self.worker_thread is not None and self.worker_thread.is_alive():
            return
        if not self.task_queue:
            messagebox.showwarning("执行队列为空", "请先配置任务并添加到执行队列。")
            return

        # 固化本次队列快照，避免执行过程中 UI 修改影响正在运行的任务。
        queue_snapshot = [
            {"name": item["name"], "config": replace(item["config"])}
            for item in self.task_queue
        ]
        self.stop_event = threading.Event()
        self.pause_event = threading.Event()
        shutdown_after_queue = bool(self.shutdown_after_queue_var.get())
        self.shutdown_check.configure(state=tk.DISABLED)
        self.start_button.configure(state=tk.DISABLED)
        self.pause_button.configure(state=tk.NORMAL)
        self.resume_button.configure(state=tk.DISABLED)
        self.stop_button.configure(state=tk.NORMAL)
        self.status_var.set("队列启动中，共 %s 项任务" % len(queue_snapshot))

        self.worker_thread = threading.Thread(
            target=self._run_queue,
            args=(queue_snapshot, self.stop_event, shutdown_after_queue),
            name="AutomationQueue",
            daemon=True,
        )
        self.worker_thread.start()

    @staticmethod
    def _format_elapsed(seconds):
        """将秒数格式化为 HH:MM:SS。"""
        total = max(0, int(seconds))
        hours, remainder = divmod(total, 3600)
        minutes, seconds = divmod(remainder, 60)
        return "%02d:%02d:%02d" % (hours, minutes, seconds)

    def _set_status(self, value):
        """将后台任务状态写入事件队列，由界面主线程安全更新状态栏。"""
        # 后台线程不直接访问 Tk 控件，只向主线程事件队列写消息。
        self.ui_events.put(("status", value))

    def _append_log_text(self, message):
        """向右侧日志文本框追加内容，并限制界面保留的历史行数。"""
        self.log_text.configure(state=tk.NORMAL)
        self.log_text.insert(tk.END, message + "\n")
        # 长时间挂机时限制 UI 文本行数，完整日志仍保存在 logs/clicker.log。
        line_count = int(self.log_text.index("end-1c").split(".")[0])
        if line_count > 3000:
            self.log_text.delete("1.0", "%d.0" % (line_count - 2000))
        self.log_text.see(tk.END)
        self.log_text.configure(state=tk.DISABLED)

    def _clear_logs(self):
        """仅清空右侧日志窗口，不删除磁盘上的日志文件。"""
        self.log_text.configure(state=tk.NORMAL)
        self.log_text.delete("1.0", tk.END)
        self.log_text.configure(state=tk.DISABLED)

    def _drain_ui_events(self):
        """由 Tk 主线程刷新日志、任务计数和耗时，避免跨线程操作控件。"""
        try:
            while True:
                event = self.ui_events.get_nowait()
                event_type = event[0]

                if event_type == "log":
                    self._append_log_text(event[1])
                elif event_type == "status":
                    self.status_var.set(event[1])
                elif event_type == "queue_start":
                    self.queue_started_at = event[1]
                    self.queue_summary_var.set("工作流运行中")
                elif event_type == "task_start":
                    _, index, name, started_at = event
                    self.current_task_index = index
                    self.current_task_started_at = started_at
                    self.current_task_window_counts = {}
                    self.current_task_var.set("%s（%s）" % (name, index))
                    self.elapsed_var.set("00:00:00")
                    self.execution_count_var.set("0")
                    self._append_log_text("========== 开始任务 %s：%s ==========" % (index, name))
                elif event_type == "progress":
                    _, index, hwnd, count = event
                    if index == self.current_task_index:
                        self.current_task_window_counts[hwnd] = count
                        # 组队窗口会各自上报同一轮，只取最大轮数，避免重复累计。
                        self.execution_count_var.set(
                            str(max(self.current_task_window_counts.values(), default=0))
                        )
                elif event_type == "task_done":
                    _, index, name, duration, count, succeeded = event
                    self.current_task_index = index
                    self.current_task_started_at = None
                    self.elapsed_var.set(self._format_elapsed(duration))
                    self.execution_count_var.set(str(count))
                    result_text = "正常结束" if succeeded else "未正常完成"
                    self._append_log_text(
                        "任务汇总：%s | %s | 执行次数：%s | 耗时：%s"
                        % (name, result_text, count, self._format_elapsed(duration))
                    )
                elif event_type == "queue_done":
                    _, completed, total, duration, executions, succeeded = event
                    self.queue_summary_var.set(
                        "%s/%s 项完成；总耗时 %s；执行 %s 次；%s"
                        % (
                            completed, total, self._format_elapsed(duration),
                            executions, "全部完成" if succeeded else "未全部完成",
                        )
                    )
                elif event_type == "error":
                    self._append_log_text("ERROR: " + event[1])
                    messagebox.showerror("任务异常", event[1])
                elif event_type == "queue_finished":
                    self._queue_finished()
        except queue.Empty:
            pass
        except tk.TclError:
            return

        if self.current_task_started_at is not None:
            self.elapsed_var.set(
                self._format_elapsed(time.monotonic() - self.current_task_started_at)
            )
        try:
            self.root.after(100, self._drain_ui_events)
        except tk.TclError:
            pass

    def _run_queue(self, queue_snapshot, stop_event, shutdown_after_queue=False):
        """串行执行队列，并统计每项任务耗时与实际完成次数。"""
        total = len(queue_snapshot)
        completed = 0
        total_executions = 0
        workflow_succeeded = False
        queue_started = time.monotonic()
        self.ui_events.put(("queue_start", queue_started))
        try:
            for index, item in enumerate(queue_snapshot, 1):
                if stop_event.is_set():
                    break

                task_started = time.monotonic()
                progress_counts = {}
                progress_lock = threading.Lock()
                self.ui_events.put(("task_start", index, item["name"], task_started))
                self._set_status(
                    "正在执行第 %s/%s 项：%s" % (index, total, item["name"])
                )

                def on_progress(hwnd, count, task_index=index):
                    """接收当前任务的挑战进度，并转发给界面刷新线程。"""
                    with progress_lock:
                        progress_counts[hwnd] = count
                    self.ui_events.put(("progress", task_index, hwnd, count))

                result = main(
                    config=item["config"],
                    external_stop_event=stop_event,
                    external_pause_event=self.pause_event,
                    ui_log_handler=self.ui_log_handler,
                    progress_callback=on_progress,
                )
                duration = time.monotonic() - task_started
                with progress_lock:
                    task_executions = max(progress_counts.values(), default=0)
                total_executions += task_executions
                succeeded = result is True and not stop_event.is_set()
                self.ui_events.put((
                    "task_done", index, item["name"], duration,
                    task_executions, succeeded,
                ))

                if stop_event.is_set():
                    break
                # main 返回 False 表示任务启动校验失败或工作线程发生异常。
                if not succeeded:
                    self._set_status(
                        "任务 %s 未正常完成，已取消后续队列及自动关机" % item["name"]
                    )
                    break

                completed += 1
                self._set_status(
                    "已完成第 %s/%s 项：%s，准备执行下一项" % (
                        index, total, item["name"]
                    )
                )

            workflow_succeeded = completed == total and not stop_event.is_set()
            queue_duration = time.monotonic() - queue_started
            self.ui_events.put((
                "queue_done", completed, total, queue_duration,
                total_executions, workflow_succeeded,
            ))
            if stop_event.is_set():
                self._set_status("队列已停止，完成 %s/%s 项" % (completed, total))
            elif workflow_succeeded:
                self._set_status("队列执行完毕，共完成 %s 项任务" % completed)
            else:
                self._set_status(
                    "工作流未全部完成（%s/%s 项），不会自动关机" % (completed, total)
                )
        except Exception as exc:
            self._set_status("队列异常停止：%s" % exc)
            self.ui_events.put(("error", str(exc)))
            self.ui_events.put((
                "queue_done", completed, total,
                time.monotonic() - queue_started, total_executions, False,
            ))
        finally:
            # 关机选项在启动队列时已快照，执行过程中无法被误改。
            if workflow_succeeded and shutdown_after_queue and not stop_event.is_set():
                self._schedule_shutdown(stop_event)
            self.ui_events.put(("queue_finished",))

    def _schedule_shutdown(self, stop_event):
        """在 Windows 上安排 60 秒后关机，留出取消时间。"""
        import subprocess
        import sys

        if stop_event.is_set():
            return
        if sys.platform != "win32":
            self._set_status("工作流已完成，但自动关机功能仅支持 Windows")
            return
        try:
            subprocess.run(["shutdown", "/s", "/t", "60"], check=True)
            self._set_status(
                "工作流全部完成，系统将在 60 秒后关机；取消关机请运行 shutdown /a"
            )
        except (OSError, subprocess.CalledProcessError) as exc:
            self._set_status("工作流已完成，但启动自动关机失败：%s" % exc)

    def _queue_finished(self):
        """恢复队列启动按钮，并结束本次执行后的界面控制状态。"""
        self.current_task_started_at = None
        self.start_button.configure(state=tk.NORMAL)
        self.pause_button.configure(state=tk.DISABLED)
        self.resume_button.configure(state=tk.DISABLED)
        self.stop_button.configure(state=tk.DISABLED)
        self.shutdown_check.configure(state=tk.NORMAL)
        self.pause_event = None

    def _pause_task(self):
        """向当前工作流发送暂停请求。"""
        if (self.worker_thread is not None and self.worker_thread.is_alive()
                and self.pause_event is not None and not self.stop_event.is_set()):
            self.pause_event.set()
            self.pause_button.configure(state=tk.DISABLED)
            self.resume_button.configure(state=tk.NORMAL)
            self.status_var.set("已请求暂停：当前操作完成后暂停所有任务")

    def _resume_task(self):
        """清除暂停请求，继续执行当前工作流。"""
        if (self.worker_thread is not None and self.worker_thread.is_alive()
                and self.pause_event is not None and not self.stop_event.is_set()):
            self.pause_event.clear()
            self.pause_button.configure(state=tk.NORMAL)
            self.resume_button.configure(state=tk.DISABLED)
            self.status_var.set("已恢复执行")

    def _stop_task(self):
        """停止当前任务，并取消尚未开始的后续队列项。"""
        if self.stop_event is not None:
            self.stop_event.set()
            if self.pause_event is not None:
                self.pause_event.clear()
            self.status_var.set("正在停止当前任务及后续队列……")
            self.pause_button.configure(state=tk.DISABLED)
            self.resume_button.configure(state=tk.DISABLED)
            self.stop_button.configure(state=tk.DISABLED)

    def _on_close(self):
        """关闭窗口前发送停止信号，避免后台任务继续操作游戏。"""
        if self.stop_event is not None:
            self.stop_event.set()
        self.root.destroy()


def launch_ui():
    """启动桌面图形界面。"""
    root = tk.Tk()
    AutomationLauncher(root)
    root.mainloop()

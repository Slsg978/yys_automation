"""组队模式下多个游戏窗口的轮次同步协调器。"""
import threading
import time
from typing import Callable, Iterable, Optional


class TeamCoordinator:
    """同步各窗口准备、队长开局和每轮结束。"""

    def __init__(
        self,
        participants: Iterable[int],
        leader_hwnd: int,
        ready_timeout: float = 90.0,
        round_timeout: float = 240.0,
    ):
        """校验参与窗口和超时参数，并初始化组队轮次同步状态。"""
        self.participants = frozenset(int(hwnd) for hwnd in participants)
        if len(self.participants) not in (2, 3):
            raise ValueError("组队模式只支持 2 或 3 个窗口")
        if leader_hwnd not in self.participants:
            raise ValueError("队长窗口不在参与组队的窗口列表中")
        if ready_timeout <= 0 or round_timeout <= 0:
            raise ValueError("组队等待超时时间必须大于 0")

        self.leader_hwnd = int(leader_hwnd)
        self.ready_timeout = float(ready_timeout)
        self.round_timeout = float(round_timeout)
        self._condition = threading.Condition()
        self._round = 1
        self._ready = set()
        self._finished = set()
        self._leader_claimed = False
        self._started = False
        self._started_at: Optional[float] = None
        self._aborted = False
        self._abort_reason = ""

    @property
    def round_number(self) -> int:
        """返回当前等待执行的组队轮次。"""
        with self._condition:
            return self._round

    @property
    def aborted(self) -> bool:
        """返回组队协调流程是否已经中止。"""
        with self._condition:
            return self._aborted

    @property
    def all_ready(self) -> bool:
        """返回本轮所有参与窗口是否都已确认进入组队页面。"""
        with self._condition:
            return (
                not self._aborted
                and len(self._ready) == len(self.participants)
            )

    @property
    def abort_reason(self) -> str:
        """返回导致组队协调流程中止的原因。"""
        with self._condition:
            return self._abort_reason

    def _abort_locked(self, reason: str) -> None:
        """在持有条件锁时记录中止原因，并唤醒所有等待线程。"""
        if not self._aborted:
            self._aborted = True
            self._abort_reason = reason
        self._condition.notify_all()

    def abort(self, reason: str) -> None:
        """中止组队流程，并唤醒所有等待线程。"""
        with self._condition:
            self._abort_locked(reason)

    def _check_stopped_locked(self, is_stopped: Optional[Callable[[], bool]]) -> bool:
        """检查外部停止回调；发现停止信号时立即中止本轮协调。"""
        if is_stopped is not None and is_stopped():
            self._abort_locked("检测到工作线程已停止")
            return True
        return False

    def wait_until_start(self, hwnd: int, is_stopped=None) -> bool:
        """登记当前窗口准备完成；只有队长会在全员准备后提前返回去点击挑战。"""
        if hwnd not in self.participants:
            self.abort("未知窗口尝试加入组队同步：%s" % hwnd)
            return False

        with self._condition:
            if self._aborted:
                return False
            current_round = self._round
            if hwnd in self._ready:
                self._abort_locked("窗口 %s 在第 %s 轮重复进入准备同步" % (hwnd, current_round))
                return False

            self._ready.add(hwnd)
            deadline = time.monotonic() + self.ready_timeout
            self._condition.notify_all()

            while True:
                if self._aborted or self._check_stopped_locked(is_stopped):
                    return False
                if self._started:
                    return True
                if (
                    len(self._ready) == len(self.participants)
                    and hwnd == self.leader_hwnd
                    and not self._leader_claimed
                ):
                    self._leader_claimed = True
                    return True

                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    missing = sorted(self.participants - self._ready)
                    self._abort_locked(
                        "第 %s 轮等待全员准备超时，未准备窗口：%s" % (current_round, missing)
                    )
                    return False
                self._condition.wait(min(remaining, 0.2))

    def mark_started(self, hwnd: int) -> bool:
        """队长点击挑战后调用，通知其他窗口开始处理本轮战斗画面。"""
        with self._condition:
            if self._aborted:
                return False
            if hwnd != self.leader_hwnd:
                self._abort_locked("只有队长窗口可以发起挑战")
                return False
            if not self._leader_claimed or len(self._ready) != len(self.participants):
                self._abort_locked("队长在全员准备完成前尝试开局")
                return False
            if self._started:
                self._abort_locked("同一轮检测到重复开局信号")
                return False
            self._started = True
            self._started_at = time.monotonic()
            self._condition.notify_all()
            return True

    def complete_round(self, hwnd: int, is_stopped=None) -> bool:
        """登记当前窗口处理完本轮结束画面；全员完成后统一进入下一轮。"""
        if hwnd not in self.participants:
            self.abort("未知窗口尝试提交本轮完成状态：%s" % hwnd)
            return False

        with self._condition:
            if self._aborted:
                return False
            if not self._started or self._started_at is None:
                self._abort_locked("尚未开局就收到本轮结束信号")
                return False

            current_round = self._round
            if hwnd in self._finished:
                self._abort_locked("窗口 %s 在第 %s 轮重复提交完成状态" % (hwnd, current_round))
                return False

            self._finished.add(hwnd)
            self._condition.notify_all()

            if len(self._finished) == len(self.participants):
                self._round += 1
                self._ready.clear()
                self._finished.clear()
                self._leader_claimed = False
                self._started = False
                self._started_at = None
                self._condition.notify_all()
                return True

            deadline = self._started_at + self.round_timeout
            while self._round == current_round:
                if self._aborted or self._check_stopped_locked(is_stopped):
                    return False
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    missing = sorted(self.participants - self._finished)
                    self._abort_locked(
                        "第 %s 轮等待其他窗口结束超时，未完成窗口：%s" % (current_round, missing)
                    )
                    return False
                self._condition.wait(min(remaining, 0.2))
            return not self._aborted

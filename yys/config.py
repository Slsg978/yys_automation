from dataclasses import dataclass, field
from pathlib import Path
import json

from .paths import resource_path, writable_path


@dataclass
class MatchConfig:
    """模板匹配参数。"""
    # 模板匹配最低置信度，数值越高越严格。
    threshold: float = 0.70
    # 模板宽、高方向允许尝试的最小缩放比例。
    scale_min: float = 0.50
    # 模板宽、高方向允许尝试的最大缩放比例。
    scale_max: float = 1.80
    # 全屏粗匹配时缩放比例的遍历步长。
    coarse_step: float = 0.10
    # 局部精匹配时围绕粗匹配结果搜索的缩放范围。
    fine_range: float = 0.10
    # 局部精匹配时缩放比例的细化步长。
    fine_step: float = 0.025
    # 参与匹配的模板宽、高最小像素值。
    min_template_size: int = 8
    # 全屏粗匹配前截图的缩小比例。
    screen_scale: float = 0.5
    # 精匹配时在粗匹配位置周围扩展的像素半径。
    refine_radius: int = 80


@dataclass
class AppConfig:
    """应用全局配置，任务类型由 task_mode 选择。"""
    # 需要自动识别的游戏窗口标题，支持部分匹配。
    window_titles: list[str] = field(default_factory=lambda: ["阴阳师-MuMu模拟器专版"])
    # 当前任务使用的图片模板目录。
    image_dir: str = "img/yuanyehuo"
    # 单次任务允许执行的最大挑战轮数。
    max_games: int = 1000
    # 普通单窗口任务每轮操作后的等待秒数。
    time_per_game: float = 17.0
    # 是否启用多窗口组队同步模式。
    is_team: bool = False
    # 单次目标点击失败时允许的重试次数。
    click_retries: int = 3
    # 相邻点击重试之间的等待秒数。
    click_retry_interval: float = 0.20
    # 两次截图扫描之间的等待秒数。
    scan_interval: float = 0.30
    # 模板未配置专用偏移时使用的随机点击偏移范围。
    default_random_offset: int = 40
    # 普通任务用于定位挑战按钮的模板文件名。
    anchor_image: str = "tiaozhan.png"

    # 普通任务 / 结界突破任务。
    # 当前任务模式：normal 为普通任务，boundary_breakthrough 为结界突破。
    task_mode: str = "normal"

    # 组队同步设置。
    # 组队窗口排序后的队长索引，从 0 开始。
    team_leader_index: int = 0
    # 组队模式中表示队员已准备的模板。
    team_ready_image: str = "tiaozhan.png"
    # 组队模式中表示本轮结束的模板。
    team_finish_image: str = "shengli_2.png"
    # 等待所有组队窗口准备完成的超时时间。
    team_ready_timeout: float = 90.0
    # 等待所有组队窗口完成本轮的超时时间。
    team_round_timeout: float = 240.0

    # 结界突破卡片识别与挑战流程设置。
    # 结界卡片右上角红色标记占比达到该值时判定为已突破。
    boundary_defeated_red_ratio: float = 0.065
    # 识别到的卡片少于该数量时先重试，避免单个误框导致误点击。
    boundary_min_detected_cards: int = 3
    # 点击结界卡片后等待挑战按钮出现的最长秒数。
    boundary_challenge_timeout: float = 45.0
    # 挑战开始后等待结算并返回卡片列表的最长秒数。
    boundary_battle_timeout: float = 240.0
    # 是否在结界突破战斗前自动标记指定角色。
    boundary_mark_enabled: bool = False
    # 自动标记的阵营：enemy 为敌方，ally 为己方。
    boundary_mark_side: str = "enemy"
    boundary_mark_position: int = 1  # 六人阵型编号：1～6
    # 等待战斗详情界面出现并执行角色标记的最长秒数。
    boundary_mark_timeout: float = 20.0

    match: MatchConfig = field(default_factory=MatchConfig)

    @classmethod
    def load(cls, path: str | Path = "config.json"):
        """读取 JSON 配置；文件缺失时使用默认值，并解析模板资源路径。"""
        """从 JSON 加载配置；未填写的项目使用默认值。"""
        path = writable_path(path)
        if not path.exists():
            config = cls()
            config.image_dir = str(resource_path(config.image_dir))
            return config
        # 将匹配参数单独解析，其余配置传入应用配置数据类。
        raw = json.loads(path.read_text(encoding="utf-8"))
        match_raw = raw.pop("match", {})
        raw["image_dir"] = str(resource_path(raw.get("image_dir", "img/yuanyehuo")))
        return cls(**raw, match=MatchConfig(**match_raw))

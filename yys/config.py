from dataclasses import dataclass, field
from pathlib import Path
import json

from .paths import resource_path, writable_path


@dataclass
class MatchConfig:
    """模板匹配参数。"""
    threshold: float = 0.70
    scale_min: float = 0.50
    scale_max: float = 1.80
    coarse_step: float = 0.10
    fine_range: float = 0.10
    fine_step: float = 0.025
    min_template_size: int = 8
    screen_scale: float = 0.5
    refine_radius: int = 80


@dataclass
class AppConfig:
    """应用全局配置，任务类型由 task_mode 选择。"""
    window_titles: list[str] = field(default_factory=lambda: ["阴阳师-MuMu模拟器专版"])
    image_dir: str = "img/yuanyehuo"
    max_games: int = 1000
    time_per_game: float = 17.0
    is_team: bool = False
    click_retries: int = 3
    click_retry_interval: float = 0.20
    scan_interval: float = 0.30
    default_random_offset: int = 40
    anchor_image: str = "tiaozhan.png"

    # 普通任务 / 结界突破任务。
    task_mode: str = "normal"

    # 组队同步设置。
    team_leader_index: int = 0
    team_ready_image: str = "tiaozhan.png"
    team_finish_image: str = "shengli_2.png"
    team_ready_timeout: float = 90.0
    team_round_timeout: float = 240.0

    # 结界突破卡片识别与挑战流程设置。
    boundary_defeated_red_ratio: float = 0.065
    boundary_min_detected_cards: int = 3
    boundary_challenge_timeout: float = 45.0
    boundary_battle_timeout: float = 240.0
    boundary_mark_enabled: bool = False
    boundary_mark_side: str = "enemy"
    boundary_mark_position: int = 1  # 六人阵型编号：1～6
    boundary_mark_timeout: float = 20.0

    match: MatchConfig = field(default_factory=MatchConfig)

    @classmethod
    def load(cls, path: str | Path = "config.json"):
        """从 JSON 加载配置；未填写的项目使用默认值。"""
        path = writable_path(path)
        if not path.exists():
            config = cls()
            config.image_dir = str(resource_path(config.image_dir))
            return config
        raw = json.loads(path.read_text(encoding="utf-8"))
        match_raw = raw.pop("match", {})
        raw["image_dir"] = str(resource_path(raw.get("image_dir", "img/yuanyehuo")))
        return cls(**raw, match=MatchConfig(**match_raw))

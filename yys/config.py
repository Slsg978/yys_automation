from dataclasses import dataclass, field
from pathlib import Path
import json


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
    """应用全局配置；组队同步参数仅在 is_team=True 时生效。"""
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

    # 队长索引：按窗口句柄 hwnd 升序排列后的 0-based 索引。
    team_leader_index: int = 0
    # 每个窗口识别到此图片后表示准备完成，默认与挑战按钮相同。
    team_ready_image: str = "tiaozhan.png"
    # 每个窗口处理到此结束图片后登记本轮完成，按实际素材可修改。
    team_finish_image: str = "shengli_2.png"
    team_ready_timeout: float = 90.0
    team_round_timeout: float = 240.0

    match: MatchConfig = field(default_factory=MatchConfig)

    @classmethod
    def load(cls, path: str | Path = "config.json"):
        """从 JSON 加载配置；未填写的项目使用默认值。"""
        path = Path(path)
        if not path.exists():
            return cls()
        raw = json.loads(path.read_text(encoding="utf-8"))
        match_raw = raw.pop("match", {})
        return cls(**raw, match=MatchConfig(**match_raw))

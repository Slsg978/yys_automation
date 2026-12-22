from dataclasses import dataclass, field
from pathlib import Path
import json


@dataclass
class MatchConfig:
    """
    模板匹配相关参数配置。

    属性:
        threshold: 匹配置信度阈值，得分低于此值视为未匹配
        scale_min: 模板缩放比例下限（支持目标缩小）
        scale_max: 模板缩放比例上限（支持目标放大）
        coarse_step: 粗匹配阶段缩放比例的搜索步长
        fine_range: 精匹配阶段在粗匹配结果周围细化的比例范围（±）
        fine_step: 精匹配阶段缩放比例的细化步长
        min_template_size: 模板最小边长（像素），小于此值跳过匹配
        screen_scale: 粗匹配时截图降采样比例（默认 0.5，像素量降至 1/4）
        refine_radius: 精匹配 ROI 在粗匹配位置四周扩展的像素半径
    """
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
    """
    应用全局配置。

    属性:
        window_titles: 要查找的窗口标题列表（支持部分匹配）
        image_dir: 模板图片与 img.json 坐标配置所在目录
        max_games: 单个窗口的最大挑战次数上限
        time_per_game: 每局游戏耗时（秒），用于点击后等待
        is_team: 是否为组队模式（组队时需暂停/恢复所有控制器）
        click_retries: 点击后验证失败时的最大重试次数
        click_retry_interval: 锚点图片点击后的额外等待时间（秒）
        scan_interval: 每轮扫描模板之间的休眠间隔（秒）
        default_random_offset: 未配置坐标时使用的默认随机偏移范围（±像素）
        anchor_image: 锚点图片文件名，用于记录基准坐标并触发挑战计数
        match: 模板匹配参数配置（MatchConfig 实例）
    """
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
    match: MatchConfig = field(default_factory=MatchConfig)

    @classmethod
    def load(cls, path: str | Path = "config.json"):
        """
        从 JSON 文件加载配置；文件不存在时返回默认配置。

        参数:
            path: 配置文件路径，默认为当前目录下的 config.json
        返回:
            AppConfig 实例

        说明:
            - JSON 中可包含 "match" 字段，用于覆盖 MatchConfig 的默认值；
            - 其他顶层字段直接映射到 AppConfig 的同名字段；
            - 缺失的字段使用 dataclass 默认值填充。
        """
        path = Path(path)
        if not path.exists():
            return cls()
        raw = json.loads(path.read_text(encoding="utf-8"))
        # 弹出 match 子配置，单独构造 MatchConfig，避免作为未知字段传给 AppConfig
        match_raw = raw.pop("match", {})
        return cls(**raw, match=MatchConfig(**match_raw))
"""多尺度模板匹配模块，支持截图与模板在宽、高方向独立缩放。"""
from dataclasses import dataclass
import cv2
import numpy as np
from PIL import Image


@dataclass
class MatchResult:
    """
    模板匹配结果数据类。

    属性:
        score: 匹配置信度（TM_CCOEFF_NORMED，范围约 -1~1，越大越匹配）
        x, y: 匹配区域左上角坐标（相对于传入的原始截图）
        width, height: 匹配区域宽高（已按缩放比例调整）
        scale_x, scale_y: 该结果对应的模板缩放比例（支持非等比例拉伸）
    """
    score: float
    x: int
    y: int
    width: int
    height: int
    scale_x: float
    scale_y: float

    @property
    def center(self):
        """返回匹配区域的中心点坐标 (cx, cy)。"""
        return self.x + self.width // 2, self.y + self.height // 2


class MultiScaleMatcher:
    """
    两阶段模板匹配器：缩小截图全屏粗匹配 + 原图局部精匹配。

    设计目标：
    1. 支持多尺度搜索（scale_x / scale_y 独立），适配目标图片的非等比例拉伸；
    2. 通过"粗匹配降采样 + 精匹配 ROI"两级策略，在保证精度的同时大幅降低计算量；
    3. MatchResult 的坐标始终对应传入的原始截图（而非降采样后的图像）。

    典型流程：
        screenshot -> 降采样 -> 全屏多尺度粗匹配 -> 换算回原图 -> 候选 ROI 原分辨率精匹配
    """

    def __init__(self, config):
        """初始化匹配器，保存配置对象（阈值、缩放范围、步长等）。"""
        self.cfg = config

    @staticmethod
    def load_template(path):
        """
        启动时加载一次模板，后续循环复用灰度数组。

        参数:
            path: 模板图片路径
        返回:
            np.ndarray: 灰度模板数组（uint8）
        异常:
            ValueError: 图片无法读取时抛出
        """
        image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
        if image is None:
            raise ValueError(f"无法读取模板图片：{path}")
        return image

    @staticmethod
    def _gray(image):
        """
        将输入图像统一转换为 uint8 灰度 numpy 数组。

        支持两种输入：
        - PIL.Image（截图常见来源）：转 "L" 模式后转 numpy；
        - numpy 数组（模板或 OpenCV 图像）：若为 3 通道则转灰度。

        注意：PIL 截图转 numpy 是 RGB；OpenCV 图片通常是 BGR。
        灰度差异很小，这里统一按 RGB 处理，避免复杂的通道判断。
        """
        if isinstance(image, Image.Image):
            arr = np.asarray(image.convert("L"))
        else:
            arr = np.asarray(image)
            if arr.ndim == 3:
                # PIL 截图转 numpy 是 RGB；OpenCV 图片通常是 BGR。
                # 灰度差异很小，这里统一按 RGB 处理。
                arr = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
        # 确保数据类型为 uint8，便于 OpenCV 处理
        if arr.dtype != np.uint8:
            arr = np.clip(arr, 0, 255).astype(np.uint8)
        return arr

    def _at_scale(self, screen, template, sx, sy):
        """
        在指定缩放比例 (sx, sy) 下对 screen 做一次模板匹配。

        参数:
            screen: 待搜索的灰度图像（可以是降采样图或 ROI）
            template: 灰度模板
            sx, sy: 模板在 x/y 方向的缩放比例（独立，支持非等比例）
        返回:
            MatchResult 或 None（尺寸越界/数值非法时返回 None）
        """
        th, tw = template.shape[:2]
        # 按缩放比例计算模板目标尺寸
        w, h = round(tw * sx), round(th * sy)
        sh, sw = screen.shape[:2]

        # 尺寸过小或超出搜索图像范围时直接跳过，避免无效计算
        if w < self.cfg.min_template_size or h < self.cfg.min_template_size:
            return None
        if w > sw or h > sh:
            return None

        # 缩小用 INTER_AREA（抗锯齿），放大用 INTER_CUBIC（更平滑）
        interpolation = cv2.INTER_AREA if sx < 1 or sy < 1 else cv2.INTER_CUBIC
        resized = cv2.resize(template, (w, h), interpolation=interpolation)

        # 归一化相关系数匹配，得分范围约 -1~1
        result = cv2.matchTemplate(screen, resized, cv2.TM_CCOEFF_NORMED)
        _, score, _, loc = cv2.minMaxLoc(result)

        # 过滤 NaN/Inf 等非法分数
        if not np.isfinite(score):
            return None
        return MatchResult(float(score), loc[0], loc[1], w, h, sx, sy)

    def match(self, screenshot, template):
        """
        对截图执行两阶段多尺度模板匹配。

        参数:
            screenshot: 待搜索截图（PIL.Image 或 numpy 数组）
            template: 模板（PIL.Image 或 numpy 数组，通常来自 load_template）
        返回:
            MatchResult 或 None（尺寸不足或粗匹配失败时返回 None）
        """
        # 统一转灰度
        screen = self._gray(screenshot)
        template = self._gray(template)
        sh, sw = screen.shape[:2]
        th, tw = template.shape[:2]
        cfg = self.cfg

        # 任一维度过小则无法匹配
        if min(sh, sw, th, tw) < cfg.min_template_size:
            return None

        # ---------- 1) 低分辨率全屏粗匹配 ----------
        # 截图像素量降至 1/4（默认 ds=0.5），显著降低全屏多尺度搜索开销
        ds = cfg.screen_scale
        if not 0 < ds <= 1:
            ds = 0.5
        small = cv2.resize(screen, None, fx=ds, fy=ds, interpolation=cv2.INTER_AREA)

        # 在 coarse_step 步长下遍历 (sx, sy) 缩放网格
        scales = np.arange(cfg.scale_min, cfg.scale_max + 1e-9, cfg.coarse_step)
        best_small = None
        for sy in scales:
            for sx in scales:
                # 注意：模板缩放比例需乘以 ds，因为 screen 已被降采样
                item = self._at_scale(small, template, float(sx * ds), float(sy * ds))
                if item and (best_small is None or item.score > best_small.score):
                    best_small = item
        if best_small is None:
            return None

        # 粗匹配结果换算到原图坐标；只在候选区域做精匹配
        approx_x = round(best_small.x / ds)
        approx_y = round(best_small.y / ds)
        approx_w = round(best_small.width / ds)
        approx_h = round(best_small.height / ds)

        # 以粗匹配位置为中心，向外扩展 refine_radius 形成候选 ROI
        radius = max(0, int(cfg.refine_radius))
        left = max(0, approx_x - radius)
        top = max(0, approx_y - radius)
        right = min(sw, approx_x + approx_w + radius)
        bottom = min(sh, approx_y + approx_h + radius)
        roi = screen[top:bottom, left:right]

        # ---------- 2) 原始分辨率 ROI 精匹配 ----------
        # 缩放比例围绕粗匹配结果细化：base 为粗匹配比例换算回原图尺度
        base_x = best_small.scale_x / ds
        base_y = best_small.scale_y / ds
        offsets = np.arange(-cfg.fine_range, cfg.fine_range + 1e-9, cfg.fine_step)
        best = None
        for dy in offsets:
            for dx in offsets:
                # 限制最小缩放比例，避免模板尺寸退化
                sx = max(0.1, base_x + float(dx))
                sy = max(0.1, base_y + float(dy))
                item = self._at_scale(roi, template, sx, sy)
                if item and (best is None or item.score > best.score):
                    # ROI 内坐标需加上 ROI 左上角偏移，还原为整图坐标
                    best = MatchResult(
                        item.score, item.x + left, item.y + top,
                        item.width, item.height, item.scale_x, item.scale_y
                    )

        # 极少数边界/尺寸情况下，精匹配无结果，返回粗匹配的原图坐标作为兜底
        if best is None:
            return MatchResult(
                best_small.score, approx_x, approx_y, approx_w, approx_h,
                base_x, base_y
            )
        return best
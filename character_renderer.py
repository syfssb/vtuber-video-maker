"""
角色渲染模块 - 程序化绘制二次元风格角色并实现动画

通过 Pillow 绘制多层合成的二次元小姐姐角色，
支持口型同步、眨眼、呼吸等动画效果。

设计思路：
- 角色由多个图层（头发、脸、眼睛、嘴、身体等）组成
- 每帧根据动画参数重新合成图层
- 支持自定义角色配色和背景
"""

import math
import os
import random
from dataclasses import dataclass, field
from typing import Optional

from PIL import Image, ImageDraw, ImageFilter, ImageFont


@dataclass(frozen=True)
class CharacterStyle:
    """角色外观配置"""
    # 画布尺寸
    width: int = 1920
    height: int = 1080

    # 角色位置（中心点，相对于画布）
    char_center_x: float = 0.5  # 0.0-1.0
    char_center_y: float = 0.55  # 0.0-1.0
    char_scale: float = 1.0

    # 配色
    hair_color: str = "#4a2060"        # 发色（深紫）
    hair_highlight: str = "#7b3fa0"    # 发色高光
    skin_color: str = "#ffe0d0"        # 肤色
    skin_shadow: str = "#f0c8b8"       # 肤色阴影
    eye_color: str = "#6040c0"         # 瞳色
    eye_highlight: str = "#a080ff"     # 瞳色高光
    lip_color: str = "#e07080"         # 唇色
    blush_color: str = "#ffb0b0"       # 腮红
    outfit_color: str = "#4060c0"      # 服装主色
    outfit_accent: str = "#6080e0"     # 服装装饰色

    # 背景
    bg_color: str = "#e8f0ff"          # 背景色
    bg_gradient_top: str = "#d0e0ff"   # 背景渐变顶部
    bg_gradient_bottom: str = "#f0f0ff"  # 背景渐变底部


@dataclass(frozen=True)
class AnimationState:
    """单帧动画状态"""
    mouth_open: float = 0.0    # 口型开合度 [0.0, 1.0]
    eye_open: float = 1.0      # 眼睛开合度 [0.0, 1.0]
    head_tilt: float = 0.0     # 头部倾斜角度（度）
    breath: float = 0.0        # 呼吸相位 [0.0, 1.0]
    bounce: float = 0.0        # 上下弹跳 [-1.0, 1.0]


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    """十六进制颜色转 RGB 元组"""
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))


def _hex_to_rgba(hex_color: str, alpha: int = 255) -> tuple[int, int, int, int]:
    """十六进制颜色转 RGBA 元组"""
    r, g, b = _hex_to_rgb(hex_color)
    return (r, g, b, alpha)


class CharacterRenderer:
    """
    二次元角色渲染器

    使用 Pillow 程序化绘制角色的各个部分，
    根据动画状态参数逐帧生成图像。
    """

    def __init__(self, style: Optional[CharacterStyle] = None):
        self.style = style or CharacterStyle()
        self._w = self.style.width
        self._h = self.style.height

        # 角色基础尺寸
        base_scale = min(self._w, self._h) * 0.4 * self.style.char_scale
        self._scale = base_scale

        # 角色中心位置
        self._cx = int(self._w * self.style.char_center_x)
        self._cy = int(self._h * self.style.char_center_y)

    def render_frame(self, state: AnimationState) -> Image.Image:
        """
        渲染单帧角色图像

        Args:
            state: 当前帧的动画状态

        Returns:
            PIL Image (RGBA)
        """
        # 创建画布
        img = Image.new("RGBA", (self._w, self._h), (0, 0, 0, 0))

        # 绘制背景
        self._draw_background(img)

        # 计算呼吸偏移
        breath_offset_y = math.sin(state.breath * math.pi * 2) * 3
        bounce_offset_y = state.bounce * 5

        offset_y = breath_offset_y + bounce_offset_y

        # 从下到上绘制各层
        self._draw_body(img, offset_y)
        self._draw_neck(img, offset_y)
        self._draw_face(img, state, offset_y)
        self._draw_back_hair(img, offset_y, state.head_tilt)
        self._draw_eyes(img, state, offset_y)
        self._draw_mouth(img, state, offset_y)
        self._draw_blush(img, offset_y)
        self._draw_front_hair(img, offset_y, state.head_tilt)

        return img

    def _draw_background(self, img: Image.Image):
        """绘制渐变背景"""
        draw = ImageDraw.Draw(img)
        top = _hex_to_rgb(self.style.bg_gradient_top)
        bottom = _hex_to_rgb(self.style.bg_gradient_bottom)

        for y in range(self._h):
            ratio = y / self._h
            r = int(top[0] + (bottom[0] - top[0]) * ratio)
            g = int(top[1] + (bottom[1] - top[1]) * ratio)
            b = int(top[2] + (bottom[2] - top[2]) * ratio)
            draw.line([(0, y), (self._w, y)], fill=(r, g, b, 255))

    def _draw_body(self, img: Image.Image, offset_y: float):
        """绘制身体/服装"""
        draw = ImageDraw.Draw(img)
        s = self._scale
        cx, cy = self._cx, self._cy + int(offset_y)

        # 肩膀和上半身
        body_top = cy + int(s * 0.35)
        body_width = int(s * 0.55)
        body_height = int(s * 1.2)

        # 服装主体（梯形）
        outfit_color = _hex_to_rgba(self.style.outfit_color)
        points = [
            (cx - body_width // 2, body_top),
            (cx + body_width // 2, body_top),
            (cx + int(body_width * 0.7), body_top + body_height),
            (cx - int(body_width * 0.7), body_top + body_height),
        ]
        draw.polygon(points, fill=outfit_color)

        # 领口装饰
        accent_color = _hex_to_rgba(self.style.outfit_accent)
        collar_w = int(s * 0.12)
        collar_points = [
            (cx, body_top + int(s * 0.15)),
            (cx - collar_w, body_top),
            (cx + collar_w, body_top),
        ]
        draw.polygon(collar_points, fill=accent_color)

        # 蝴蝶结装饰
        bow_y = body_top + int(s * 0.02)
        bow_size = int(s * 0.08)
        # 左翼
        draw.ellipse(
            [cx - bow_size * 2, bow_y - bow_size,
             cx - bow_size // 2, bow_y + bow_size],
            fill=_hex_to_rgba(self.style.lip_color),
        )
        # 右翼
        draw.ellipse(
            [cx + bow_size // 2, bow_y - bow_size,
             cx + bow_size * 2, bow_y + bow_size],
            fill=_hex_to_rgba(self.style.lip_color),
        )
        # 中心结
        draw.ellipse(
            [cx - bow_size // 2, bow_y - bow_size // 2,
             cx + bow_size // 2, bow_y + bow_size // 2],
            fill=_hex_to_rgba(self.style.lip_color),
        )

    def _draw_neck(self, img: Image.Image, offset_y: float):
        """绘制脖子"""
        draw = ImageDraw.Draw(img)
        s = self._scale
        cx, cy = self._cx, self._cy + int(offset_y)

        neck_w = int(s * 0.08)
        neck_top = cy + int(s * 0.25)
        neck_bottom = cy + int(s * 0.38)
        skin = _hex_to_rgba(self.style.skin_color)

        draw.rectangle(
            [cx - neck_w, neck_top, cx + neck_w, neck_bottom],
            fill=skin,
        )

    def _draw_face(self, img: Image.Image, state: AnimationState, offset_y: float):
        """绘制脸部轮廓"""
        draw = ImageDraw.Draw(img)
        s = self._scale
        cx, cy = self._cx, self._cy + int(offset_y)

        # 脸部（椭圆形）
        face_w = int(s * 0.3)
        face_h = int(s * 0.35)
        skin = _hex_to_rgba(self.style.skin_color)
        shadow = _hex_to_rgba(self.style.skin_shadow)

        # 脸部阴影
        draw.ellipse(
            [cx - face_w - 2, cy - face_h + 2,
             cx + face_w + 2, cy + face_h + 2],
            fill=shadow,
        )
        # 脸部主体
        draw.ellipse(
            [cx - face_w, cy - face_h,
             cx + face_w, cy + face_h],
            fill=skin,
        )

    def _draw_eyes(self, img: Image.Image, state: AnimationState, offset_y: float):
        """绘制眼睛（支持眨眼动画）"""
        draw = ImageDraw.Draw(img)
        s = self._scale
        cx, cy = self._cx, self._cy + int(offset_y)

        eye_spacing = int(s * 0.13)
        eye_w = int(s * 0.09)
        eye_h_max = int(s * 0.12)
        eye_h = max(int(eye_h_max * state.eye_open), 2)

        eye_y = cy - int(s * 0.05)

        for side in (-1, 1):
            ex = cx + side * eye_spacing

            if state.eye_open < 0.15:
                # 闭眼 - 画一条线
                draw.line(
                    [(ex - eye_w, eye_y), (ex + eye_w, eye_y)],
                    fill=_hex_to_rgba("#403050"), width=3,
                )
                continue

            # 眼白
            draw.ellipse(
                [ex - eye_w, eye_y - eye_h,
                 ex + eye_w, eye_y + eye_h],
                fill=(255, 255, 255, 255),
            )

            # 瞳孔
            pupil_w = int(eye_w * 0.65)
            pupil_h = int(eye_h * 0.7)
            pupil_color = _hex_to_rgba(self.style.eye_color)
            draw.ellipse(
                [ex - pupil_w, eye_y - pupil_h,
                 ex + pupil_w, eye_y + pupil_h],
                fill=pupil_color,
            )

            # 瞳孔内核（深色）
            inner_w = int(pupil_w * 0.5)
            inner_h = int(pupil_h * 0.5)
            draw.ellipse(
                [ex - inner_w, eye_y - inner_h,
                 ex + inner_w, eye_y + inner_h],
                fill=_hex_to_rgba("#201030"),
            )

            # 高光点
            hl_size = int(eye_w * 0.25)
            hl_x = ex - int(eye_w * 0.25)
            hl_y = eye_y - int(eye_h * 0.35)
            draw.ellipse(
                [hl_x, hl_y, hl_x + hl_size, hl_y + hl_size],
                fill=(255, 255, 255, 230),
            )

            # 小高光
            hl2_size = int(eye_w * 0.15)
            hl2_x = ex + int(eye_w * 0.2)
            hl2_y = eye_y + int(eye_h * 0.1)
            draw.ellipse(
                [hl2_x, hl2_y, hl2_x + hl2_size, hl2_y + hl2_size],
                fill=(255, 255, 255, 180),
            )

            # 上眼睑线条
            draw.arc(
                [ex - eye_w - 2, eye_y - eye_h - 2,
                 ex + eye_w + 2, eye_y + eye_h + 2],
                start=200, end=340,
                fill=_hex_to_rgba("#403050"), width=3,
            )

            # 睫毛
            lash_len = int(eye_w * 0.3)
            for angle in [-30, -15, 0, 15]:
                rad = math.radians(angle - 90)
                lx = ex + side * eye_w
                ly = eye_y - int(eye_h * 0.3)
                draw.line(
                    [(lx, ly),
                     (lx + int(math.cos(rad) * lash_len * side),
                      ly + int(math.sin(rad) * lash_len))],
                    fill=_hex_to_rgba("#403050"), width=2,
                )

    def _draw_mouth(self, img: Image.Image, state: AnimationState, offset_y: float):
        """绘制嘴巴（支持口型同步）"""
        draw = ImageDraw.Draw(img)
        s = self._scale
        cx, cy = self._cx, self._cy + int(offset_y)

        mouth_y = cy + int(s * 0.15)
        mouth_w = int(s * 0.06)
        lip_color = _hex_to_rgba(self.style.lip_color)

        if state.mouth_open < 0.1:
            # 闭嘴 - 微笑弧线
            draw.arc(
                [cx - mouth_w, mouth_y - int(s * 0.02),
                 cx + mouth_w, mouth_y + int(s * 0.04)],
                start=0, end=180,
                fill=lip_color, width=2,
            )
        else:
            # 张嘴 - 椭圆
            mouth_h = int(s * 0.04 * state.mouth_open + s * 0.01)
            open_w = int(mouth_w * (0.6 + state.mouth_open * 0.4))

            # 嘴巴内部（深色）
            draw.ellipse(
                [cx - open_w, mouth_y - mouth_h,
                 cx + open_w, mouth_y + mouth_h],
                fill=_hex_to_rgba("#401020"),
            )

            # 上唇
            draw.arc(
                [cx - open_w - 2, mouth_y - mouth_h - 2,
                 cx + open_w + 2, mouth_y + mouth_h + 2],
                start=180, end=360,
                fill=lip_color, width=2,
            )

            # 舌头（大张嘴时）
            if state.mouth_open > 0.5:
                tongue_w = int(open_w * 0.6)
                tongue_h = int(mouth_h * 0.5)
                tongue_y = mouth_y + int(mouth_h * 0.2)
                draw.ellipse(
                    [cx - tongue_w, tongue_y,
                     cx + tongue_w, tongue_y + tongue_h],
                    fill=_hex_to_rgba("#e08080"),
                )

    def _draw_blush(self, img: Image.Image, offset_y: float):
        """绘制腮红"""
        s = self._scale
        cx, cy = self._cx, self._cy + int(offset_y)

        blush_size = int(s * 0.06)
        blush_y = cy + int(s * 0.08)
        blush_spacing = int(s * 0.18)

        # 创建半透明腮红层
        blush_layer = Image.new("RGBA", (self._w, self._h), (0, 0, 0, 0))
        blush_draw = ImageDraw.Draw(blush_layer)
        blush_color = _hex_to_rgba(self.style.blush_color, 80)

        for side in (-1, 1):
            bx = cx + side * blush_spacing
            blush_draw.ellipse(
                [bx - blush_size, blush_y - blush_size // 2,
                 bx + blush_size, blush_y + blush_size // 2],
                fill=blush_color,
            )

        # 模糊腮红
        blush_layer = blush_layer.filter(ImageFilter.GaussianBlur(radius=8))
        img.alpha_composite(blush_layer)

    def _draw_back_hair(self, img: Image.Image, offset_y: float, head_tilt: float):
        """绘制后层头发"""
        draw = ImageDraw.Draw(img)
        s = self._scale
        cx, cy = self._cx, self._cy + int(offset_y)

        hair_color = _hex_to_rgba(self.style.hair_color)
        hair_top = cy - int(s * 0.42)
        hair_w = int(s * 0.38)

        # 后发（大椭圆）
        draw.ellipse(
            [cx - hair_w, hair_top,
             cx + hair_w, cy + int(s * 0.3)],
            fill=hair_color,
        )

        # 长发尾部（两侧垂下的头发）
        strand_w = int(s * 0.1)
        for side in (-1, 1):
            sx = cx + side * int(s * 0.28)
            points = [
                (sx, cy - int(s * 0.05)),
                (sx + side * strand_w, cy + int(s * 0.5)),
                (sx + side * int(strand_w * 0.3), cy + int(s * 0.7)),
                (sx - side * int(strand_w * 0.2), cy + int(s * 0.45)),
            ]
            draw.polygon(points, fill=hair_color)

    def _draw_front_hair(self, img: Image.Image, offset_y: float, head_tilt: float):
        """绘制前层头发（刘海）"""
        draw = ImageDraw.Draw(img)
        s = self._scale
        cx, cy = self._cx, self._cy + int(offset_y)

        hair_color = _hex_to_rgba(self.style.hair_color)
        highlight = _hex_to_rgba(self.style.hair_highlight, 120)

        hair_top = cy - int(s * 0.4)
        bang_bottom = cy - int(s * 0.02)

        # 刘海（多个三角形/弧形组合）
        bang_count = 7
        bang_total_w = int(s * 0.35)

        for i in range(bang_count):
            ratio = i / bang_count
            bx = cx - bang_total_w + int(ratio * bang_total_w * 2)
            tip_offset = int(s * 0.04) * (1 if i % 2 == 0 else -1)

            points = [
                (bx - int(s * 0.06), hair_top + int(s * 0.05)),
                (bx + int(s * 0.06), hair_top + int(s * 0.05)),
                (bx + tip_offset, bang_bottom + int(s * 0.02 * (i % 3))),
            ]
            draw.polygon(points, fill=hair_color)

        # 头顶圆弧
        draw.ellipse(
            [cx - int(s * 0.32), hair_top - int(s * 0.05),
             cx + int(s * 0.32), hair_top + int(s * 0.2)],
            fill=hair_color,
        )

        # 发光高光
        hl_layer = Image.new("RGBA", (self._w, self._h), (0, 0, 0, 0))
        hl_draw = ImageDraw.Draw(hl_layer)
        hl_w = int(s * 0.15)
        hl_h = int(s * 0.03)
        hl_y = hair_top + int(s * 0.08)
        hl_draw.ellipse(
            [cx - hl_w, hl_y, cx + hl_w, hl_y + hl_h],
            fill=highlight,
        )
        hl_layer = hl_layer.filter(ImageFilter.GaussianBlur(radius=5))
        img.alpha_composite(hl_layer)

        # 侧发帘（脸两侧的头发）
        for side in (-1, 1):
            sx = cx + side * int(s * 0.25)
            side_points = [
                (sx, hair_top + int(s * 0.1)),
                (sx + side * int(s * 0.08), cy + int(s * 0.2)),
                (sx + side * int(s * 0.03), cy + int(s * 0.35)),
                (sx - side * int(s * 0.02), cy + int(s * 0.15)),
            ]
            draw.polygon(side_points, fill=hair_color)

        # 呆毛（头顶的小翘毛）
        ahoge_base_x = cx + int(s * 0.02)
        ahoge_base_y = hair_top - int(s * 0.02)
        ahoge_points = [
            (ahoge_base_x - int(s * 0.02), ahoge_base_y),
            (ahoge_base_x + int(s * 0.06), ahoge_base_y - int(s * 0.15)),
            (ahoge_base_x + int(s * 0.02), ahoge_base_y),
        ]
        draw.polygon(ahoge_points, fill=hair_color)


def generate_animation_states(
    mouth_timeline: list[float],
    fps: int = 30,
    seed: int = 42,
) -> list[AnimationState]:
    """
    生成完整的动画状态序列

    Args:
        mouth_timeline: 逐帧口型开合度
        fps: 帧率
        seed: 随机种子（确保可复现）

    Returns:
        逐帧动画状态列表
    """
    rng = random.Random(seed)
    total_frames = len(mouth_timeline)
    states = []

    # 预生成眨眼时间点
    blink_times = []
    t = rng.uniform(1.5, 3.0)  # 第一次眨眼
    while t * fps < total_frames:
        blink_times.append(int(t * fps))
        t += rng.uniform(2.0, 5.0)  # 眨眼间隔

    blink_duration = int(0.15 * fps)  # 眨眼持续帧数

    for frame_idx in range(total_frames):
        time_sec = frame_idx / fps

        # 口型
        mouth_open = mouth_timeline[frame_idx]

        # 眨眼
        eye_open = 1.0
        for bt in blink_times:
            dist = abs(frame_idx - bt)
            if dist < blink_duration:
                # 使用余弦函数平滑眨眼
                progress = dist / blink_duration
                eye_open = min(eye_open, progress)

        # 呼吸（缓慢正弦波）
        breath = (time_sec * 0.5) % 1.0  # 2秒一个呼吸周期

        # 头部微微晃动
        head_tilt = math.sin(time_sec * 0.8) * 2.0

        # 说话时的微小弹跳
        bounce = mouth_open * 0.3 * math.sin(time_sec * 6)

        states.append(AnimationState(
            mouth_open=mouth_open,
            eye_open=eye_open,
            head_tilt=head_tilt,
            breath=breath,
            bounce=bounce,
        ))

    return states


if __name__ == "__main__":
    # 测试渲染单帧
    renderer = CharacterRenderer()

    # 闭嘴状态
    frame_closed = renderer.render_frame(AnimationState(mouth_open=0.0))
    frame_closed.save("/tmp/char_test_closed.png")

    # 张嘴状态
    frame_open = renderer.render_frame(AnimationState(mouth_open=0.8))
    frame_open.save("/tmp/char_test_open.png")

    # 眨眼状态
    frame_blink = renderer.render_frame(AnimationState(eye_open=0.0))
    frame_blink.save("/tmp/char_test_blink.png")

    print("测试帧已保存到 /tmp/char_test_*.png")

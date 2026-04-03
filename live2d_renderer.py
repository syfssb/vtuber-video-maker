"""
Live2D 离屏渲染模块

使用 live2d-py + GLFW 隐藏窗口 + FBO 实现 Live2D 模型的
离屏渲染，支持口型同步和逐帧导出。

核心流程：
1. 创建 GLFW 隐藏窗口（不弹出）
2. 初始化 Live2D 运行时
3. 加载模型并设置参数
4. 逐帧渲染到 FBO，通过 glReadPixels 读取像素数据
5. 输出为 PIL Image 或直接管道到 ffmpeg
"""

import math
import os
from dataclasses import dataclass
from typing import Optional

import glfw
import numpy as np
from OpenGL.GL import *
from PIL import Image

import live2d.v3 as live2d
from live2d.v3 import LAppModel, StandardParams


@dataclass(frozen=True)
class RenderConfig:
    """渲染配置"""
    width: int = 1920
    height: int = 1080
    fps: int = 30
    bg_color: tuple[float, float, float, float] = (0.88, 0.94, 1.0, 1.0)  # 淡蓝背景
    model_scale: float = 1.4       # 模型缩放（1.4 保证全身入镜）
    model_offset_x: float = 0.0    # 模型水平偏移
    model_offset_y: float = -0.6   # 模型垂直偏移（负值向下）
    auto_blink: bool = True        # 自动眨眼
    auto_breath: bool = True       # 自动呼吸


class Live2DOffscreenRenderer:
    """
    Live2D 离屏渲染器

    创建隐藏的 GLFW 窗口用于 OpenGL 渲染，
    将 Live2D 模型渲染到 FBO 并读取像素数据。
    """

    def __init__(self, model_json_path: str, config: Optional[RenderConfig] = None):
        """
        初始化渲染器

        Args:
            model_json_path: Live2D model3.json 文件路径
            config: 渲染配置
        """
        self._config = config or RenderConfig()
        self._model_path = model_json_path
        self._window = None
        self._model: Optional[LAppModel] = None
        self._fbo = None
        self._fbo_texture = None
        self._initialized = False

    def initialize(self):
        """初始化 OpenGL 上下文和 Live2D 运行时"""
        if self._initialized:
            return

        # 初始化 GLFW
        if not glfw.init():
            raise RuntimeError("GLFW 初始化失败")

        # 使用默认 OpenGL 版本（2.1 Legacy Profile）
        # live2d-py 内置 shader 使用 GLSL 1.20，需要 Legacy Profile
        # macOS 不设置 Core Profile 时默认提供 OpenGL 2.1
        glfw.default_window_hints()
        # 关键：窗口不可见
        glfw.window_hint(glfw.VISIBLE, glfw.FALSE)

        # 创建隐藏窗口
        self._window = glfw.create_window(
            self._config.width, self._config.height,
            "Live2D Offscreen", None, None,
        )
        if not self._window:
            glfw.terminate()
            raise RuntimeError("GLFW 创建窗口失败")

        glfw.make_context_current(self._window)

        # 初始化 Live2D（顺序很重要：init -> glInit -> 加载模型）
        live2d.setLogLevel(3)  # 只显示 ERROR 级别日志
        live2d.init()
        live2d.glInit()

        # 创建 FBO
        self._setup_fbo()

        # 加载模型
        self._load_model()

        self._initialized = True

    def _setup_fbo(self):
        """创建 Framebuffer Object 用于离屏渲染"""
        w, h = self._config.width, self._config.height

        # 创建 FBO
        self._fbo = glGenFramebuffers(1)
        glBindFramebuffer(GL_FRAMEBUFFER, self._fbo)

        # 创建颜色附件纹理
        self._fbo_texture = glGenTextures(1)
        glBindTexture(GL_TEXTURE_2D, self._fbo_texture)
        glTexImage2D(
            GL_TEXTURE_2D, 0, GL_RGBA, w, h, 0,
            GL_RGBA, GL_UNSIGNED_BYTE, None,
        )
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
        glFramebufferTexture2D(
            GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0,
            GL_TEXTURE_2D, self._fbo_texture, 0,
        )

        # 检查 FBO 完整性
        status = glCheckFramebufferStatus(GL_FRAMEBUFFER)
        if status != GL_FRAMEBUFFER_COMPLETE:
            raise RuntimeError(f"FBO 不完整，状态: {status}")

        glBindFramebuffer(GL_FRAMEBUFFER, 0)

    def _load_model(self):
        """加载 Live2D 模型"""
        self._model = LAppModel()
        self._model.LoadModelJson(self._model_path)

        # 设置模型参数
        self._model.SetScale(self._config.model_scale)
        self._model.SetOffset(
            self._config.model_offset_x,
            self._config.model_offset_y,
        )

        # 设置自动动画
        self._model.SetAutoBlinkEnable(self._config.auto_blink)
        self._model.SetAutoBreathEnable(self._config.auto_breath)

        # 调整模型大小
        self._model.Resize(self._config.width, self._config.height)

    def render_frame(
        self,
        mouth_open: float = 0.0,
        delta_time: float = None,
    ) -> Image.Image:
        """
        渲染单帧并返回 PIL Image

        Args:
            mouth_open: 口型开合度 [0.0, 1.0]
            delta_time: 时间增量（秒），用于内部动画更新

        Returns:
            PIL Image (RGBA)
        """
        if not self._initialized:
            raise RuntimeError("渲染器未初始化，请先调用 initialize()")

        w, h = self._config.width, self._config.height

        if delta_time is None:
            delta_time = 1.0 / self._config.fps

        # 设置口型参数
        self._model.SetParameterValue(
            StandardParams.ParamMouthOpenY, mouth_open,
        )

        # 渲染到 FBO
        glBindFramebuffer(GL_FRAMEBUFFER, self._fbo)
        glViewport(0, 0, w, h)

        # 使用 live2d 的 clearBuffer 清除（设置背景色后清除）
        r, g, b, a = self._config.bg_color
        glClearColor(r, g, b, a)
        live2d.clearBuffer(r, g, b, a)

        # 更新并绘制模型
        self._model.Update()
        self._model.Draw()

        # 从 FBO 读取像素
        pixels = glReadPixels(0, 0, w, h, GL_RGBA, GL_UNSIGNED_BYTE)
        image = Image.frombytes("RGBA", (w, h), pixels)
        # OpenGL 坐标系 Y 轴翻转
        image = image.transpose(Image.FLIP_TOP_BOTTOM)

        glBindFramebuffer(GL_FRAMEBUFFER, 0)

        return image

    def render_frame_raw(
        self,
        mouth_open: float = 0.0,
        delta_time: float = None,
    ) -> bytes:
        """
        渲染单帧并返回原始 RGB 字节数据（用于 ffmpeg 管道）

        Args:
            mouth_open: 口型开合度 [0.0, 1.0]
            delta_time: 时间增量

        Returns:
            RGB 原始字节数据
        """
        image = self.render_frame(mouth_open, delta_time)
        # 转换为 RGB（去掉 alpha 通道）
        return image.convert("RGB").tobytes()

    def dispose(self):
        """释放资源"""
        if self._model:
            del self._model
            self._model = None

        if self._fbo:
            glDeleteFramebuffers(1, [self._fbo])
            self._fbo = None

        if self._fbo_texture:
            glDeleteTextures(1, [self._fbo_texture])
            self._fbo_texture = None

        if self._initialized:
            live2d.glRelease()
            live2d.dispose()

        if self._window:
            glfw.destroy_window(self._window)
            self._window = None

        glfw.terminate()
        self._initialized = False

    def __enter__(self):
        self.initialize()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.dispose()
        return False


if __name__ == "__main__":
    from download_model import get_model_path

    # 下载/获取模型
    model_path = get_model_path()
    print(f"模型路径: {model_path}")

    # 测试离屏渲染
    config = RenderConfig(width=960, height=540)

    with Live2DOffscreenRenderer(model_path, config) as renderer:
        # 渲染闭嘴帧
        frame1 = renderer.render_frame(mouth_open=0.0)
        frame1.save("/tmp/live2d_test_closed.png")
        print("闭嘴帧已保存")

        # 渲染张嘴帧
        frame2 = renderer.render_frame(mouth_open=0.8)
        frame2.save("/tmp/live2d_test_open.png")
        print("张嘴帧已保存")

    print("测试完成")

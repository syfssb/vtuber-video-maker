"""
视频合成模块 - 使用 ffmpeg 将帧序列和音频合成为 mp4 视频

支持：
- 逐帧 PNG 序列 + 音频 → mp4
- 可配置分辨率、帧率、编码参数
- 进度回调
"""

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from PIL import Image


def _find_ffmpeg() -> str:
    """查找 ffmpeg 可执行文件路径"""
    path = shutil.which("ffmpeg")
    if not path:
        raise RuntimeError(
            "未找到 ffmpeg，请安装: brew install ffmpeg (macOS) "
            "或参考 https://ffmpeg.org/download.html"
        )
    return path


@dataclass(frozen=True)
class VideoConfig:
    """视频输出配置"""
    width: int = 1920
    height: int = 1080
    fps: int = 30
    codec: str = "libx264"        # 视频编码器
    preset: str = "medium"        # 编码速度/质量权衡
    crf: int = 23                 # 质量因子（0-51，越小质量越高）
    audio_codec: str = "aac"      # 音频编码器
    audio_bitrate: str = "192k"   # 音频比特率
    pixel_format: str = "yuv420p" # 像素格式（兼容性最好）
    ffmpeg_path: str = ""         # 留空则自动查找


def render_frames_to_directory(
    frames: list[Image.Image],
    output_dir: str,
    on_progress: Optional[Callable[[int, int], None]] = None,
) -> str:
    """
    将帧序列保存为 PNG 文件到指定目录

    Args:
        frames: PIL Image 列表
        output_dir: 输出目录
        on_progress: 进度回调 (current, total)

    Returns:
        帧文件模式字符串（如 '/path/frame_%06d.png'）
    """
    os.makedirs(output_dir, exist_ok=True)
    total = len(frames)

    for i, frame in enumerate(frames):
        frame_path = os.path.join(output_dir, f"frame_{i:06d}.png")
        # 确保是 RGB 模式以兼容视频编码
        if frame.mode == "RGBA":
            # 将 RGBA 合成到白色背景上
            bg = Image.new("RGB", frame.size, (255, 255, 255))
            bg.paste(frame, mask=frame.split()[3])
            bg.save(frame_path, "PNG")
        else:
            frame.save(frame_path, "PNG")

        if on_progress and (i % 10 == 0 or i == total - 1):
            on_progress(i + 1, total)

    return os.path.join(output_dir, "frame_%06d.png")


def compose_video(
    frame_pattern: str,
    audio_path: str,
    output_path: str,
    config: Optional[VideoConfig] = None,
) -> str:
    """
    使用 ffmpeg 合成最终视频

    Args:
        frame_pattern: 帧文件模式（如 '/path/frame_%06d.png'）
        audio_path: 音频文件路径
        output_path: 输出视频路径
        config: 视频配置

    Returns:
        输出视频的绝对路径
    """
    config = config or VideoConfig()
    ffmpeg = config.ffmpeg_path or _find_ffmpeg()
    output_path = os.path.abspath(output_path)
    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    cmd = [
        ffmpeg,
        "-y",  # 覆盖已有文件
        "-framerate", str(config.fps),
        "-i", frame_pattern,
        "-i", audio_path,
        "-c:v", config.codec,
        "-preset", config.preset,
        "-crf", str(config.crf),
        "-c:a", config.audio_codec,
        "-b:a", config.audio_bitrate,
        "-pix_fmt", config.pixel_format,
        "-shortest",  # 以最短流为准
        "-movflags", "+faststart",  # 支持网络播放
        output_path,
    ]

    print(f"[ffmpeg] 开始合成视频...")
    print(f"[ffmpeg] 命令: {' '.join(cmd)}")

    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
    )

    if result.returncode != 0:
        raise RuntimeError(
            f"ffmpeg 合成失败 (exit code {result.returncode}):\n"
            f"{result.stderr}"
        )

    # 获取输出文件大小
    file_size = os.path.getsize(output_path)
    print(f"[ffmpeg] 视频合成完成: {output_path}")
    print(f"[ffmpeg] 文件大小: {file_size / 1024 / 1024:.1f} MB")

    return output_path


def compose_video_pipe(
    frames: list[Image.Image],
    audio_path: str,
    output_path: str,
    config: Optional[VideoConfig] = None,
    on_progress: Optional[Callable[[int, int], None]] = None,
) -> str:
    """
    通过 stdin pipe 直接将帧数据传给 ffmpeg，避免大量磁盘 IO

    Args:
        frames: PIL Image 列表
        audio_path: 音频文件路径
        output_path: 输出视频路径
        config: 视频配置
        on_progress: 进度回调

    Returns:
        输出视频的绝对路径
    """
    config = config or VideoConfig()
    ffmpeg = config.ffmpeg_path or _find_ffmpeg()
    output_path = os.path.abspath(output_path)
    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    cmd = [
        ffmpeg,
        "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-s", f"{config.width}x{config.height}",
        "-pix_fmt", "rgb24",
        "-r", str(config.fps),
        "-i", "-",  # stdin
        "-i", audio_path,
        "-c:v", config.codec,
        "-preset", config.preset,
        "-crf", str(config.crf),
        "-c:a", config.audio_codec,
        "-b:a", config.audio_bitrate,
        "-pix_fmt", config.pixel_format,
        "-shortest",
        "-movflags", "+faststart",
        output_path,
    ]

    print(f"[ffmpeg] 开始通过管道合成视频...")

    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    total = len(frames)
    try:
        for i, frame in enumerate(frames):
            # 转换为 RGB 原始数据
            if frame.mode == "RGBA":
                bg = Image.new("RGB", frame.size, (255, 255, 255))
                bg.paste(frame, mask=frame.split()[3])
                rgb_frame = bg
            elif frame.mode != "RGB":
                rgb_frame = frame.convert("RGB")
            else:
                rgb_frame = frame

            # 确保尺寸匹配
            if rgb_frame.size != (config.width, config.height):
                rgb_frame = rgb_frame.resize(
                    (config.width, config.height), Image.LANCZOS
                )

            proc.stdin.write(rgb_frame.tobytes())

            if on_progress and (i % 10 == 0 or i == total - 1):
                on_progress(i + 1, total)
    except BrokenPipeError:
        proc.stdin.close()
        proc.wait()
        stderr = proc.stderr.read()
        proc.stdout.close()
        proc.stderr.close()
        raise RuntimeError(f"ffmpeg 进程意外退出:\n{stderr.decode()}")

    proc.stdin.close()
    proc.wait()
    stderr = proc.stderr.read()
    proc.stdout.close()
    proc.stderr.close()

    if proc.returncode != 0:
        raise RuntimeError(
            f"ffmpeg 合成失败 (exit code {proc.returncode}):\n"
            f"{stderr.decode()}"
        )

    file_size = os.path.getsize(output_path)
    print(f"[ffmpeg] 视频合成完成: {output_path}")
    print(f"[ffmpeg] 文件大小: {file_size / 1024 / 1024:.1f} MB")

    return output_path

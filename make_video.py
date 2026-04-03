#!/usr/bin/env python3
"""
全自动二次元小姐姐视频生成器

用法：
    python make_video.py --text "大家好，今天来给大家讲一个有趣的话题"
    python make_video.py --text "你好世界" --voice xiaoxiao --output my_video.mp4
    python make_video.py --file input.txt --resolution 1280x720

一行命令，自动生成：二次元小姐姐说话视频（Live2D 模型 + 口型同步 + Edge-TTS 语音）
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time

from tts_engine import generate_speech, compute_mouth_values_from_audio, VOICE_OPTIONS
from live2d_renderer import Live2DOffscreenRenderer, RenderConfig
from video_composer import VideoConfig
from download_model import get_model_path


def _hex_to_gl_color(hex_color: str) -> tuple[float, float, float, float]:
    """十六进制颜色转 OpenGL RGBA 浮点数"""
    h = hex_color.lstrip("#")
    r = int(h[0:2], 16) / 255.0
    g = int(h[2:4], 16) / 255.0
    b = int(h[4:6], 16) / 255.0
    return (r, g, b, 1.0)


def parse_resolution(value: str) -> tuple[int, int]:
    """解析分辨率字符串（如 '1920x1080'）"""
    parts = value.lower().split("x")
    if len(parts) != 2:
        raise argparse.ArgumentTypeError(
            f"分辨率格式错误: {value}，应为 WIDTHxHEIGHT（如 1920x1080）"
        )
    try:
        w, h = int(parts[0]), int(parts[1])
        if w <= 0 or h <= 0:
            raise ValueError
        return w, h
    except ValueError:
        raise argparse.ArgumentTypeError(f"分辨率数值无效: {value}")


def build_parser() -> argparse.ArgumentParser:
    """构建命令行参数解析器"""
    parser = argparse.ArgumentParser(
        description="全自动二次元小姐姐视频生成器",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )

    # 文本输入（二选一）
    text_group = parser.add_mutually_exclusive_group(required=True)
    text_group.add_argument(
        "--text", "-t",
        type=str,
        help="要朗读的文本内容",
    )
    text_group.add_argument(
        "--file", "-f",
        type=str,
        help="包含文本内容的文件路径",
    )

    # 语音配置
    parser.add_argument(
        "--voice", "-v",
        type=str,
        default="xiaoyi",
        help=f"声音选择（默认: xiaoyi）。可选: {', '.join(VOICE_OPTIONS.keys())}",
    )
    parser.add_argument(
        "--rate",
        type=str,
        default="+0%",
        help="语速调整（如 '+10%%', '-20%%'，默认: +0%%）",
    )
    parser.add_argument(
        "--volume",
        type=str,
        default="+0%",
        help="音量调整（如 '+10%%', '-20%%'，默认: +0%%）",
    )

    # 视频配置
    parser.add_argument(
        "--output", "-o",
        type=str,
        default="output.mp4",
        help="输出视频路径（默认: output.mp4）",
    )
    parser.add_argument(
        "--resolution",
        type=parse_resolution,
        default=(1920, 1080),
        help="视频分辨率（默认: 1920x1080）",
    )
    parser.add_argument(
        "--fps",
        type=int,
        default=30,
        help="视频帧率（默认: 30）",
    )
    parser.add_argument(
        "--crf",
        type=int,
        default=23,
        help="视频质量因子，0-51，越小质量越高（默认: 23）",
    )

    # 模型配置
    parser.add_argument(
        "--model-dir",
        type=str,
        default=None,
        help="Live2D 模型目录（默认使用内置 Hiyori 模型）",
    )
    parser.add_argument(
        "--model-scale",
        type=float,
        default=1.4,
        help="模型缩放（默认: 1.4）",
    )
    parser.add_argument(
        "--model-offset-y",
        type=float,
        default=-0.6,
        help="模型垂直偏移（默认: -0.6）",
    )

    # 背景配置
    parser.add_argument(
        "--bg-color",
        type=str,
        default="#e0f0ff",
        help="背景色，十六进制（默认: #e0f0ff 淡蓝色）",
    )

    # 其他选项
    parser.add_argument(
        "--keep-temp",
        action="store_true",
        help="保留临时文件（用于调试）",
    )
    parser.add_argument(
        "--fallback",
        action="store_true",
        help="使用 Pillow 后备渲染器（不需要 OpenGL）",
    )

    return parser


def _run_with_live2d(
    audio_path: str,
    output_path: str,
    model_path: str,
    width: int,
    height: int,
    fps: int,
    crf: int,
    bg_color: tuple,
    model_scale: float,
    model_offset_y: float,
    mouth_values: list[float],
):
    """使用 Live2D 渲染器生成视频"""
    total_frames = len(mouth_values)

    render_config = RenderConfig(
        width=width,
        height=height,
        fps=fps,
        bg_color=bg_color,
        model_scale=model_scale,
        model_offset_y=model_offset_y,
    )

    # 查找 ffmpeg
    ffmpeg_path = shutil.which("ffmpeg")
    if not ffmpeg_path:
        raise RuntimeError("未找到 ffmpeg，请安装: brew install ffmpeg")

    # 构建 ffmpeg 命令（rawvideo 管道输入）
    ffmpeg_cmd = [
        ffmpeg_path,
        "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-s", f"{width}x{height}",
        "-pix_fmt", "rgb24",
        "-r", str(fps),
        "-i", "pipe:0",        # 视频从 stdin
        "-i", audio_path,       # 音频文件
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", str(crf),
        "-c:a", "aac",
        "-b:a", "192k",
        "-pix_fmt", "yuv420p",
        "-shortest",
        "-movflags", "+faststart",
        output_path,
    ]

    with Live2DOffscreenRenderer(model_path, render_config) as renderer:
        print(f"  Live2D 渲染器初始化成功")

        # 启动 ffmpeg 进程
        proc = subprocess.Popen(
            ffmpeg_cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

        delta_time = 1.0 / fps

        try:
            for i, mouth_open in enumerate(mouth_values):
                # 渲染帧并获取 RGB 原始数据
                raw_data = renderer.render_frame_raw(
                    mouth_open=mouth_open,
                    delta_time=delta_time,
                )
                proc.stdin.write(raw_data)

                if (i + 1) % fps == 0 or i == total_frames - 1:
                    progress = (i + 1) / total_frames * 100
                    print(f"  渲染进度: {i + 1}/{total_frames} ({progress:.0f}%)")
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
            raise RuntimeError(f"ffmpeg 合成失败:\n{stderr.decode()}")


def _run_with_fallback(
    audio_path: str,
    output_path: str,
    width: int,
    height: int,
    fps: int,
    crf: int,
    mouth_values: list[float],
):
    """使用 Pillow 后备渲染器生成视频（不需要 OpenGL）"""
    from character_renderer import (
        CharacterRenderer,
        CharacterStyle,
        generate_animation_states,
    )
    from video_composer import compose_video_pipe, VideoConfig

    style = CharacterStyle(width=width, height=height)
    renderer = CharacterRenderer(style)

    animation_states = generate_animation_states(
        mouth_timeline=mouth_values,
        fps=fps,
    )

    total_frames = len(animation_states)
    frames = []
    for i, state in enumerate(animation_states):
        frame = renderer.render_frame(state)
        frames.append(frame)
        if (i + 1) % fps == 0 or i == total_frames - 1:
            progress = (i + 1) / total_frames * 100
            print(f"  渲染进度: {i + 1}/{total_frames} ({progress:.0f}%)")

    video_config = VideoConfig(width=width, height=height, fps=fps, crf=crf)
    compose_video_pipe(
        frames=frames,
        audio_path=audio_path,
        output_path=output_path,
        config=video_config,
    )


def main():
    parser = build_parser()
    args = parser.parse_args()

    # 读取文本
    if args.text is not None:
        text = args.text
    else:
        try:
            with open(args.file, "r", encoding="utf-8") as f:
                text = f.read().strip()
        except FileNotFoundError:
            print(f"错误: 文件不存在: {args.file}", file=sys.stderr)
            sys.exit(1)
        except UnicodeDecodeError:
            print(f"错误: 文件编码不是 UTF-8: {args.file}", file=sys.stderr)
            sys.exit(1)

    if not text:
        print("错误: 输入文本为空", file=sys.stderr)
        sys.exit(1)

    MAX_TEXT_LENGTH = 10000
    if len(text) > MAX_TEXT_LENGTH:
        print(f"警告: 文本长度 {len(text)} 超过 {MAX_TEXT_LENGTH} 字，已截断",
              file=sys.stderr)
        text = text[:MAX_TEXT_LENGTH]

    width, height = args.resolution
    bg_color = _hex_to_gl_color(args.bg_color)
    use_fallback = args.fallback

    print("=" * 60)
    print("  二次元小姐姐视频生成器 (Live2D)")
    print("=" * 60)
    print(f"  文本: {text[:50]}{'...' if len(text) > 50 else ''}")
    print(f"  声音: {args.voice}")
    print(f"  分辨率: {width}x{height}")
    print(f"  帧率: {args.fps} FPS")
    print(f"  渲染器: {'Pillow 后备' if use_fallback else 'Live2D'}")
    print(f"  输出: {args.output}")
    print("=" * 60)

    temp_dir = tempfile.mkdtemp(prefix="vtuber_")
    start_time = time.time()

    try:
        # === 步骤 1: 确保模型就绪 ===
        if not use_fallback:
            print("\n[1/4] 检查 Live2D 模型...")
            if args.model_dir:
                # 自定义模型目录：查找目录中的 .model3.json 文件
                import glob
                model_dir = args.model_dir
                candidates = glob.glob(os.path.join(model_dir, "*.model3.json"))
                if not candidates:
                    print(f"  错误: 在 {model_dir} 中未找到 .model3.json 文件")
                    sys.exit(1)
                model_path = candidates[0]
            else:
                model_path = get_model_path(None)
            print(f"  模型路径: {model_path}")
        else:
            print("\n[1/4] 使用 Pillow 后备渲染器，跳过模型检查")

        # === 步骤 2: TTS 语音生成 ===
        print("\n[2/4] 生成语音音频...")
        tts_result = generate_speech(
            text=text,
            output_dir=temp_dir,
            voice=args.voice,
            rate=args.rate,
            volume=args.volume,
        )
        print(f"  音频时长: {tts_result.duration_ms / 1000:.1f}s")
        print(f"  词时间戳: {len(tts_result.word_timings)} 个")

        # === 步骤 3: 计算口型数据 ===
        print("\n[3/4] 分析音频口型数据...")
        mouth_values = compute_mouth_values_from_audio(
            audio_path=tts_result.audio_path,
            fps=args.fps,
        )
        print(f"  总帧数: {len(mouth_values)}")

        # === 步骤 4: 渲染 + 合成视频 ===
        print(f"\n[4/4] 渲染并合成视频...")

        if use_fallback:
            _run_with_fallback(
                audio_path=tts_result.audio_path,
                output_path=args.output,
                width=width,
                height=height,
                fps=args.fps,
                crf=args.crf,
                mouth_values=mouth_values,
            )
        else:
            _run_with_live2d(
                audio_path=tts_result.audio_path,
                output_path=args.output,
                model_path=model_path,
                width=width,
                height=height,
                fps=args.fps,
                crf=args.crf,
                bg_color=bg_color,
                model_scale=args.model_scale,
                model_offset_y=args.model_offset_y,
                mouth_values=mouth_values,
            )

        elapsed = time.time() - start_time
        output_abs = os.path.abspath(args.output)
        print("\n" + "=" * 60)
        print(f"  生成完成!")
        print(f"  输出文件: {output_abs}")
        if os.path.exists(output_abs):
            file_size = os.path.getsize(output_abs)
            if file_size > 1024 * 1024:
                print(f"  文件大小: {file_size / 1024 / 1024:.1f} MB")
            else:
                print(f"  文件大小: {file_size / 1024:.0f} KB")
        print(f"  总耗时: {elapsed:.1f}s")
        print("=" * 60)

    except KeyboardInterrupt:
        print("\n用户中断，清理临时文件...")
        sys.exit(1)
    except Exception as e:
        print(f"\n错误: {e}", file=sys.stderr)
        if not use_fallback:
            print("提示: 如果 Live2D 渲染失败，可尝试 --fallback 使用后备渲染器",
                  file=sys.stderr)
        sys.exit(1)
    finally:
        if not args.keep_temp:
            shutil.rmtree(temp_dir, ignore_errors=True)
        else:
            print(f"  临时文件保留在: {temp_dir}")


if __name__ == "__main__":
    main()

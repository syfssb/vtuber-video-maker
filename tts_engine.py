"""
TTS 引擎模块 - 基于 Edge-TTS 生成语音音频和口型同步数据

使用微软 Edge-TTS 的晓伊（zh-CN-XiaoyiNeural）语音，
同时提取字级别时间戳用于口型同步。
"""

import asyncio
import json
import math
import os
import shutil
import subprocess
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import edge_tts


@dataclass(frozen=True)
class WordTiming:
    """单个词的时间戳信息"""
    text: str
    start_ms: float  # 开始时间（毫秒）
    end_ms: float    # 结束时间（毫秒）


@dataclass(frozen=True)
class TTSResult:
    """TTS 生成结果"""
    audio_path: str           # 音频文件路径
    word_timings: tuple       # 词级别时间戳（WordTiming 元组）
    duration_ms: float        # 音频总时长（毫秒）
    sample_rate: int = 24000  # 采样率


# 可用的中文女性声音
VOICE_OPTIONS = {
    "xiaoyi": "zh-CN-XiaoyiNeural",
    "xiaoxiao": "zh-CN-XiaoxiaoNeural",
    "xiaohan": "zh-CN-XiaohanNeural",
    "xiaomeng": "zh-CN-XiaomengNeural",
    "xiaomo": "zh-CN-XiaomoNeural",
    "xiaorui": "zh-CN-XiaoruiNeural",
    "xiaoshuang": "zh-CN-XiaoshuangNeural",
    "xiaoyan": "zh-CN-XiaoyanNeural",
    "xiaoyou": "zh-CN-XiaoyouNeural",
}

DEFAULT_VOICE = "xiaoyi"


def _resolve_voice(voice_name: str) -> str:
    """解析声音名称为完整的 Edge-TTS 声音标识符"""
    normalized = voice_name.lower().strip()
    if normalized in VOICE_OPTIONS:
        return VOICE_OPTIONS[normalized]
    # 如果是完整名称则直接返回
    if "Neural" in voice_name:
        return voice_name
    raise ValueError(
        f"未知的声音名称: {voice_name}。"
        f"可用选项: {', '.join(VOICE_OPTIONS.keys())}"
    )


def _get_audio_duration_ms(audio_path: str) -> float:
    """获取音频文件时长（毫秒），支持 mp3 和 wav"""
    path = Path(audio_path)
    suffix = path.suffix.lower()

    if suffix == ".wav":
        with wave.open(str(path), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            return (frames / rate) * 1000.0

    # 对于 mp3，使用 ffprobe 获取时长
    ffprobe_path = shutil.which("ffprobe")
    if not ffprobe_path:
        raise RuntimeError("未找到 ffprobe，请安装 ffmpeg: brew install ffmpeg")
    result = subprocess.run(
        [
            ffprobe_path, "-v", "quiet",
            "-print_format", "json",
            "-show_format",
            str(path),
        ],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe 失败: {result.stderr}")

    info = json.loads(result.stdout)
    return float(info["format"]["duration"]) * 1000.0


async def _generate_tts_async(
    text: str,
    output_path: str,
    voice: str,
    rate: str,
    volume: str,
) -> list[WordTiming]:
    """异步生成 TTS 音频并收集时间戳"""
    communicate = edge_tts.Communicate(
        text=text,
        voice=voice,
        rate=rate,
        volume=volume,
    )

    word_timings = []

    # 使用 save 方法直接保存，同时通过 stream 收集时间戳
    with open(output_path, "wb") as fp:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                fp.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                timing = WordTiming(
                    text=chunk["text"],
                    start_ms=chunk["offset"] / 10000.0,  # 100ns -> ms
                    end_ms=(chunk["offset"] + chunk["duration"]) / 10000.0,
                )
                word_timings.append(timing)

    return word_timings


def generate_speech(
    text: str,
    output_dir: str,
    voice: str = DEFAULT_VOICE,
    rate: str = "+0%",
    volume: str = "+0%",
    audio_format: str = "mp3",
) -> TTSResult:
    """
    生成语音音频和口型同步数据

    Args:
        text: 要朗读的文本
        output_dir: 输出目录
        voice: 声音名称（如 'xiaoyi'）或完整标识符
        rate: 语速调整（如 '+10%', '-20%'）
        volume: 音量调整（如 '+10%', '-20%'）
        audio_format: 输出格式（'mp3'）

    Returns:
        TTSResult 包含音频路径、时间戳和时长信息
    """
    if not text or not text.strip():
        raise ValueError("输入文本不能为空")

    os.makedirs(output_dir, exist_ok=True)
    voice_id = _resolve_voice(voice)

    audio_path = os.path.join(output_dir, f"speech.{audio_format}")

    # 运行异步 TTS 生成
    word_timings = asyncio.run(
        _generate_tts_async(text, audio_path, voice_id, rate, volume)
    )

    # 获取音频时长
    duration_ms = _get_audio_duration_ms(audio_path)

    return TTSResult(
        audio_path=audio_path,
        word_timings=tuple(word_timings),
        duration_ms=duration_ms,
    )


def generate_mouth_timeline(
    word_timings: tuple[WordTiming, ...],
    total_duration_ms: float,
    fps: int = 30,
) -> list[float]:
    """
    基于词时间戳生成逐帧口型开合度时间线

    Args:
        word_timings: 词级别时间戳
        total_duration_ms: 音频总时长（毫秒）
        fps: 帧率

    Returns:
        逐帧口型开合度列表，值范围 [0.0, 1.0]
        0.0 = 闭嘴, 1.0 = 最大张嘴
    """
    total_frames = int(total_duration_ms / 1000.0 * fps) + 1
    mouth_values = [0.0] * total_frames

    for timing in word_timings:
        start_frame = int(timing.start_ms / 1000.0 * fps)
        end_frame = int(timing.end_ms / 1000.0 * fps)

        # 在发音期间模拟口型变化：先张开后闭合
        duration_frames = max(end_frame - start_frame, 1)
        for i in range(start_frame, min(end_frame + 1, total_frames)):
            # 正弦曲线模拟自然的口型开合
            progress = (i - start_frame) / duration_frames
            mouth_values[i] = math.sin(progress * math.pi) * 0.8 + 0.2

    return mouth_values


def compute_mouth_values_from_audio(
    audio_path: str,
    fps: int = 30,
    smoothing: float = 0.3,
) -> list[float]:
    """
    从音频文件计算逐帧口型开合度

    使用 pydub 分析音频的 RMS 音量，映射为 0~1 的口型值。
    包含平滑处理避免口型抖动。

    Args:
        audio_path: 音频文件路径（mp3/wav）
        fps: 帧率
        smoothing: 平滑系数（0~1，越大越平滑）

    Returns:
        逐帧口型开合度列表 [0.0, 1.0]
    """
    try:
        from pydub import AudioSegment
    except ImportError:
        raise ImportError("pydub 未安装，请运行: pip install pydub") from None

    audio = AudioSegment.from_file(audio_path)
    duration_ms = len(audio)
    frame_duration_ms = 1000.0 / fps
    total_frames = int(duration_ms / frame_duration_ms) + 1

    # 计算每帧的 RMS 音量
    rms_values = []
    for i in range(total_frames):
        start = int(i * frame_duration_ms)
        end = int(min(start + frame_duration_ms, duration_ms))
        if start >= duration_ms:
            rms_values.append(0.0)
            continue
        chunk = audio[start:end]
        rms_values.append(chunk.rms)

    # 归一化 RMS 到 0~1
    max_rms = max(rms_values) if rms_values else 1.0
    if max_rms == 0:
        return [0.0] * total_frames

    normalized = [min(v / max_rms, 1.0) for v in rms_values]

    # 非线性映射增强对比度，使口型更自然
    mapped = [v ** 0.6 for v in normalized]

    # 平滑处理
    smoothed = [mapped[0]]
    for i in range(1, len(mapped)):
        val = smoothing * smoothed[-1] + (1 - smoothing) * mapped[i]
        smoothed.append(val)

    # 太小的音量不张嘴
    threshold = 0.08
    return [v if v > threshold else 0.0 for v in smoothed]


if __name__ == "__main__":
    # 测试用例
    result = generate_speech(
        text="大家好，今天来给大家讲一个有趣的话题",
        output_dir="/tmp/tts_test",
    )
    print(f"音频路径: {result.audio_path}")
    print(f"时长: {result.duration_ms:.0f}ms")
    print(f"词数: {len(result.word_timings)}")
    for t in result.word_timings[:5]:
        print(f"  '{t.text}' {t.start_ms:.0f}-{t.end_ms:.0f}ms")

    timeline = generate_mouth_timeline(result.word_timings, result.duration_ms)
    print(f"口型帧数: {len(timeline)}")

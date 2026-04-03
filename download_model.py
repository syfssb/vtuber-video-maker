#!/usr/bin/env python3
"""
Live2D 模型下载脚本

下载官方 Hiyori 样例模型用于视频生成。
模型来源：Live2D 官方 CubismNativeSamples GitHub 仓库。
"""

import os
import subprocess
import sys
from pathlib import Path

# Live2D 官方 CubismNativeSamples 仓库
_BASE_URL = "https://raw.githubusercontent.com/Live2D/CubismNativeSamples/develop/Samples/Resources/Hiyori/"

# Hiyori 模型文件清单
_HIYORI_FILES = [
    # 核心文件（必须）
    "Hiyori.model3.json",
    "Hiyori.moc3",
    # 辅助文件
    "Hiyori.cdi3.json",
    "Hiyori.physics3.json",
    "Hiyori.pose3.json",
    "Hiyori.userdata3.json",
    # 纹理
    "Hiyori.2048/texture_00.png",
    "Hiyori.2048/texture_01.png",
    # 动作
    "motions/Hiyori_m01.motion3.json",
    "motions/Hiyori_m02.motion3.json",
    "motions/Hiyori_m03.motion3.json",
    "motions/Hiyori_m04.motion3.json",
    "motions/Hiyori_m05.motion3.json",
    "motions/Hiyori_m06.motion3.json",
    "motions/Hiyori_m07.motion3.json",
    "motions/Hiyori_m08.motion3.json",
    "motions/Hiyori_m09.motion3.json",
    "motions/Hiyori_m10.motion3.json",
]

# 备选 URL（jsdelivr CDN 加速）
_MIRROR_URLS = [
    _BASE_URL,
    "https://cdn.jsdelivr.net/gh/Live2D/CubismNativeSamples@develop/Samples/Resources/Hiyori/",
]

DEFAULT_MODEL_DIR = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "models", "Hiyori"
)


def _download_file(url: str, dest_path: str) -> bool:
    """使用 curl 下载文件（macOS 自带，SSL 兼容性好）"""
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
    try:
        result = subprocess.run(
            ["curl", "-fsSL", "--retry", "2", "-o", dest_path, url],
            capture_output=True, text=True, timeout=60,
        )
        return result.returncode == 0
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return False


def download_model(dest_dir: str = None) -> str:
    """
    下载 Hiyori Live2D 模型

    Args:
        dest_dir: 目标目录

    Returns:
        model3.json 文件的路径
    """
    dest_dir = dest_dir or DEFAULT_MODEL_DIR
    model_json_path = os.path.join(dest_dir, "Hiyori.model3.json")

    # 检查是否已下载
    if os.path.exists(model_json_path):
        print(f"模型已存在: {dest_dir}")
        return model_json_path

    print(f"开始下载 Hiyori 模型到 {dest_dir}...")
    os.makedirs(dest_dir, exist_ok=True)

    success = 0
    failed = 0

    for file_path in _HIYORI_FILES:
        dest_path = os.path.join(dest_dir, file_path)
        name = os.path.basename(file_path)

        downloaded = False
        for base_url in _MIRROR_URLS:
            url = base_url + file_path
            print(f"  {name}...", end=" ", flush=True)
            if _download_file(url, dest_path):
                print("OK")
                downloaded = True
                success += 1
                break
            print("重试...", end=" ", flush=True)

        if not downloaded:
            print(f"失败")
            failed += 1

    print(f"\n下载完成: {success} 成功, {failed} 失败")

    if not os.path.exists(model_json_path):
        raise RuntimeError(
            f"核心模型文件下载失败。请手动下载 Hiyori 模型到 {dest_dir}/\n"
            f"模型来源: https://github.com/Live2D/CubismNativeSamples/tree/develop/Samples/Resources/Hiyori"
        )

    return model_json_path


def get_model_path(model_dir: str = None) -> str:
    """
    获取模型路径，如果不存在则自动下载

    Args:
        model_dir: 模型目录（None 使用默认）

    Returns:
        model3.json 文件路径
    """
    model_dir = model_dir or DEFAULT_MODEL_DIR
    model_json = os.path.join(model_dir, "Hiyori.model3.json")

    if os.path.exists(model_json):
        return model_json

    return download_model(dest_dir=model_dir)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="下载 Live2D Hiyori 模型")
    parser.add_argument("--dest", default=None, help="目标目录")
    args = parser.parse_args()

    path = download_model(args.dest)
    print(f"\n模型路径: {path}")

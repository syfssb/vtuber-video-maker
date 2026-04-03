# 二次元小姐姐视频生成器

一行命令，自动生成二次元小姐姐说话视频：Live2D 模型 + 口型同步 + Edge-TTS 语音。

## 环境要求

- Python 3.11+
- macOS (Apple Silicon 原生支持)
- ffmpeg (已安装在 PATH 中)

## 安装

```bash
pip install -r requirements.txt
python download_model.py  # 自动下载 Hiyori Live2D 模型
```

## 快速开始

```bash
# 最简用法
python make_video.py --text "大家好，今天来给大家讲一个有趣的话题"

# 自定义声音和输出
python make_video.py --text "你好世界" --voice xiaoxiao --output my_video.mp4

# 从文件读取文本
python make_video.py --file script.txt

# 自定义分辨率
python make_video.py --text "测试" --resolution 1280x720

# 使用 Pillow 后备渲染器（不需要 OpenGL）
python make_video.py --text "测试" --fallback
```

## 参数说明

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--text` / `-t` | 要朗读的文本 | 必填（与 --file 二选一） |
| `--file` / `-f` | 文本文件路径 | 必填（与 --text 二选一） |
| `--voice` / `-v` | 声音选择 | xiaoyi |
| `--rate` | 语速调整 | +0% |
| `--volume` | 音量调整 | +0% |
| `--output` / `-o` | 输出视频路径 | output.mp4 |
| `--resolution` | 视频分辨率 | 1920x1080 |
| `--fps` | 视频帧率 | 30 |
| `--crf` | 视频质量（0-51，越小越好） | 23 |
| `--model-dir` | 自定义 Live2D 模型目录 | 内置 Hiyori |
| `--model-scale` | 模型缩放 | 1.8 |
| `--model-offset-y` | 模型垂直偏移 | -0.3 |
| `--bg-color` | 背景色（十六进制） | #e0f0ff |
| `--fallback` | 使用 Pillow 后备渲染器 | 否 |
| `--keep-temp` | 保留临时文件 | 否 |

## 可用声音

| 名称 | 说明 |
|------|------|
| xiaoyi | 晓伊（默认） |
| xiaoxiao | 晓晓 |
| xiaohan | 晓涵 |
| xiaomeng | 晓梦 |
| xiaomo | 晓墨 |
| xiaorui | 晓睿 |
| xiaoshuang | 晓双 |
| xiaoyan | 晓颜 |
| xiaoyou | 晓悠 |

## 技术架构

```
文字稿 -> Edge-TTS -> audio.mp3
                        |
                        v
                   pydub RMS 音量分析 -> 逐帧口型数据
                        |
                        v
         GLFW 隐藏窗口 + live2d-py 逐帧渲染
         (Hiyori 模型, 口型同步, 自动眨眼/呼吸)
                        |
                        v
                   glReadPixels 取帧像素
                        |
                        v
              rawvideo 管道 -> ffmpeg -> output.mp4
```

## 项目结构

```
vtuber-video-maker/
├── make_video.py          # CLI 入口，串联全流程
├── tts_engine.py          # Edge-TTS 语音生成
├── live2d_renderer.py     # Live2D 离屏渲染 + 口型分析
├── character_renderer.py  # Pillow 后备渲染器
├── video_composer.py      # ffmpeg 视频合成
├── download_model.py      # Live2D 模型下载
├── models/Hiyori/         # Hiyori Live2D 模型
├── requirements.txt       # 依赖列表
└── README.md              # 本文件
```

## 依赖

- **edge-tts** - 微软 Edge TTS 引擎
- **live2d-py** - Live2D 原生 SDK Python 绑定
- **glfw** - OpenGL 窗口管理
- **PyOpenGL** - OpenGL Python 绑定
- **Pillow** - 图像处理
- **numpy** - 数值计算
- **pydub** - 音频分析
- **ffmpeg** - 视频合成（系统依赖）

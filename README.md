# Video-to-Text

把百度网盘里的视频或音频批量下载到本地，并转成可阅读的中文逐字稿。

这个工具链完成四件事：

1. 百度网盘 OAuth 授权。
2. 扫描、列出、下载百度网盘目录里的视频/音频。
3. 用 `ffmpeg` 提取音频，并用 `faster-whisper` 转写。
4. 可选调用 Codex 按内置 `transcript-cleaning.skill` 清洗成最终稿。

## 环境要求

- Python 3.11+
- ffmpeg
- 百度网盘开放平台应用的 `App Key` 和 `Secret Key`
- 可选：Codex CLI，用于生成清洗后的最终稿

## 安装

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

macOS:

```bash
brew install python@3.11 ffmpeg
python3.11 -m venv .venv
./.venv/bin/python -m pip install --upgrade pip
./.venv/bin/python -m pip install -r requirements.txt
```

也可以直接运行：

```bash
chmod +x install_mac.sh
./install_mac.sh
```

## 配置

复制示例配置：

```powershell
Copy-Item .env.example .env
```

然后编辑 `.env`：

```text
BAIDU_APP_KEY=你的AppKey
BAIDU_SECRET_KEY=你的SecretKey
BAIDU_REDIRECT_URI=http://localhost:53682/callback

VAULT_ROOT=你的本地工作目录
COURSE_INBOX=你的本地工作目录\09_百度网盘课程入口
OBSIDIAN_OUTPUT=你的本地工作目录\10_百度网盘课程文字稿
SKILL_FILE=你的本地工作目录\transcript-cleaning.skill
FFMPEG_PATH=ffmpeg
```

不要提交 `.env`、`tokens/`、`work/`、`models/`、下载视频和输出稿件。

## 百度授权

```powershell
.\.venv\Scripts\python.exe baidu_auth.py
```

脚本会打开授权链接。授权完成后，token 会保存到：

```text
tokens\baidu_token.json
```

如果本地回调失败，把 `.env` 里的回调改成：

```text
BAIDU_REDIRECT_URI=oob
```

然后重新运行授权脚本，并把浏览器里显示的授权码粘回终端。

## 扫描网盘目录

列出目录前 20 项：

```powershell
.\.venv\Scripts\python.exe baidu_list.py "/我的资源/课程文件夹"
```

递归扫描视频/音频：

```powershell
.\.venv\Scripts\python.exe baidu_find_videos.py "/我的资源/课程文件夹"
```

## 转写

处理单个文件：

```powershell
.\.venv\Scripts\python.exe baidu_course_pipeline.py --file "/我的资源/课程文件夹/第1课.mp4"
```

处理整个文件夹：

```powershell
.\.venv\Scripts\python.exe baidu_course_pipeline.py --folder "/我的资源/课程文件夹"
```

先测试前 2 个文件：

```powershell
.\.venv\Scripts\python.exe baidu_course_pipeline.py --folder "/我的资源/课程文件夹" --limit 2
```

只下载和 Whisper 转写，不调用 Codex 清洗：

```powershell
.\.venv\Scripts\python.exe baidu_course_pipeline.py --folder "/我的资源/课程文件夹" --skip-clean
```

复用已下载视频：

```powershell
.\.venv\Scripts\python.exe baidu_course_pipeline.py --folder "/我的资源/课程文件夹" --skip-download
```

只清洗已有 `待清洗逐字稿.md`：

```powershell
.\.venv\Scripts\python.exe baidu_course_pipeline.py --file "/我的资源/课程文件夹/第1课.mp4" --skip-download --skip-transcribe
```

默认会跳过已经存在最终稿的文件，适合中断后继续运行。

## Whisper 模型

默认模型参数是：

```text
models\faster-whisper-tiny
```

你可以把模型文件放到这个目录，或直接用公开模型名：

```powershell
.\.venv\Scripts\python.exe baidu_course_pipeline.py --folder "/我的资源/课程文件夹" --model small
```

## 输出结构

```text
09_百度网盘课程入口
└─ 百度网盘原视频

10_百度网盘课程文字稿
└─ 百度网盘相同目录结构
   └─ 视频名
      ├─ Whisper原始转写.md
      ├─ 待清洗逐字稿.md
      └─ 最终稿
         ├─ 逐字稿语义校正版.md
         └─ 逐字稿语义校正版.txt
```

## 说明

- `.env.example` 只放示例值，真实密钥和本机路径写在 `.env`。
- `transcript-cleaning.skill` 是清洗规则包，`baidu_course_pipeline.py` 会读取它来生成 Codex 清洗提示。
- 如果不安装 Codex CLI，可以先用 `--skip-clean` 只生成 Whisper 原始转写和待清洗稿。

# Mac 使用说明：百度网盘课程转写到 Obsidian

## 目录放置

把整个 `baidu-course-transcriber` 文件夹放到你的 Obsidian 知识库里，例如：

```text
/Users/yourname/Documents/Obsidian/比比知识库/08_工具与自动化/baidu-course-transcriber
```

知识库里建议保留两个目录：

```text
09_百度网盘课程入口
10_百度网盘课程文字稿
```

## 安装依赖

先安装 Homebrew，然后运行：

```bash
brew install python@3.11 ffmpeg
```

进入工具目录：

```bash
cd "/Users/yourname/Documents/Obsidian/比比知识库/08_工具与自动化/baidu-course-transcriber"
chmod +x install_mac.sh
./install_mac.sh
```

## 配置 .env

复制并编辑：

```bash
cp .env.example .env
open -e .env
```

Mac 示例：

```text
BAIDU_APP_KEY=你的AppKey
BAIDU_SECRET_KEY=你的SecretKey
BAIDU_REDIRECT_URI=http://localhost:53682/callback

VAULT_ROOT=/Users/yourname/Documents/Obsidian/比比知识库
COURSE_INBOX=/Users/yourname/Documents/Obsidian/比比知识库/09_百度网盘课程入口
OBSIDIAN_OUTPUT=/Users/yourname/Documents/Obsidian/比比知识库/10_百度网盘课程文字稿
SKILL_FILE=/Users/yourname/Documents/Obsidian/比比知识库/08_工具与自动化/逐字稿清洗.skill
FFMPEG_PATH=ffmpeg
```

不要把 `.env`、`tokens/baidu_token.json` 分享给别人。

## 百度网盘授权

```bash
./.venv/bin/python baidu_auth.py
```

授权完成后测试：

```bash
./.venv/bin/python baidu_list.py
```

## Whisper 模型

放到：

```text
models/faster-whisper-tiny
```

目录里至少需要：

```text
config.json
model.bin
tokenizer.json
vocabulary.txt
```

## 使用

处理单个视频：

```bash
./.venv/bin/python baidu_course_pipeline.py --file "/我的资源/课程文件夹/某个视频.mp4"
```

处理整个文件夹：

```bash
./.venv/bin/python baidu_course_pipeline.py --folder "/我的资源/课程文件夹"
```

先测试前 2 个：

```bash
./.venv/bin/python baidu_course_pipeline.py --folder "/我的资源/课程文件夹" --limit 2
```

只清洗已有待清洗稿：

```bash
./.venv/bin/python baidu_course_pipeline.py --file "/我的资源/课程文件夹/某个视频.mp4" --skip-download --skip-transcribe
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

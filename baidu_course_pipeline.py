import argparse
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

from config import COURSE_INBOX, OBSIDIAN_OUTPUT, SKILL_FILE, VAULT


ROOT = Path(__file__).resolve().parent
INBOX = COURSE_INBOX
OUTPUT = OBSIDIAN_OUTPUT
TOKEN_FILE = ROOT / "tokens" / "baidu_token.json"

RAW_MD = "Whisper\u539f\u59cb\u8f6c\u5199.md"
CLEAN_INPUT_MD = "\u5f85\u6e05\u6d17\u9010\u5b57\u7a3f.md"
FINAL_DIR = "\u6700\u7ec8\u7a3f"
FINAL_MD = "\u9010\u5b57\u7a3f\u8bed\u4e49\u6821\u6b63\u7248.md"
FINAL_TXT = "\u9010\u5b57\u7a3f\u8bed\u4e49\u6821\u6b63\u7248.txt"

VIDEO_EXTENSIONS = {
    ".mp4",
    ".mkv",
    ".mov",
    ".avi",
    ".flv",
    ".wmv",
    ".m4v",
    ".webm",
    ".mp3",
    ".m4a",
    ".wav",
    ".aac",
}


def safe_path_part(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip()
    return cleaned or "untitled"


def local_media_path(baidu_file_path: str) -> Path:
    parts = [safe_path_part(part) for part in baidu_file_path.strip("/").split("/") if part]
    return INBOX.joinpath(*parts)


def note_dir_for_media(media_path: Path) -> Path:
    relative_media = media_path.resolve().relative_to(INBOX.resolve())
    return OUTPUT.joinpath(
        *(safe_path_part(part) for part in relative_media.parent.parts),
        safe_path_part(relative_media.stem),
    )


def cleaning_input_path(media_path: Path) -> Path:
    return note_dir_for_media(media_path) / CLEAN_INPUT_MD


def final_markdown_path(baidu_file_path: str) -> Path:
    return note_dir_for_media(local_media_path(baidu_file_path)) / FINAL_DIR / FINAL_MD


def build_env() -> dict[str, str]:
    env = os.environ.copy()
    for key in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "PIP_NO_INDEX"):
        env.pop(key, None)
    return env


def printable_command(command: list[str]) -> str:
    return " ".join(f'"{part}"' if " " in part else part for part in command)


def run_step(name: str, command: list[str], env: dict[str, str] | None = None, stdin_text: str | None = None) -> None:
    print(f"\n[pipeline] {name}")
    print("[pipeline] " + printable_command(command))
    subprocess.run(
        command,
        cwd=ROOT,
        env=env,
        input=stdin_text,
        text=stdin_text is not None,
        encoding="utf-8" if stdin_text is not None else None,
        check=True,
    )


def load_access_token() -> str:
    if not TOKEN_FILE.exists():
        raise FileNotFoundError(f"Missing token file: {TOKEN_FILE}")
    token = json.loads(TOKEN_FILE.read_text(encoding="utf-8"))
    access_token = token.get("access_token")
    if not access_token:
        raise ValueError(f"No access_token found in {TOKEN_FILE}")
    return access_token


def request_json(url: str) -> dict:
    urllib.request.install_opener(urllib.request.build_opener(urllib.request.ProxyHandler({})))
    request = urllib.request.Request(url, headers={"User-Agent": "pan.baidu.com"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))


def list_dir(access_token: str, directory: str, start: int = 0, limit: int = 100) -> dict:
    query = urllib.parse.urlencode(
        {
            "method": "list",
            "dir": directory,
            "order": "name",
            "desc": 0,
            "start": start,
            "limit": limit,
            "web": 1,
            "folder": 0,
            "access_token": access_token,
        }
    )
    return request_json(f"https://pan.baidu.com/rest/2.0/xpan/file?{query}")


def iter_dir(access_token: str, directory: str):
    start = 0
    limit = 100
    while True:
        data = list_dir(access_token, directory, start=start, limit=limit)
        errno = data.get("errno")
        if errno not in (0, None):
            raise RuntimeError(json.dumps(data, ensure_ascii=False, indent=2))
        items = data.get("list", [])
        yield from items
        if len(items) < limit:
            break
        start += limit


def find_media_files(access_token: str, directory: str, max_files: int = 10000) -> list[str]:
    stack = [directory]
    found: list[str] = []
    while stack and len(found) < max_files:
        current = stack.pop()
        print(f"[pipeline] Scan: {current}")
        for item in iter_dir(access_token, current):
            path = item.get("path", "")
            if item.get("isdir") == 1:
                stack.append(path)
                continue
            if Path(path).suffix.lower() in VIDEO_EXTENSIONS:
                found.append(path)
                print(f"[pipeline] Media {len(found):04d}: {path}")
                if len(found) >= max_files:
                    break
    return sorted(found)


def read_skill_text() -> str:
    raw = SKILL_FILE.read_bytes()
    if raw.startswith(b"PK"):
        with zipfile.ZipFile(SKILL_FILE) as archive:
            with archive.open("transcript-cleaning/SKILL.md") as fh:
                return fh.read().decode("utf-8")
    return raw.decode("utf-8")


def build_clean_prompt(document_name: str, transcript: str) -> str:
    skill_text = read_skill_text()
    return f"""你只需要输出一份完整的 Markdown 清洗后逐字稿，不要输出问候、解释、总结、分析报告、文件路径、代码块。
不要调用工具，不要编辑本地文件。stdout 会直接被保存为清洗结果。

下面是必须遵守的逐字稿清洗 skill 规则：

{skill_text}

---

当前任务：
- 文件名：{document_name}
- 处理方式：整篇逐字稿一次性清洗，不拆分输出

请对下面整篇逐字稿执行“一轮到位清洗”：删除无意义语气词和重复口癖，修正明显识别错误和断句错误，保留主讲人口吻，不总结，不改变原意。
如果遇到无法确定的疑似识别错误，保留原表达并标注“（疑似转录错误，需人工确认）”。

输出格式必须是 Markdown：
1. 第一行必须是 `# {document_name} 逐字稿语义校正版`。
2. 标题下必须有一段“整理说明”，说明本文仅做不改变原意的清洗、顺句和校正。
3. 正文必须按内容自然划分 `## 一、...`、`## 二、...`、`## 三、...` 等二级大标题。
4. 二级标题要根据真实内容提炼，帮助阅读，但不能把逐字稿改成总结稿。
5. 不要输出“分段01/分段02”这类技术分段标题。

待清洗原文：

{transcript}
"""


def run_builtin_cleaner(media_path: Path, clean_path: Path, env: dict[str, str]) -> None:
    if not SKILL_FILE.exists():
        raise FileNotFoundError(f"Cleaning skill not found: {SKILL_FILE}")

    note_dir = note_dir_for_media(media_path)
    final_dir = note_dir / FINAL_DIR
    prompt_dir = note_dir / "_prompts"
    final_dir.mkdir(parents=True, exist_ok=True)
    prompt_dir.mkdir(parents=True, exist_ok=True)

    transcript = clean_path.read_text(encoding="utf-8")
    prompt = build_clean_prompt(media_path.stem, transcript)
    prompt_path = prompt_dir / "clean_prompt.md"
    output_path = final_dir / FINAL_MD
    prompt_path.write_text(prompt, encoding="utf-8")

    run_step(
        "Run built-in Codex cleaner",
        [
            "codex.cmd",
            "exec",
            "--skip-git-repo-check",
            "--cd",
            str(VAULT),
            "--output-last-message",
            str(output_path),
            "-",
        ],
        env=env,
        stdin_text=prompt,
    )

    if not output_path.exists() or output_path.stat().st_size <= 10:
        raise RuntimeError(f"Cleaner output is empty: {output_path}")
    (final_dir / FINAL_TXT).write_text(output_path.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"[pipeline] Final Markdown: {output_path}")


def run_one_file(args, baidu_file_path: str, env: dict[str, str]) -> bool:
    media_path = local_media_path(baidu_file_path)
    clean_path = cleaning_input_path(media_path)

    if args.skip_existing and final_markdown_path(baidu_file_path).exists():
        print(f"\n[pipeline] Skip existing final: {baidu_file_path}")
        return True

    if not args.skip_download or not media_path.exists():
        run_step(
            "Download video",
            [sys.executable, "baidu_download_one.py", "/", "--file", baidu_file_path],
            env=env,
        )
    else:
        print(f"[pipeline] Local video already exists: {media_path}")

    if args.skip_transcribe:
        print(f"[pipeline] Skip transcribe; using existing cleaning input: {clean_path}")
    else:
        run_step(
            "Transcribe and create cleaning input",
            [
                sys.executable,
                "transcribe_one.py",
                str(media_path),
                "--model",
                args.model,
                "--for-cleaning",
            ],
            env=env,
        )

    if not args.skip_clean:
        if not clean_path.exists():
            raise FileNotFoundError(f"Cleaning input was not created: {clean_path}")
        run_builtin_cleaner(media_path, clean_path, env)

    print(f"[pipeline] Finished: {baidu_file_path}")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Download Baidu Netdisk course videos, transcribe them, then clean them.")
    parser.add_argument("--file", help="Exact Baidu Netdisk video path.")
    parser.add_argument("--folder", help="Baidu Netdisk folder path. Recursively process all video/audio files.")
    parser.add_argument("--model", default=r"models\faster-whisper-tiny", help="faster-whisper model size or local model folder path.")
    parser.add_argument("--skip-download", action="store_true", help="Use the local video if it already exists.")
    parser.add_argument("--skip-transcribe", action="store_true", help="Use the existing 待清洗逐字稿.md and only run cleaning.")
    parser.add_argument("--skip-clean", action="store_true", help="Only download and transcribe; do not run the AI cleaning workflow.")
    parser.add_argument("--skip-existing", action="store_true", default=True, help="Skip files that already have final cleaned Markdown.")
    parser.add_argument("--limit", type=int, default=0, help="Maximum number of files to process from --folder. 0 means no limit.")
    args = parser.parse_args()

    if not args.file and not args.folder:
        parser.error("Please provide --file or --folder.")

    env = build_env()

    try:
        if args.folder:
            access_token = load_access_token()
            files = find_media_files(access_token, args.folder)
            if args.limit > 0:
                files = files[: args.limit]
            print(f"\n[pipeline] Files to process: {len(files)}")
            failed: list[str] = []
            for index, baidu_file_path in enumerate(files, start=1):
                print(f"\n[pipeline] === {index} / {len(files)} ===")
                try:
                    run_one_file(args, baidu_file_path, env)
                except Exception as exc:
                    print(f"[pipeline] Failed file: {baidu_file_path}")
                    print(f"[pipeline] Error: {exc}")
                    failed.append(baidu_file_path)
            print("\n[pipeline] Batch done.")
            print(f"[pipeline] Succeeded/skipped: {len(files) - len(failed)}")
            print(f"[pipeline] Failed: {len(failed)}")
            if failed:
                for path in failed:
                    print(f"[pipeline]   {path}")
                return 1
        else:
            run_one_file(args, args.file, env)
            print("\n[pipeline] Done.")
        return 0
    except subprocess.CalledProcessError as exc:
        print(f"\n[pipeline] Failed during command: {exc.cmd}")
        return exc.returncode or 1
    except Exception as exc:
        print(f"\n[pipeline] Failed: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

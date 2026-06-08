import argparse
import datetime as dt
import re
import subprocess
import sys
from pathlib import Path

from config import COURSE_INBOX, FFMPEG_PATH, OBSIDIAN_OUTPUT

ROOT = Path(__file__).resolve().parent
INBOX = COURSE_INBOX
OUTPUT = OBSIDIAN_OUTPUT
FFMPEG = FFMPEG_PATH
AUDIO_DIR = ROOT / "work" / "audio"


MEDIA_EXTENSIONS = {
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


def safe_stem(name: str) -> str:
    stem = Path(name).stem
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", stem).strip()
    return cleaned or "transcript"


def safe_path_part(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip()
    return cleaned or "untitled"


def to_simplified_chinese(text: str) -> str:
    try:
        from opencc import OpenCC
    except ImportError:
        return text

    converter = OpenCC("t2s")
    return converter.convert(text)


def light_clean_text(text: str) -> str:
    text = to_simplified_chinese(text)
    text = re.sub(r"\s+", " ", text).strip()
    replacements = {
        "\u5443": "",
        "\u55ef": "",
        "\u554a": "",
        "\u8fd9\u4e2a\u8fd9\u4e2a": "\u8fd9\u4e2a",
        "\u5c31\u662f\u5c31\u662f": "\u5c31\u662f",
        "\u7136\u540e\u7136\u540e": "\u7136\u540e",
        "\u5bf9\u5427\u5bf9\u5427": "\u5bf9\u5427",
        "\u662f\u4e0d\u662f\u662f\u4e0d\u662f": "\u662f\u4e0d\u662f",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    text = re.sub(r"(\uff0c?\s*(\u5bf9\u5427|\u662f\u4e0d\u662f|\u4f60\u77e5\u9053\u5427|\u660e\u767d\u5417|\u61c2\u4e86\u5417)){2,}", r"，\2", text)
    text = re.sub(r"([\uff0c\u3002\uff01\uff1f\uff1b\uff1a])\1+", r"\1", text)
    return text.strip()


def merge_segments_into_paragraphs(rows: list[dict[str, str]], max_chars: int = 180) -> list[str]:
    paragraphs: list[str] = []
    current = ""

    for row in rows:
        text = light_clean_text(row["text"])
        if not text:
            continue

        if current:
            current = f"{current}{text}"
        else:
            current = text

        ends_sentence = bool(re.search(r"[\u3002\uff01\uff1f!?]$", current))
        is_long = len(current) >= max_chars
        has_soft_break = len(current) >= 90 and bool(re.search(r"[\uff0c\uff1b;\uff1a:]$", current))

        if ends_sentence or is_long or has_soft_break:
            paragraphs.append(current.strip(" ，,"))
            current = ""

    if current.strip():
        paragraphs.append(current.strip(" ，,"))

    # Join fragments that are too short to read as standalone paragraphs.
    merged: list[str] = []
    for paragraph in paragraphs:
        if merged and len(paragraph) < 28 and len(merged[-1]) + len(paragraph) <= max_chars:
            merged[-1] = f"{merged[-1]}{paragraph}"
        else:
            merged.append(paragraph)
    return merged


def pick_latest_media() -> Path:
    files = [p for p in INBOX.iterdir() if p.is_file() and p.suffix.lower() in MEDIA_EXTENSIONS]
    if not files:
        raise FileNotFoundError(f"No media files found in {INBOX}")
    return max(files, key=lambda p: p.stat().st_mtime)


def extract_audio(media_path: Path) -> Path:
    if not FFMPEG.exists():
        raise FileNotFoundError(f"Missing ffmpeg: {FFMPEG}")

    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    audio_path = AUDIO_DIR / f"{safe_stem(media_path.name)}.wav"
    if audio_path.exists() and audio_path.stat().st_mtime >= media_path.stat().st_mtime:
        print(f"[audio] Reusing: {audio_path}")
        return audio_path

    command = [
        str(FFMPEG),
        "-y",
        "-i",
        str(media_path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        str(audio_path),
    ]
    print(f"[audio] Extracting: {media_path.name}")
    subprocess.run(command, check=True)
    print(f"[audio] Saved: {audio_path}")
    return audio_path


def format_timestamp(seconds: float) -> str:
    total = int(seconds)
    hours = total // 3600
    minutes = (total % 3600) // 60
    secs = total % 60
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def transcribe(audio_path: Path, model_name_or_path: str) -> list[dict[str, str]]:
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError("Missing dependency: faster-whisper. Install it with: python -m pip install faster-whisper") from exc

    print(f"[transcribe] Loading model: {model_name_or_path}")
    model = WhisperModel(model_name_or_path, device="cpu", compute_type="int8")
    print(f"[transcribe] Transcribing: {audio_path.name}")
    segments, info = model.transcribe(
        str(audio_path),
        language="zh",
        vad_filter=True,
        beam_size=5,
    )
    print(f"[transcribe] Detected language: {info.language} ({info.language_probability:.2f})")

    rows = []
    for segment in segments:
        text = segment.text.strip()
        if not text:
            continue
        rows.append(
            {
                "start": format_timestamp(segment.start),
                "end": format_timestamp(segment.end),
                "text": text,
            }
        )
        if len(rows) % 20 == 0:
            print(f"[transcribe] Segments: {len(rows)}")
    return rows


def write_markdown(media_path: Path, rows: list[dict[str, str]], model_name_or_path: str) -> Path:
    note_dir = transcript_note_dir(media_path)
    note_dir.mkdir(parents=True, exist_ok=True)
    output_path = note_dir / "Whisper原始转写.md"
    title = safe_stem(media_path.name)
    created = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    paragraphs = merge_segments_into_paragraphs(rows)
    transcript_text = "\n\n".join(paragraphs)

    lines = [
        "---",
        "source: 百度网盘",
        f"video: {media_path.name}",
        f"created: {created}",
        f"transcription_model: {model_name_or_path}",
        "status: raw_transcribed",
        "tags:",
        "  - 课程",
        "  - 文字稿",
        "  - 原始转写",
        "---",
        "",
        f"# {title} Whisper原始转写",
        "",
        "## 基本信息",
        "",
        f"- 原视频：{media_path.name}",
        f"- 转写时间：{created}",
        f"- 模型：{model_name_or_path}",
        "",
        "## 原始转写",
        "",
        transcript_text,
        "",
    ]

    output_path.write_text("\n".join(lines), encoding="utf-8")
    return output_path


def transcript_note_dir(media_path: Path) -> Path:
    try:
        relative_media = media_path.resolve().relative_to(INBOX.resolve())
        relative_parent = relative_media.parent
    except ValueError:
        relative_parent = Path()

    return OUTPUT.joinpath(
        *(safe_path_part(part) for part in relative_parent.parts),
        safe_stem(media_path.name),
    )


def write_cleaning_input(media_path: Path, rows: list[dict[str, str]]) -> Path:
    output_dir = transcript_note_dir(media_path)
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "待清洗逐字稿.md"
    paragraphs = merge_segments_into_paragraphs(rows)
    content = "\n\n".join(paragraphs).strip() + "\n"
    output_path.write_text(content, encoding="utf-8")
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Transcribe one downloaded course media file into an Obsidian note.")
    parser.add_argument("media", nargs="?", help="Optional media path. Defaults to latest media file in inbox.")
    parser.add_argument("--model", default="small", help="faster-whisper model size or local model folder path.")
    parser.add_argument("--for-cleaning", action="store_true", help="Also write a copy to the transcript cleaning input folder.")
    args = parser.parse_args()

    try:
        media_path = Path(args.media).resolve() if args.media else pick_latest_media()
        audio_path = extract_audio(media_path)
        rows = transcribe(audio_path, args.model)
        output_path = write_markdown(media_path, rows, args.model)
        print(f"[done] Markdown saved: {output_path}")
        if args.for_cleaning:
            cleaning_path = write_cleaning_input(media_path, rows)
            print(f"[done] Cleaning input saved: {cleaning_path}")
        return 0
    except subprocess.CalledProcessError as exc:
        print(f"[error] ffmpeg failed: {exc}")
        return exc.returncode or 1
    except Exception as exc:
        print(f"[error] {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

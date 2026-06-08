import argparse
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from config import COURSE_INBOX


ROOT = Path(__file__).resolve().parent
TOKEN_FILE = ROOT / "tokens" / "baidu_token.json"
INBOX = COURSE_INBOX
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


urllib.request.install_opener(urllib.request.build_opener(urllib.request.ProxyHandler({})))


def load_access_token() -> str:
    if not TOKEN_FILE.exists():
        raise FileNotFoundError(f"Missing token file: {TOKEN_FILE}")
    token = json.loads(TOKEN_FILE.read_text(encoding="utf-8"))
    access_token = token.get("access_token")
    if not access_token:
        raise ValueError(f"No access_token found in {TOKEN_FILE}")
    return access_token


def request_json(url: str) -> dict:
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


def find_media_files(access_token: str, directory: str, max_files: int = 500) -> list[dict]:
    stack = [directory]
    found: list[dict] = []
    while stack and len(found) < max_files:
        current = stack.pop()
        print(f"[scan] {current}")
        for item in iter_dir(access_token, current):
            path = item.get("path", "")
            if item.get("isdir") == 1:
                stack.append(path)
                continue
            if Path(path).suffix.lower() in VIDEO_EXTENSIONS:
                found.append(item)
                print(f"[candidate] {len(found):03d} {item.get('size', 0):>12} {path}")
                if len(found) >= max_files:
                    break
    return found


def get_file_by_exact_path(access_token: str, baidu_path: str) -> dict:
    normalized = "/" + baidu_path.strip("/")
    parent = str(Path(normalized).parent).replace("\\", "/")
    if parent == ".":
        parent = "/"

    for item in iter_dir(access_token, parent):
        if item.get("path") == normalized:
            return item

    raise FileNotFoundError(f"Exact file not found: {normalized}")


def get_dlink(access_token: str, fs_id: int) -> dict:
    query = urllib.parse.urlencode(
        {
            "method": "filemetas",
            "fsids": json.dumps([fs_id]),
            "dlink": 1,
            "access_token": access_token,
        }
    )
    data = request_json(f"https://pan.baidu.com/rest/2.0/xpan/multimedia?{query}")
    errno = data.get("errno")
    if errno not in (0, None):
        raise RuntimeError(json.dumps(data, ensure_ascii=False, indent=2))
    items = data.get("list", [])
    if not items or not items[0].get("dlink"):
        raise RuntimeError(f"No dlink returned: {json.dumps(data, ensure_ascii=False, indent=2)}")
    return items[0]


def safe_path_part(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip()
    return cleaned or "untitled"


def output_path_for_baidu_path(baidu_path: str) -> Path:
    parts = [safe_path_part(part) for part in baidu_path.strip("/").split("/") if part]
    if not parts:
        return INBOX / "baidu_download"
    return INBOX.joinpath(*parts)


def download_file(dlink: str, access_token: str, output_path: Path) -> None:
    url = dlink
    separator = "&" if "?" in dlink else "?"
    if "access_token=" not in dlink:
        url = f"{dlink}{separator}access_token={urllib.parse.quote(access_token)}"

    request = urllib.request.Request(url, headers={"User-Agent": "pan.baidu.com"})
    with urllib.request.urlopen(request, timeout=120) as response:
        total = int(response.headers.get("Content-Length") or 0)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = output_path.with_suffix(output_path.suffix + ".part")
        downloaded = 0
        last_print = 0.0
        with tmp_path.open("wb") as fh:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                fh.write(chunk)
                downloaded += len(chunk)
                now = time.time()
                if now - last_print >= 2:
                    if total:
                        percent = downloaded * 100 / total
                        print(f"[download] {downloaded / 1024 / 1024:.1f}MB / {total / 1024 / 1024:.1f}MB ({percent:.1f}%)")
                    else:
                        print(f"[download] {downloaded / 1024 / 1024:.1f}MB")
                    last_print = now
        tmp_path.replace(output_path)


def main() -> int:
    parser = argparse.ArgumentParser(description="Download one small media sample from a Baidu Netdisk folder.")
    parser.add_argument("directory", help="Baidu Netdisk folder path, e.g. /我的资源/课程")
    parser.add_argument("--file", help="Exact Baidu Netdisk file path to download, e.g. /我的资源/课程/第1课.mp4")
    parser.add_argument("--index", type=int, default=1, help="1-based index after sorting candidates by size.")
    parser.add_argument("--largest", action="store_true", help="Pick from largest to smallest instead.")
    parser.add_argument("--dry-run", action="store_true", help="Only list candidates and selected file.")
    args = parser.parse_args()

    try:
        access_token = load_access_token()
        if args.file:
            selected_path = args.file
            selected = get_file_by_exact_path(access_token, selected_path)
            print("[download] Selected exact file:")
            print(f"  fs_id: {selected.get('fs_id')}")
            print(f"  size : {selected.get('size', 0)}")
            print(f"  path : {selected.get('path')}")
            if args.dry_run:
                return 0
            selected_path = selected.get("path", selected_path)
            meta = get_dlink(access_token, int(selected["fs_id"]))
        else:
            candidates = find_media_files(access_token, args.directory)
            if not candidates:
                print("[download] No video/audio files found.")
                return 1

            candidates.sort(key=lambda item: item.get("size", 0), reverse=args.largest)
            index = max(1, args.index) - 1
            if index >= len(candidates):
                print(f"[download] Index out of range. Candidates: {len(candidates)}")
                return 1

            selected = candidates[index]
            selected_path = selected.get("path", "")
            print("[download] Selected:")
            print(f"  fs_id: {selected.get('fs_id')}")
            print(f"  size : {selected.get('size', 0)}")
            print(f"  path : {selected_path}")

            if args.dry_run:
                return 0

            meta = get_dlink(access_token, int(selected["fs_id"]))

        output_path = output_path_for_baidu_path(selected_path)
        if output_path.exists():
            print(f"[download] Already exists: {output_path}")
            return 0

        print(f"[download] Saving to: {output_path}")
        download_file(meta["dlink"], access_token, output_path)

        metadata_path = output_path.with_suffix(output_path.suffix + ".baidu.json")
        metadata_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[download] Done: {output_path}")
        print(f"[download] Metadata: {metadata_path}")
        return 0
    except KeyboardInterrupt:
        print("[download] Cancelled.")
        return 130
    except Exception as exc:
        print(f"[download] Failed: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parent
TOKEN_FILE = ROOT / "tokens" / "baidu_token.json"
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
    url = f"https://pan.baidu.com/rest/2.0/xpan/file?{query}"
    with urllib.request.urlopen(url, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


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


def find_videos(access_token: str, directory: str, max_files: int = 200):
    stack = [directory]
    found = []
    scanned_dirs = 0

    while stack and len(found) < max_files:
        current = stack.pop()
        scanned_dirs += 1
        print(f"[scan] {current}")
        for item in iter_dir(access_token, current):
            path = item.get("path", "")
            if item.get("isdir") == 1:
                stack.append(path)
                continue

            suffix = Path(path).suffix.lower()
            if suffix in VIDEO_EXTENSIONS:
                found.append(item)
                print(f"[video] {len(found):03d} {item.get('size', 0):>12} {path}")
                if len(found) >= max_files:
                    break

    return scanned_dirs, found


def main() -> int:
    if len(sys.argv) < 2:
        print('Usage: python baidu_find_videos.py "/网盘课程目录"')
        return 1

    directory = sys.argv[1]
    try:
        access_token = load_access_token()
        scanned_dirs, found = find_videos(access_token, directory)
    except Exception as exc:
        print(f"[find] Failed: {exc}")
        return 1

    print(f"[find] Scanned directories: {scanned_dirs}")
    print(f"[find] Video/audio files found: {len(found)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

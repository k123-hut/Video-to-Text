import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parent
TOKEN_FILE = ROOT / "tokens" / "baidu_token.json"


urllib.request.install_opener(urllib.request.build_opener(urllib.request.ProxyHandler({})))


def load_access_token() -> str:
    if not TOKEN_FILE.exists():
        raise FileNotFoundError(f"Missing token file: {TOKEN_FILE}")
    token = json.loads(TOKEN_FILE.read_text(encoding="utf-8"))
    access_token = token.get("access_token")
    if not access_token:
        raise ValueError(f"No access_token found in {TOKEN_FILE}")
    return access_token


def list_dir(access_token: str, directory: str) -> dict:
    query = urllib.parse.urlencode(
        {
            "method": "list",
            "dir": directory,
            "order": "name",
            "desc": 0,
            "start": 0,
            "limit": 20,
            "web": 1,
            "folder": 0,
            "access_token": access_token,
        }
    )
    url = f"https://pan.baidu.com/rest/2.0/xpan/file?{query}"
    with urllib.request.urlopen(url, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> int:
    directory = sys.argv[1] if len(sys.argv) > 1 else "/"
    try:
        access_token = load_access_token()
        data = list_dir(access_token, directory)
    except Exception as exc:
        print(f"[list] Failed: {exc}")
        return 1

    errno = data.get("errno")
    if errno not in (0, None):
        print("[list] Baidu returned an error:")
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 1

    items = data.get("list", [])
    print(f"[list] Directory: {directory}")
    print(f"[list] Items: {len(items)}")
    for item in items:
        is_dir = item.get("isdir") == 1
        marker = "[DIR] " if is_dir else "[FILE]"
        size = item.get("size", 0)
        path = item.get("path", "")
        print(f"{marker} {size:>12} {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

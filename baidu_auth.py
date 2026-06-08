import json
import os
import sys
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


ROOT = Path(__file__).resolve().parent
ENV_FILE = ROOT / ".env"
TOKEN_DIR = ROOT / "tokens"
TOKEN_FILE = TOKEN_DIR / "baidu_token.json"


def load_env(path: Path) -> dict[str, str]:
    if not path.exists():
        raise FileNotFoundError(f"Missing config file: {path}")

    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def require_config(env: dict[str, str], key: str) -> str:
    value = env.get(key, "").strip()
    if not value or value.startswith("your_"):
        raise ValueError(f"Please set {key} in {ENV_FILE}")
    return value


class CallbackHandler(BaseHTTPRequestHandler):
    code: str | None = None
    error: str | None = None
    callback_path: str | None = None
    callback_params: dict[str, list[str]] | None = None

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)
        CallbackHandler.callback_path = self.path
        CallbackHandler.callback_params = params
        CallbackHandler.code = params.get("code", [None])[0]
        CallbackHandler.error = params.get("error", [None])[0]

        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()

        if CallbackHandler.code:
            body = "<h1>Authorization received</h1><p>You can return to Codex now.</p>"
        else:
            body = "<h1>Authorization failed</h1><p>No authorization code was returned.</p>"
        self.wfile.write(body.encode("utf-8"))

    def log_message(self, format: str, *args: object) -> None:
        return


def build_authorize_url(app_key: str, redirect_uri: str) -> str:
    query = urllib.parse.urlencode(
        {
            "response_type": "code",
            "client_id": app_key,
            "redirect_uri": redirect_uri,
            "scope": "basic,netdisk",
            "display": "tv" if redirect_uri == "oob" else "page",
            **({"qrcode": "1", "force_login": "1"} if redirect_uri == "oob" else {}),
        }
    )
    return f"https://openapi.baidu.com/oauth/2.0/authorize?{query}"


def exchange_code(app_key: str, secret_key: str, redirect_uri: str, code: str) -> dict:
    query = urllib.parse.urlencode(
        {
            "grant_type": "authorization_code",
            "code": code,
            "client_id": app_key,
            "client_secret": secret_key,
            "redirect_uri": redirect_uri,
        }
    )
    url = f"https://openapi.baidu.com/oauth/2.0/token?{query}"
    with urllib.request.urlopen(url, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> int:
    try:
        env = load_env(ENV_FILE)
        app_key = require_config(env, "BAIDU_APP_KEY")
        secret_key = require_config(env, "BAIDU_SECRET_KEY")
        redirect_uri = require_config(env, "BAIDU_REDIRECT_URI")
    except Exception as exc:
        print(f"[config] {exc}")
        print(f"[config] Copy {ROOT / '.env.example'} to {ENV_FILE}, then fill it in.")
        return 1

    parsed_redirect = urllib.parse.urlparse(redirect_uri)
    host = parsed_redirect.hostname or "localhost"
    port = parsed_redirect.port or 80

    auth_url = build_authorize_url(app_key, redirect_uri)
    print("[auth] Open this URL in your browser:")
    print(auth_url)

    try:
        webbrowser.open(auth_url)
    except Exception:
        pass

    if redirect_uri.lower() == "oob":
        code = input("[auth] Paste the authorization code from Baidu here: ").strip()
    else:
        print(f"[auth] Waiting for callback on {host}:{port} ...")
        server = HTTPServer((host, port), CallbackHandler)
        server.handle_request()
        server.server_close()

        if CallbackHandler.error:
            print(f"[auth] Baidu returned an error: {CallbackHandler.error}")
            if CallbackHandler.callback_params:
                print(f"[auth] Callback params: {CallbackHandler.callback_params}")
            return 1
        if not CallbackHandler.code:
            print("[auth] No authorization code received.")
            print(f"[auth] Callback path: {CallbackHandler.callback_path}")
            print(f"[auth] Callback params: {CallbackHandler.callback_params}")
            print("[auth] Try setting BAIDU_REDIRECT_URI=oob in .env, then run again.")
            return 1
        code = CallbackHandler.code

    print("[auth] Authorization code received. Exchanging for token ...")
    try:
        token = exchange_code(app_key, secret_key, redirect_uri, code)
    except Exception as exc:
        print(f"[auth] Token exchange failed: {exc}")
        return 1

    if "access_token" not in token:
        print("[auth] Token response did not include access_token:")
        print(json.dumps(token, ensure_ascii=False, indent=2))
        return 1

    TOKEN_DIR.mkdir(exist_ok=True)
    TOKEN_FILE.write_text(json.dumps(token, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[auth] Token saved to {TOKEN_FILE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

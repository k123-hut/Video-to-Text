import os
from pathlib import Path


ROOT = Path(__file__).resolve().parent
ENV_FILE = ROOT / ".env"


def load_env() -> dict[str, str]:
    values: dict[str, str] = {}
    if ENV_FILE.exists():
        for raw_line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip('"').strip("'")
    return values


ENV = load_env()


def get_setting(key: str, default: str | None = None) -> str | None:
    return os.environ.get(key) or ENV.get(key) or default


def path_setting(key: str, default: Path) -> Path:
    value = get_setting(key)
    if value:
        return Path(value).expanduser()
    return default


def vault_root() -> Path:
    configured = get_setting("VAULT_ROOT")
    if configured:
        return Path(configured).expanduser()
    return ROOT.parents[1]


VAULT = vault_root()
COURSE_INBOX = path_setting("COURSE_INBOX", VAULT / "09_\u767e\u5ea6\u7f51\u76d8\u8bfe\u7a0b\u5165\u53e3")
OBSIDIAN_OUTPUT = path_setting("OBSIDIAN_OUTPUT", VAULT / "10_\u767e\u5ea6\u7f51\u76d8\u8bfe\u7a0b\u6587\u5b57\u7a3f")
SKILL_FILE = path_setting("SKILL_FILE", VAULT / "08_\u5de5\u5177\u4e0e\u81ea\u52a8\u5316" / "\u9010\u5b57\u7a3f\u6e05\u6d17.skill")
FFMPEG_PATH = path_setting("FFMPEG_PATH", Path("ffmpeg"))

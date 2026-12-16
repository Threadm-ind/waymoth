"""Paths and defaults for Waymoth."""

import os
import shutil
from pathlib import Path
from urllib.parse import urlsplit

HOME = Path.home()
PROJECT_DIR = Path(__file__).resolve().parent.parent
PROVIDERS = ("pi", "openai", "ollama", "codex")
_LOOPBACK = {"127.0.0.1", "localhost", "::1"}


def node_binary() -> str:
    if override := os.environ.get("WAYMOTH_NODE"):
        return override
    return "/usr/bin/node" if Path("/usr/bin/node").is_file() else "node"


def codex_binary() -> str | None:
    """Locate Codex CLI without silently falling back on an invalid override."""
    override = os.environ.get("WAYMOTH_CODEX")
    if override is not None:
        path = Path(override).expanduser()
        return str(path) if path.is_absolute() and path.is_file() else None
    return shutil.which("codex")


def provider() -> str:
    explicit = os.environ.get("WAYMOTH_PROVIDER")
    if explicit is not None and explicit.strip():
        return explicit.strip().lower()
    if os.environ.get("WAYMOTH_BASE_URL"):
        return "openai"
    model = os.environ.get("WAYMOTH_MODEL", "")
    if model.startswith("ollama/"):
        return "ollama"
    if model.startswith("codex/"):
        return "codex"
    return "pi"


def default_model(prov: str | None = None) -> str:
    if configured := os.environ.get("WAYMOTH_MODEL"):
        return configured
    p = prov or provider()
    return {
        "ollama": "qwen3-vl:2b-instruct",
        "codex": "gpt-6.1-terra",
        "openai": "gpt-4.1-mini",
    }.get(p, "openai-codex/gpt-6.1-terra")


def validate_base_url(raw: str, *, loopback_only: bool = False) -> str:
    """Validate an OpenAI-compatible or local Ollama base URL."""
    url = (raw or "").strip()
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower()
    if (
        parsed.scheme not in ("http", "https")
        or not host
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("Invalid provider base URL")
    is_loopback = host in _LOOPBACK
    if loopback_only and not is_loopback:
        raise ValueError("Ollama URL must use loopback (127.0.0.1, localhost or ::1)")
    if parsed.scheme == "http" and not is_loopback:
        raise ValueError("Remote base URL must use HTTPS")
    return f"{parsed.scheme}://{parsed.netloc}{parsed.path.rstrip('/')}"


def openai_endpoint(prov: str | None = None) -> str:
    p = prov or provider()
    if p == "ollama":
        raw = os.environ.get("WAYMOTH_OLLAMA_URL") or "http://127.0.0.1:11434/v1"
        base = validate_base_url(raw, loopback_only=True)
    else:
        raw = os.environ.get("WAYMOTH_BASE_URL") or "https://api.openai.com/v1"
        base = validate_base_url(raw)
    return base if base.endswith("/chat/completions") else f"{base}/chat/completions"


def api_key(prov: str, endpoint: str) -> str:
    if prov != "openai":
        return ""
    if key := os.environ.get("WAYMOTH_API_KEY", "").strip():
        return key
    if (urlsplit(endpoint).hostname or "").lower() == "api.openai.com":
        return os.environ.get("OPENAI_API_KEY", "").strip()
    return ""


def pi_root() -> Path | None:
    """Locate Pi without running it or looking for packages in the current directory."""
    override = os.environ.get("WAYMOTH_PI_ROOT")
    if override is not None:
        root = Path(override).expanduser()
        if not root.is_absolute():
            return None
    else:
        executable = shutil.which("pi")
        if not executable or not Path(executable).is_absolute():
            return None
        cli = Path(executable).resolve()
        dist = cli.parent.parent if cli.parent.name == "bundle" else cli.parent
        if dist.parts[-3:] != ("@earendil-works", "pi-coding-agent", "dist"):
            return None
        root = dist.parent
    return root if (root / "dist/index.js").is_file() else None


def state_dir() -> Path:
    raw = os.environ.get("WAYMOTH_STATE_DIR")
    if raw:
        return Path(raw).expanduser()
    xdg = os.environ.get("XDG_STATE_HOME")
    base = Path(xdg).expanduser() if xdg else HOME / ".local" / "state"
    return base / "waymoth"


STATE_DIR = state_dir()
SOCKET_PATH = STATE_DIR / "waymoth.sock"
OVERLAY_PATH = STATE_DIR / "overlay.json"
LOG_PATH = STATE_DIR / "daemon.log"
OVERLAY_LOG_PATH = STATE_DIR / "overlay.log"
OVERLAY_QML_DIR = Path(__file__).with_name("overlay_qml")
BRIDGE_SCRIPT = Path(__file__).with_name("llm_bridge.mjs")
PID_FILE = STATE_DIR / "daemon.pid"

DEFAULTS = {
    "provider": provider(),
    "model": default_model(),
    "effort": os.environ.get("WAYMOTH_EFFORT", "low"),
    "fps": float(os.environ.get("WAYMOTH_FPS", "4")),
    "frames": 1,
    "max_steps": int(os.environ.get("WAYMOTH_MAX_STEPS", "40")),
    "cursor_speed": float(os.environ.get("WAYMOTH_CURSOR_SPEED", "1.0")),
    "max_tokens": int(os.environ.get("WAYMOTH_MAX_TOKENS", "900")),
    "image_max_width": int(os.environ.get("WAYMOTH_IMAGE_MAX_WIDTH", "1280")),
    "overlay": os.environ.get("WAYMOTH_OVERLAY", "1") != "0",
    "dry_run": os.environ.get("WAYMOTH_DRY_RUN", "0") == "1",
    "settle_seconds": float(os.environ.get("WAYMOTH_SETTLE", "0.3")),
    "jpeg_quality": int(os.environ.get("WAYMOTH_JPEG_QUALITY", "78")),
}

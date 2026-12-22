import json
import os
import tomllib
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Settings:
    providers: tuple[str, ...] = ()
    tcp_only: bool = True
    mpv_fullscreen: bool = False
    mpv_clean: bool = False
    trackers: tuple[str, ...] = ()
    autoplay: bool = False
    timeout: int = 60
    search_limit: int = 10
    quality: int = 0
    max_size_mb: int = 0
    min_seeds: int = 0
    codec: str = ""
    prefer_single: bool = False
    sort: str = "ranked"


current = Settings()
PROVIDERS = {
    "eztv": "EZTV",
    "bay": "Bay",
    "knaben": "Knaben",
    "torrentscsv": "Torrents.csv",
}

RANGES = {
    "timeout": (1, 3600),
    "search_limit": (0, 1000),
    "max_size_mb": (0, 1_000_000),
    "min_seeds": (0, 1_000_000),
}
CHOICES = {
    "quality": (0, 480, 720, 1080, 2160),
    "codec": ("", "h264", "h265", "av1"),
    "sort": ("ranked", "seeds", "size"),
}


def config_path(env):
    root = Path(env.get("XDG_CONFIG_HOME", ""))
    if not root.is_absolute():
        root = Path.home() / ".config"
    return root / "ser-cli/config.toml"


def providers(items):
    if not isinstance(items, list) or not all(isinstance(x, str) for x in items):
        raise ValueError("providers must be an array of strings")
    names = tuple(dict.fromkeys(x.strip().lower() for x in items))
    if set(names) - PROVIDERS.keys():
        raise ValueError("allowed providers: " + ", ".join(PROVIDERS))
    return names


def trackers(urls):
    if not isinstance(urls, list) or not all(isinstance(x, str) for x in urls):
        raise ValueError("trackers must be an array of strings")
    for url in urls:
        try:
            parts = urlsplit(url)
            valid = (
                url.isascii()
                and url.isprintable()
                and " " not in url
                and parts.scheme in ("udp", "https", "http")
                and parts.hostname
                and parts.username is None
                and parts.port != 0
            )
        except ValueError:
            # urlsplit and .port may include parts of the URL in the error.
            valid = False
        if not valid:
            raise ValueError(
                "Invalid tracker · Use UDP, HTTP or HTTPS without credentials"
            )
    return tuple(dict.fromkeys(urls))


def _validate(data):
    if data.keys() - {field.name for field in fields(Settings)}:
        raise ValueError("unknown setting")
    data["providers"] = providers(data.get("providers", []))
    data["trackers"] = trackers(data.get("trackers", []))
    for field in fields(Settings):
        key = field.name
        if key not in data:
            continue
        value = data[key]
        if type(value) is not type(field.default):
            raise ValueError(f"{key} must be {type(field.default).__name__}")
        if key in RANGES:
            low, high = RANGES[key]
            if not low <= value <= high:
                raise ValueError(f"{key} must be between {low} and {high}")
        if key in CHOICES and value not in CHOICES[key]:
            raise ValueError(f"{key} must be one of {CHOICES[key]}")
    return Settings(**data)


def load_saved(env=None):
    path = config_path(os.environ if env is None else env)
    try:
        with path.open("rb") as stream:
            return _validate(tomllib.load(stream))
    except FileNotFoundError:
        return Settings()
    except (OSError, ValueError) as exc:
        raise ValueError(f"{path}: {exc}") from exc


def overrides(env=None):
    if env is None:
        env = os.environ
    changes = {}
    if "SER_CLI_PROVIDERS" in env:
        try:
            changes["providers"] = providers(
                [x for x in env["SER_CLI_PROVIDERS"].split(",") if x.strip()]
            )
        except ValueError as exc:
            raise ValueError(f"SER_CLI_PROVIDERS: {exc}") from exc
    for key in ("tcp_only", "mpv_fullscreen", "mpv_clean"):
        name = "SER_CLI_" + key.upper()
        value = env.get(name, "").strip()
        if value:
            if value not in ("0", "1"):
                raise ValueError(f"{name} must be 0 or 1")
            changes[key] = value == "1"
    return changes


def load(env=None):
    return replace(load_saved(env), **overrides(env))


def save(saved, env=None):
    """Replace the config atomically with validated, unoverridden settings."""
    path = config_path(os.environ if env is None else env)
    if path.is_symlink():
        raise ValueError(
            "Cannot save through a symlink · Edit the config file manually"
        )
    data = asdict(saved)
    for key in ("providers", "trackers"):
        if isinstance(data[key], tuple):
            data[key] = list(data[key])
    validated = _validate(data)
    # For our printable ASCII strings, arrays, booleans and integers the
    # JSON value encoding is also valid TOML, including quotes and escapes.
    text = "".join(f"{k} = {json.dumps(v)}\n" for k, v in asdict(validated).items())
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temp = None
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
            temp.write(text.encode())
            temp.flush()
            os.fsync(temp.fileno())
        os.replace(temp.name, path)
    except BaseException:
        if temp is not None:
            Path(temp.name).unlink(missing_ok=True)
        raise

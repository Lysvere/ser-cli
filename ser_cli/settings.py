import os
import tomllib
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Settings:
    providers: tuple[str, ...] = ()
    tcp_only: bool = True
    mpv_fullscreen: bool = False
    mpv_clean: bool = False
    trackers: tuple[str, ...] = ()


current = Settings()


def config_path(env):
    root = Path(env.get("XDG_CONFIG_HOME", ""))
    if not root.is_absolute():
        root = Path.home() / ".config"
    return root / "ser-cli/config.toml"


def providers(items):
    if not isinstance(items, list) or not all(isinstance(x, str) for x in items):
        raise ValueError("providers must be an array of strings")
    names = tuple(dict.fromkeys(x.strip().lower() for x in items))
    if set(names) - {"eztv", "bay"}:
        raise ValueError("providers must contain only eztv or bay")
    return names


def load(env=None):
    if env is None:
        env = os.environ
    path = config_path(env)
    try:
        try:
            with path.open("rb") as stream:
                data = tomllib.load(stream)
        except FileNotFoundError:
            data = {}
        if data.keys() - {
            "trackers",
            "providers",
            "tcp_only",
            "mpv_fullscreen",
            "mpv_clean",
        }:
            raise ValueError(
                "expected only trackers, providers, tcp_only, mpv_fullscreen, mpv_clean"
            )
        for key in ("tcp_only", "mpv_fullscreen", "mpv_clean"):
            if key in data and not isinstance(data[key], bool):
                raise ValueError(f"{key} must be true or false")
        data["providers"] = providers(data.get("providers", []))
        urls = data.get("trackers", [])
        if not isinstance(urls, list):
            raise ValueError("trackers must be an array")
        for url in urls:
            if (
                not isinstance(url, str)
                or not url.isascii()
                or any(c.isspace() for c in url)
            ):
                raise ValueError("invalid tracker")
            parts = urlsplit(url)
            if (
                parts.scheme not in ("udp", "https", "http")
                or not parts.hostname
                or parts.username is not None
                or parts.port == 0
            ):
                raise ValueError("invalid tracker")
        data["trackers"] = tuple(dict.fromkeys(urls))
        saved = Settings(**data)
    except (OSError, ValueError) as exc:
        raise ValueError(f"{path}: {exc}") from exc
    names = saved.providers
    if "SER_CLI_PROVIDERS" in env:
        try:
            names = providers(
                [x for x in env["SER_CLI_PROVIDERS"].split(",") if x.strip()]
            )
        except ValueError as exc:
            raise ValueError(f"SER_CLI_PROVIDERS: {exc}") from exc

    def flag(key, default):
        value = env.get(key, "").strip()
        if not value:
            return default
        if value not in ("0", "1"):
            raise ValueError(f"{key} must be 0 or 1")
        return value == "1"

    return Settings(
        names,
        flag("SER_CLI_TCP_ONLY", saved.tcp_only),
        flag("SER_CLI_MPV_FULLSCREEN", saved.mpv_fullscreen),
        flag("SER_CLI_MPV_CLEAN", saved.mpv_clean),
        saved.trackers,
    )

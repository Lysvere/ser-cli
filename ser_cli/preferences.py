"""Interactive preferences and stable, non-filtering source ranking."""

import re
import sqlite3
from dataclasses import replace
from urllib.parse import urlsplit

from . import actions, history, settings, terminal
from .layout import Row

_CODECS = {
    "h264": re.compile(r"\b(?:[hx][. -]?264|avc)\b", re.IGNORECASE),
    "h265": re.compile(r"\b(?:[hx][. -]?265|hevc)\b", re.IGNORECASE),
    "av1": re.compile(r"\bav1\b", re.IGNORECASE),
}


def rank(rows):
    """One point per match; keep the provider ranking for ties."""
    prefs = settings.current
    codec = _CODECS.get(prefs.codec)
    ceiling = prefs.max_size_mb * 2**20

    def score(row):
        return not row.uncertain, sum(
            (
                prefs.quality > 0 and row.height == prefs.quality,
                prefs.min_seeds > 0 and row.seeds >= prefs.min_seeds,
                ceiling > 0 and row.size <= ceiling,
                prefs.prefer_single and row.kind == "episode",
                codec is not None
                and codec.search(row.title.replace("_", " ")) is not None,
            )
        )

    return sorted(rows, key=score, reverse=True)


_GROUPS = {
    "PLAYBACK": {
        "mpv_fullscreen": "Fullscreen",
        "mpv_clean": "Use personal mpv configuration",
        "quality": "Preferred quality",
        "autoplay": "Autoplay next episode",
    },
    "NETWORK": {
        "tcp_only": "TCP only",
        "providers": "Providers",
        "timeout": "Connection timeout",
        "trackers": "Trackers",
    },
    "STORAGE": {
        "cache": "Manage cache",
        "history": "Manage watch history",
        "logs": "Diagnostic logs",
    },
    "SOURCE PREFERENCES": {
        "sort": "Source sort",
        "codec": "Preferred codec",
        "max_size_mb": "Maximum size",
        "min_seeds": "Minimum seeds",
        "prefer_single": "Prefer single episodes",
    },
    "GENERAL": {
        "search_limit": "Search history limit",
        "reset": "Reset to defaults",
    },
}
_LABELS = {k: v for group in _GROUPS.values() for k, v in group.items()}
_SECTIONS = {k: section for section, group in _GROUPS.items() for k in group}


def _display(key, value):
    if key == "mpv_clean":
        value = not value
    if key == "timeout":
        return f"{value}s"
    if key == "max_size_mb":
        return f"{value} MiB" if value else "Any"
    if key == "min_seeds" and not value:
        return "Any"
    if isinstance(value, bool):
        return "On" if value else "Off"
    if key == "providers":
        return ", ".join(settings.PROVIDERS[name] for name in value) or "Off"
    if key == "trackers":
        return str(len(value))
    if key == "quality":
        return f"{value}p" if value else "Any"
    if key == "codec":
        return {"": "Any", "h264": "H.264 / AVC", "h265": "H.265 / HEVC", "av1": "AV1"}[
            value
        ]
    if key == "sort":
        return {"ranked": "Ranked", "size": "Size ↑", "seeds": "Seeds ↓"}[value]
    return str(value)


def _confirm(title, action):
    return terminal.pick(title, ["Cancel", action]) == action


def _trackers(urls):
    options = ["Add tracker URL"]
    for index, url in enumerate(urls, 1):
        parts = urlsplit(url)
        options.append(f"Remove #{index} · {parts.scheme}://{parts.netloc}")
    choice = terminal.pick(
        "Trackers",
        options,
        warning="Use trusted public UDP, HTTP or HTTPS trackers only",
    )
    if choice == options[0]:
        text = terminal.prompt(title="Add public tracker URL")
        if text:
            return settings.trackers([*urls, text])
    elif choice and _confirm(choice + "?", "Remove tracker"):
        i = options.index(choice) - 1
        return urls[:i] + urls[i + 1 :]
    return urls


def _edit(saved, key):
    if key == "reset":
        if _confirm("Replace all saved settings?", "Reset to defaults"):
            return settings.Settings()
        return saved
    value = getattr(saved, key)
    if isinstance(value, bool):
        return replace(saved, **{key: not value})
    if key == "trackers":
        return replace(saved, trackers=_trackers(value))
    if key in settings.CHOICES:
        choices = settings.CHOICES[key]
        choice = terminal.pick(
            _LABELS[key],
            choices,
            lambda c: _display(key, c),
            initial=choices.index(value),
        )
        return saved if choice is None else replace(saved, **{key: choice})
    low, high = settings.RANGES[key]
    hint = {
        "timeout": "seconds",
        "max_size_mb": "MiB, 0 = any",
        "min_seeds": "0 = any",
        "search_limit": "0 clears and disables",
    }[key]
    text = terminal.prompt(title=f"{_LABELS[key]} · {hint} · {low}–{high}")
    if not text:
        return saved
    if not (
        text.isascii()
        and text.isdecimal()
        and len(text) <= len(str(high))
        and low <= int(text) <= high
    ):
        raise ValueError(f"Enter a whole number from {low} to {high}")
    return replace(saved, **{key: int(text)})


def open_settings(db):
    saved = settings.load_saved()
    overrides = settings.overrides()
    keys = list(_LABELS)
    index = 0
    warning = ""

    def label(key):
        section = _SECTIONS[key]
        if key == "reset" or section == "STORAGE":
            return Row(
                _LABELS[key],
                trailing="→",
                action="Review" if key == "reset" else "Open",
                section=section,
            )
        value = getattr(saved, key)
        name = _LABELS[key]
        trailing = _display(key, value)
        if key in overrides:
            active = _display(key, overrides[key])
            name += f" · SER_CLI_{key.upper()}: {active}"
            trailing = "Saved: " + trailing
        return Row(
            name,
            section=section,
            trailing=trailing,
            action="Toggle" if isinstance(value, bool) else "Edit",
        )

    providers = tuple(settings.PROVIDERS)
    provider_index = None

    def provider_label(name):
        return Row(
            settings.PROVIDERS[name],
            trailing="On" if name in saved.providers else "Off",
            action="Toggle",
        )

    while True:
        if provider_index is None:
            key = terminal.pick(
                "Settings",
                keys,
                label,
                initial=index,
                warning=warning or "Changes save immediately · Editing saved values",
            )
            if key is None:
                return
            index = keys.index(key)
            warning = ""
            if key in _GROUPS["STORAGE"]:
                try:
                    if key == "logs":
                        actions.diagnostics_screen()
                    else:
                        actions.manage(db, group=key)
                except (OSError, sqlite3.Error):
                    warning = "Could not manage local data"
                continue
            if key == "providers":
                provider_index = 0
                continue
        else:
            provider = terminal.pick(
                "Providers",
                providers,
                provider_label,
                initial=provider_index,
                warning=warning
                or "Authorized sources only · P2P shares your IP and uploads",
            )
            warning = ""
            if provider is None:
                provider_index = None
                continue
            provider_index = providers.index(provider)

        try:
            if provider_index is None:
                updated = _edit(saved, key)
            else:
                enabled = set(saved.providers) ^ {provider}
                updated = replace(
                    saved, providers=tuple(p for p in providers if p in enabled)
                )
            if updated == saved:
                continue
            limit = updated.search_limit
            removed = 0
            if limit != saved.search_limit:
                removed = max(0, history.search_count(db) - limit)
                if removed:
                    noun = "search" if removed == 1 else "searches"
                    action = (
                        f"Keep only the newest {limit}"
                        if limit
                        else "Clear and disable"
                    )
                    if not _confirm(f"Delete {removed} saved {noun}?", action):
                        continue
            settings.save(updated)
        except sqlite3.Error:
            warning = "Could not check search history · Settings unchanged"
            continue
        except ValueError as exc:
            warning = terminal.clean(exc)
            continue
        except OSError:
            warning = "Could not save settings · Check config directory permissions and disk space"
            continue
        saved = updated
        settings.current = replace(saved, **overrides)
        if removed:
            try:
                history.trim_searches(db, limit)
            except sqlite3.Error:
                warning = "Settings saved but could not trim search history"

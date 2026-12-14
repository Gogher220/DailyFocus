"""Portable runtime path helpers for dev and PyInstaller frozen builds."""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def get_bundle_dir() -> Path:
    if is_frozen() and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent.parent


def get_app_dir() -> Path:
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def _is_dir_writable(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def get_data_dir() -> Path:
    """Prefer portable DailyFocus_Data next to exe; fallback to %LOCALAPPDATA%/DailyFocus_Pinned."""
    portable = get_app_dir() / ("DailyFocus_Data" if is_frozen() else "data")
    if _is_dir_writable(portable):
        return portable
    local_app = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    fallback = local_app / "DailyFocus_Pinned"
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


def get_asset_path(name: str) -> Path:
    return get_bundle_dir() / "assets" / name


def get_bundled_schedule_path() -> Path:
    return get_bundle_dir() / "data" / "schedule.json"


def get_bundled_quotes_path() -> Path:
    return get_bundle_dir() / "data" / "quotes.json"


def ensure_seeded_schedule(data_dir: Path) -> Path:
    """Seed writable schedule.json from bundled template if missing."""
    target = data_dir / "schedule.json"
    bundled = get_bundled_schedule_path()
    if not bundled.exists():
        return target
    if not target.exists():
        shutil.copy2(bundled, target)
        return target
    try:
        b_meta = json.loads(bundled.read_text(encoding="utf-8"))
        t_meta = json.loads(target.read_text(encoding="utf-8"))
        if not t_meta.get("remote_synced") and (
            (b_meta.get("exported_at") or "") > (t_meta.get("exported_at") or "")
        ):
            shutil.copy2(bundled, target)
    except Exception:
        pass
    return target


def ensure_seeded_quotes(data_dir: Path) -> Path:
    """Seed writable quotes.json from bundled library if missing."""
    target = data_dir / "quotes.json"
    bundled = get_bundled_quotes_path()
    if bundled.exists() and not target.exists():
        try:
            shutil.copy2(bundled, target)
        except Exception:
            pass
    return target

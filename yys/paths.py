"""Source/resource path helpers shared by source and PyInstaller builds."""
from pathlib import Path
import sys


def resource_root():
    """Return the read-only root containing bundled images and templates."""
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent.parent


def writable_root():
    """Return the directory beside the executable for editable files and logs."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def resource_path(path):
    """Resolve a bundled resource, preferring PyInstaller's resource directory."""
    candidate = Path(path)
    if candidate.is_absolute():
        return candidate

    bundled = resource_root() / candidate
    if bundled.exists():
        return bundled

    current = Path.cwd() / candidate
    if current.exists():
        return current

    return bundled


def writable_path(path):
    """Resolve config/log/output paths beside the executable when frozen."""
    candidate = Path(path)
    if candidate.is_absolute():
        return candidate
    return writable_root() / candidate

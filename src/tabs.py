"""Snapshot open tabs to JSON and restore them without closing anything."""

import json
import os
from datetime import datetime, timezone

import browsers

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
SNAPSHOT_PATH = os.path.join(DATA_DIR, "tabs.json")

BROWSERS = (browsers.SAFARI, browsers.CHROME)


def normalize(url):
    """Collapse cosmetic URL differences so the same page is not opened twice."""
    cleaned = url.split("#", 1)[0]
    return cleaned.rstrip("/").lower()


def snapshot():
    """Capture tabs from every running browser and merge into the stored snapshot.

    A browser that is closed is left untouched in the snapshot rather than
    recorded as having zero tabs, so quitting Safari never erases its session.
    """
    stored = load()
    sessions = stored.get("sessions", {})

    captured = {}
    failed = {}
    for app in BROWSERS:
        # Each browser is handled independently. One that is busy or wedged
        # must not discard a good capture from the other, and must not leave
        # the snapshot unwritten.
        try:
            if not browsers.is_running(app):
                continue
            captured[app] = {
                "captured_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "tabs": browsers.read_tabs(app),
            }
        except browsers.AppleScriptError as exc:
            failed[app] = exc

    sessions.update(captured)
    payload = {
        "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sessions": sessions,
    }

    os.makedirs(DATA_DIR, exist_ok=True)
    tmp = SNAPSHOT_PATH + ".tmp"
    with open(tmp, "w") as handle:
        json.dump(payload, handle, indent=2)
    os.replace(tmp, SNAPSHOT_PATH)
    return payload, captured, failed


def load():
    if not os.path.exists(SNAPSHOT_PATH):
        return {"sessions": {}}
    with open(SNAPSHOT_PATH) as handle:
        return json.load(handle)


def snapshot_urls(source="both"):
    """Return de-duplicated tabs from the snapshot, newest title winning."""
    stored = load()
    wanted = BROWSERS if source == "both" else (source,)

    merged = {}
    for app in wanted:
        for tab in stored.get("sessions", {}).get(app, {}).get("tabs", []):
            merged.setdefault(normalize(tab["url"]), tab)
    return list(merged.values())


def restore(target, source="both", limit=50, dry_run=False):
    """Open snapshot tabs that are not already open in the target browser."""
    already_open = {normalize(t["url"]) for t in browsers.read_tabs(target)}
    missing = [t for t in snapshot_urls(source) if normalize(t["url"]) not in already_open]

    truncated = len(missing) > limit
    to_open = missing[:limit]
    if not dry_run:
        browsers.open_tabs(target, [t["url"] for t in to_open])
    return to_open, truncated

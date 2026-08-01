"""One-way Safari -> Chrome bookmark import.

Chrome stores bookmarks as JSON guarded by an MD5 checksum. Writing the file
without recomputing that checksum makes Chrome treat the bookmarks as damaged,
so the checksum is rebuilt here exactly as Chromium's bookmark_codec.cc does.

The import is deliberately non-destructive: everything lands in a single folder
under "Other bookmarks" that is replaced wholesale on each run, so Chrome's own
bookmarks are never touched and re-running does not create duplicates.
"""

import hashlib
import json
import os
import plistlib
import shutil
import uuid
from datetime import datetime, timezone

IMPORT_FOLDER = "Safari"

SAFARI_BOOKMARKS = os.path.expanduser("~/Library/Safari/Bookmarks.plist")
CHROME_BOOKMARKS = os.path.expanduser(
    "~/Library/Application Support/Google/Chrome/Default/Bookmarks"
)

# Safari's own containers; their contents are imported, their names are not.
SAFARI_ROOTS = {"BookmarksBar", "BookmarksMenu", "com.apple.ReadingList"}

_EPOCH_1601 = datetime(1601, 1, 1, tzinfo=timezone.utc)


class BookmarkError(RuntimeError):
    pass


def _chrome_timestamp():
    delta = datetime.now(timezone.utc) - _EPOCH_1601
    return str(int(delta.total_seconds() * 1_000_000))


def _read_safari():
    try:
        with open(SAFARI_BOOKMARKS, "rb") as handle:
            return plistlib.load(handle)
    except PermissionError:
        raise BookmarkError(
            "Cannot read Safari's bookmarks (macOS blocks ~/Library/Safari).\n"
            "Grant Full Disk Access under System Settings > Privacy & Security > "
            "Full Disk Access to whichever app runs this command -- Terminal, "
            "iTerm, or Claude -- then fully quit and reopen that app."
        )
    except FileNotFoundError:
        raise BookmarkError("No Safari bookmarks file at %s" % SAFARI_BOOKMARKS)


def _safari_leaf(node):
    url = node.get("URLString")
    if not url:
        return None
    title = (node.get("URIDictionary") or {}).get("title") or url
    return {"name": title, "url": url}


def _flatten_safari(node, out):
    """Collect Safari bookmarks as a flat list, preserving folder names as prefixes."""
    kind = node.get("WebBookmarkType")
    if kind == "WebBookmarkTypeLeaf":
        leaf = _safari_leaf(node)
        if leaf:
            out.append(leaf)
    elif kind == "WebBookmarkTypeList":
        for child in node.get("Children", []):
            _flatten_safari(child, out)


def _collect_safari(plist):
    """Return (folders, loose_bookmarks).

    Safari allows bookmarks to sit at the top level with no enclosing folder;
    those are returned separately so they do not end up wrapped in a folder
    with a blank name on the Chrome side.
    """
    folders = []
    loose = []
    for child in plist.get("Children", []):
        if child.get("Title") == "com.apple.ReadingList":
            continue
        if child.get("WebBookmarkType") == "WebBookmarkTypeLeaf":
            leaf = _safari_leaf(child)
            if leaf:
                loose.append(leaf)
            continue
        items = []
        _flatten_safari(child, items)
        if items:
            folders.append((child.get("Title") or "Untitled", items))
    return folders, loose


def _read_chrome():
    if not os.path.exists(CHROME_BOOKMARKS):
        raise BookmarkError("No Chrome bookmarks file at %s" % CHROME_BOOKMARKS)
    with open(CHROME_BOOKMARKS) as handle:
        return json.load(handle)


def _max_id(node, current=0):
    try:
        current = max(current, int(node.get("id", 0)))
    except (TypeError, ValueError):
        pass
    for child in node.get("children", []):
        current = _max_id(child, current)
    return current


def _checksum(roots):
    """Reproduce Chromium's bookmark checksum: ids/urls as UTF-8, titles as UTF-16LE."""
    digest = hashlib.md5()

    def walk(node):
        digest.update(node["id"].encode("utf-8"))
        digest.update(node["name"].encode("utf-16-le"))
        if node["type"] == "folder":
            digest.update(b"folder")
            for child in node["children"]:
                walk(child)
        else:
            digest.update(b"url")
            digest.update(node["url"].encode("utf-8"))

    for key in ("bookmark_bar", "other", "synced"):
        if key in roots:
            walk(roots[key])
    return digest.hexdigest()


def _chrome_is_running():
    import browsers

    return browsers.is_running(browsers.CHROME)


def safari_to_chrome(dry_run=False):
    plist = _read_safari()
    folders, loose = _collect_safari(plist)
    total = sum(len(items) for _, items in folders) + len(loose)
    if not total:
        raise BookmarkError("Found no Safari bookmarks to import.")

    if dry_run:
        return {"count": total, "backup": None}

    if _chrome_is_running():
        raise BookmarkError(
            "Quit Google Chrome first. Chrome keeps bookmarks in memory and "
            "would overwrite the imported file when it exits."
        )

    chrome = _read_chrome()
    roots = chrome["roots"]
    other = roots["other"]
    other.setdefault("children", [])

    # Drop a previous import so re-running replaces rather than duplicates.
    other["children"] = [
        c for c in other["children"] if c.get("name") != IMPORT_FOLDER
    ]

    now = _chrome_timestamp()
    next_id = _max_id({"children": list(roots.values())}) + 1

    def new_id():
        nonlocal next_id
        value = str(next_id)
        next_id += 1
        return value

    def url_node(item):
        return {
            "date_added": now,
            "guid": str(uuid.uuid4()),
            "id": new_id(),
            "name": item["name"],
            "type": "url",
            "url": item["url"],
        }

    children = []
    for title, items in folders:
        children.append({
            "children": [url_node(item) for item in items],
            "date_added": now,
            "date_modified": now,
            "guid": str(uuid.uuid4()),
            "id": new_id(),
            "name": title,
            "type": "folder",
        })

    # Loose bookmarks go straight into the import folder, unwrapped.
    children.extend(url_node(item) for item in loose)

    other["children"].append({
        "children": children,
        "date_added": now,
        "date_modified": now,
        "guid": str(uuid.uuid4()),
        "id": new_id(),
        "name": IMPORT_FOLDER,
        "type": "folder",
    })

    chrome["checksum"] = _checksum(roots)

    backup = "%s.backup-%s" % (CHROME_BOOKMARKS, datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(CHROME_BOOKMARKS, backup)

    tmp = CHROME_BOOKMARKS + ".tmp"
    with open(tmp, "w") as handle:
        json.dump(chrome, handle, indent=3)
    os.replace(tmp, CHROME_BOOKMARKS)

    return {"count": total, "backup": backup}

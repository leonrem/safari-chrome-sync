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
GROUPS_FOLDER = "Safari Tab Groups"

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


def _signature_of_planned(folders, loose, groups, include_groups):
    """Comparable shape of what this run would write."""
    entries = [(name, tuple((i["name"], i["url"]) for i in items))
               for name, items in folders]
    entries += [(None, ((i["name"], i["url"]),)) for i in loose]
    planned = {IMPORT_FOLDER: tuple(entries)}
    if include_groups:
        planned[GROUPS_FOLDER] = tuple(
            (name, tuple((i["name"], i["url"]) for i in items))
            for name, items in groups
        )
    return planned


def _signature_of_existing(other_children):
    """Same shape, read back from the folders already in Chrome."""
    existing = {}
    for top in other_children:
        if top.get("name") not in (IMPORT_FOLDER, GROUPS_FOLDER):
            continue
        entries = []
        for child in top.get("children", []):
            if child.get("type") == "folder":
                entries.append((
                    child.get("name"),
                    tuple((g.get("name"), g.get("url"))
                          for g in child.get("children", [])),
                ))
            else:
                entries.append((None, ((child.get("name"), child.get("url")),)))
        existing[top["name"]] = tuple(entries)
    return existing


def _prune_backups(keep=5):
    directory = os.path.dirname(CHROME_BOOKMARKS)
    prefix = os.path.basename(CHROME_BOOKMARKS) + ".backup-"
    backups = sorted(
        (f for f in os.listdir(directory) if f.startswith(prefix)), reverse=True
    )
    for stale in backups[keep:]:
        try:
            os.remove(os.path.join(directory, stale))
        except OSError:
            pass


def _chrome_is_running():
    import browsers

    return browsers.is_running(browsers.CHROME)


def _collect_groups():
    """Safari Tab Groups, shaped like bookmark folders."""
    import tabgroups

    try:
        groups = tabgroups.read_groups()
    except tabgroups.TabGroupError as exc:
        raise BookmarkError(str(exc))
    return [
        (g["name"], [{"name": t["title"], "url": t["url"]} for t in g["tabs"]])
        for g in groups
    ]


def safari_to_chrome(dry_run=False, include_groups=False, skip_if_unchanged=False):
    plist = _read_safari()
    folders, loose = _collect_safari(plist)
    total = sum(len(items) for _, items in folders) + len(loose)
    if not total:
        raise BookmarkError("Found no Safari bookmarks to import.")

    groups = _collect_groups() if include_groups else []
    group_total = sum(len(items) for _, items in groups)

    if dry_run:
        return {
            "count": total,
            "groups": len(groups),
            "group_tabs": group_total,
            "backup": None,
        }

    if _chrome_is_running():
        raise BookmarkError(
            "Quit Google Chrome first. Chrome keeps bookmarks in memory and "
            "would overwrite the imported file when it exits."
        )

    chrome = _read_chrome()
    roots = chrome["roots"]
    other = roots["other"]
    other.setdefault("children", [])

    # Unattended runs happen every 30 minutes; rewriting an identical file each
    # time would churn Chrome's bookmarks and pile up backups for no reason.
    if skip_if_unchanged:
        planned = _signature_of_planned(folders, loose, groups, include_groups)
        existing = _signature_of_existing(other["children"])
        if all(existing.get(k) == v for k, v in planned.items()):
            return {
                "count": total,
                "groups": len(groups),
                "group_tabs": group_total,
                "backup": None,
                "skipped": True,
            }

    # Drop previous imports so re-running replaces rather than duplicates.
    replaced = {IMPORT_FOLDER}
    if include_groups:
        replaced.add(GROUPS_FOLDER)
    other["children"] = [
        c for c in other["children"] if c.get("name") not in replaced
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

    def folder_node(name, items):
        return {
            "children": [url_node(item) for item in items],
            "date_added": now,
            "date_modified": now,
            "guid": str(uuid.uuid4()),
            "id": new_id(),
            "name": name,
            "type": "folder",
        }

    children = [folder_node(title, items) for title, items in folders]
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

    if groups:
        other["children"].append({
            "children": [folder_node(name, items) for name, items in groups],
            "date_added": now,
            "date_modified": now,
            "guid": str(uuid.uuid4()),
            "id": new_id(),
            "name": GROUPS_FOLDER,
            "type": "folder",
        })

    chrome["checksum"] = _checksum(roots)

    backup = "%s.backup-%s" % (CHROME_BOOKMARKS, datetime.now().strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(CHROME_BOOKMARKS, backup)
    _prune_backups()

    tmp = CHROME_BOOKMARKS + ".tmp"
    with open(tmp, "w") as handle:
        json.dump(chrome, handle, indent=3)
    os.replace(tmp, CHROME_BOOKMARKS)

    return {
        "count": total,
        "groups": len(groups),
        "group_tabs": group_total,
        "backup": backup,
    }

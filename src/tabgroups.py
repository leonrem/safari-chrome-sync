"""Read Safari Tab Groups.

Tab Groups are not exposed to AppleScript at all -- the term does not even
parse -- so they are read straight out of Safari's own SQLite store.

Notes on that store:

* It lives in Safari's sandbox container, not ~/Library/Safari. The copies of
  LastSession.plist / CloudTabs.db in ~/Library/Safari are stale leftovers.
* Reading it requires Full Disk Access.
* `bookmarks` holds both groups and tabs: type 1 is a group, type 0 is a tab,
  linked by `parent`. Top-level groups have parent 0.
* Rows with special_id != 0 are Safari's internal containers (pinned,
  recentlyClosed, ...), not user groups.
* The file is in WAL mode, so it is opened `mode=ro` rather than `immutable=1`
  to avoid reading a stale snapshot that ignores the write-ahead log.
"""

import os
import sqlite3

SAFARI_TABS_DB = os.path.expanduser(
    "~/Library/Containers/com.apple.Safari/Data/Library/Safari/SafariTabs.db"
)


class TabGroupError(RuntimeError):
    pass


def _connect():
    if not os.path.exists(SAFARI_TABS_DB):
        raise TabGroupError(
            "No Safari tab database at %s.\nTab Groups need Safari 15 or later."
            % SAFARI_TABS_DB
        )
    try:
        # mode=ro still consults the -wal file, so recent changes are included.
        return sqlite3.connect("file:%s?mode=ro" % SAFARI_TABS_DB, uri=True)
    except sqlite3.OperationalError:
        try:
            # Fallback for when the -shm file cannot be opened; may omit the
            # most recent unmerged changes but is better than failing outright.
            return sqlite3.connect(
                "file:%s?immutable=1" % SAFARI_TABS_DB, uri=True
            )
        except sqlite3.OperationalError:
            raise TabGroupError(
                "Cannot read Safari's tab database (needs Full Disk Access).\n"
                "System Settings > Privacy & Security > Full Disk Access, then "
                "fully quit and reopen the app running this command."
            )


def read_groups(include_empty=False):
    """Return [{name, id, tabs:[{title,url}]}] for each user tab group."""
    conn = _connect()
    try:
        groups = []
        rows = conn.execute(
            "select id, title from bookmarks "
            "where type=1 and parent=0 and deleted=0 and special_id=0 "
            "order by order_index"
        ).fetchall()
        for gid, title in rows:
            if not title or not title.strip():
                continue
            tabs = [
                {"title": t or u, "url": u}
                for t, u in conn.execute(
                    "select title, url from bookmarks "
                    "where parent=? and type=0 and deleted=0 and url is not null "
                    "order by order_index",
                    (gid,),
                )
                if u
            ]
            if tabs or include_empty:
                groups.append({"name": title, "id": gid, "tabs": tabs})
        return groups
    finally:
        conn.close()


def find_group(name):
    """Look up one group by name: exact match first, then unique prefix match."""
    groups = read_groups()
    lowered = name.lower()

    for group in groups:
        if group["name"].lower() == lowered:
            return group

    partial = [g for g in groups if lowered in g["name"].lower()]
    if len(partial) == 1:
        return partial[0]
    if len(partial) > 1:
        raise TabGroupError(
            "%r matches several groups: %s"
            % (name, ", ".join(g["name"] for g in partial))
        )
    raise TabGroupError(
        "No tab group named %r. Available: %s"
        % (name, ", ".join(g["name"] for g in groups) or "(none)")
    )

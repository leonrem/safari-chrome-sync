#!/usr/bin/env python3
"""Sync open tabs (and optionally bookmarks) between Safari and Chrome."""

import argparse
import sys
from datetime import datetime

import browsers
import tabs

ALIASES = {
    "safari": browsers.SAFARI,
    "chrome": browsers.CHROME,
    "both": "both",
}


def cmd_snapshot(args):
    # Timestamped so the launchd log shows when each run happened.
    print("[%s] snapshot" % datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

    payload, captured, failed = tabs.snapshot()
    for app, session in captured.items():
        print("%-14s captured %d tabs" % (app, len(session["tabs"])))

    for app, exc in failed.items():
        stored = payload["sessions"].get(app, {}).get("tabs", [])
        kind = ("did not respond in time (busy or waking from sleep)"
                if isinstance(exc, browsers.AppleScriptTimeout) else str(exc))
        print("%-14s %s; kept %d stored tabs" % (app, kind, len(stored)))

    for app in tabs.BROWSERS:
        if app not in captured and app not in failed:
            stored = payload["sessions"].get(app, {}).get("tabs", [])
            print("%-14s not running; kept %d stored tabs" % (app, len(stored)))

    if args.auto_bookmarks:
        _auto_bookmarks()

    # Only a total failure is worth a non-zero exit; a partial capture is
    # still a useful snapshot.
    return 1 if failed and not captured else 0


def _auto_bookmarks():
    """Refresh Chrome's imported folders, but only while Chrome is closed.

    Chrome rewrites its bookmarks file on exit, so this is the only moment the
    import can safely happen unattended. Never fatal: a failure here must not
    cost us the tab snapshot that already succeeded.
    """
    import bookmarks

    if browsers.is_running(browsers.CHROME):
        print("bookmarks      skipped; Chrome is running")
        return

    try:
        result = bookmarks.safari_to_chrome(
            include_groups=True, skip_if_unchanged=True
        )
    except bookmarks.BookmarkError as exc:
        print("bookmarks      failed: %s" % exc)
        return

    if result.get("skipped"):
        print("bookmarks      already up to date")
    else:
        print("bookmarks      refreshed %d bookmarks, %d tab groups"
              % (result["count"], result["groups"]))


def cmd_restore(args):
    target = ALIASES[args.target]
    if target == "both":
        print("Pick a single target browser to restore into.", file=sys.stderr)
        return 2

    opened, truncated = tabs.restore(target, ALIASES[args.source], args.limit, args.dry_run)
    if not opened:
        print("%s is already up to date." % target)
        return 0

    verb = "Would open" if args.dry_run else "Opened"
    print("%s %d tabs in %s:" % (verb, len(opened), target))
    for tab in opened:
        print("  %s" % (tab["title"] or tab["url"]))
    if truncated:
        print("\nStopped at --limit %d. Re-run to open more." % args.limit)
    return 0


def cmd_status(args):
    stored = tabs.load()
    if not stored.get("sessions"):
        print("No snapshot yet. Run: sync.py snapshot")
        return 0

    print("Snapshot updated %s\n" % stored.get("updated_at", "unknown"))
    for app in tabs.BROWSERS:
        session = stored["sessions"].get(app)
        live = "running" if browsers.is_running(app) else "not running"
        if not session:
            print("%-14s no stored session (%s)" % (app, live))
            continue
        print("%-14s %d tabs, captured %s (%s)"
              % (app, len(session["tabs"]), session["captured_at"], live))

    merged = tabs.snapshot_urls("both")
    print("\n%d unique tabs across both browsers." % len(merged))
    return 0


def cmd_groups(args):
    import tabgroups

    try:
        groups = tabgroups.read_groups()
    except tabgroups.TabGroupError as exc:
        print("Error: %s" % exc, file=sys.stderr)
        return 1

    if not groups:
        print("No Safari tab groups found.")
        return 0

    for group in groups:
        print("%-28s %d tabs" % (group["name"], len(group["tabs"])))
        if args.verbose:
            for tab in group["tabs"]:
                print("    %s" % (tab["title"] or tab["url"]))
    print("\n%d groups, %d tabs total."
          % (len(groups), sum(len(g["tabs"]) for g in groups)))
    return 0


def cmd_open_group(args):
    import tabgroups

    target = ALIASES[args.target]
    try:
        group = tabgroups.find_group(args.name)
    except tabgroups.TabGroupError as exc:
        print("Error: %s" % exc, file=sys.stderr)
        return 1

    if not group["tabs"]:
        print("Tab group %r is empty." % group["name"])
        return 0

    urls = [t["url"] for t in group["tabs"]]
    truncated = len(urls) > args.limit
    urls = urls[:args.limit]

    verb = "Would open" if args.dry_run else "Opening"
    print("%s %d tabs from %r in %s:" % (verb, len(urls), group["name"], target))
    for tab in group["tabs"][:args.limit]:
        print("  %s" % (tab["title"] or tab["url"]))

    if not args.dry_run:
        browsers.open_tabs(target, urls)
    if truncated:
        print("\nStopped at --limit %d." % args.limit)
    return 0


def cmd_bookmarks(args):
    import bookmarks

    try:
        result = bookmarks.safari_to_chrome(
            dry_run=args.dry_run, include_groups=args.groups
        )
    except bookmarks.BookmarkError as exc:
        print("Error: %s" % exc, file=sys.stderr)
        return 1

    verb = "Would import" if args.dry_run else "Imported"
    print("%s %d Safari bookmarks into Chrome's \"%s\" folder."
          % (verb, result["count"], bookmarks.IMPORT_FOLDER))
    if result.get("groups"):
        print("%s %d tab groups (%d tabs) into \"%s\"."
              % (verb, result["groups"], result["group_tabs"],
                 bookmarks.GROUPS_FOLDER))
    if result.get("backup"):
        print("Chrome bookmarks backed up to %s" % result["backup"])
    return 0


def main():
    parser = argparse.ArgumentParser(prog="sync.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    snapshot = sub.add_parser("snapshot", help="capture open tabs to data/tabs.json")
    snapshot.add_argument("--auto-bookmarks", action="store_true",
                          help="also refresh Chrome bookmarks when Chrome is closed")
    snapshot.set_defaults(func=cmd_snapshot)

    restore = sub.add_parser("restore", help="open snapshot tabs that are missing")
    restore.add_argument("target", choices=["safari", "chrome"])
    restore.add_argument("--source", choices=["safari", "chrome", "both"], default="both")
    restore.add_argument("--limit", type=int, default=50)
    restore.add_argument("--dry-run", action="store_true")
    restore.set_defaults(func=cmd_restore)

    sub.add_parser("status", help="show what is stored and what is live").set_defaults(
        func=cmd_status
    )

    groups_cmd = sub.add_parser("groups", help="list Safari tab groups")
    groups_cmd.add_argument("-v", "--verbose", action="store_true", help="list each tab")
    groups_cmd.set_defaults(func=cmd_groups)

    open_group = sub.add_parser("open-group", help="open a Safari tab group in a browser")
    open_group.add_argument("name", help="tab group name (partial match allowed)")
    open_group.add_argument("target", choices=["safari", "chrome"], nargs="?",
                            default="chrome")
    open_group.add_argument("--limit", type=int, default=50)
    open_group.add_argument("--dry-run", action="store_true")
    open_group.set_defaults(func=cmd_open_group)

    bookmarks_cmd = sub.add_parser("bookmarks", help="import Safari bookmarks into Chrome")
    bookmarks_cmd.add_argument("--dry-run", action="store_true")
    bookmarks_cmd.add_argument("--groups", action="store_true",
                               help="also import tab groups as bookmark folders")
    bookmarks_cmd.set_defaults(func=cmd_bookmarks)

    args = parser.parse_args()
    try:
        return args.func(args)
    except browsers.AppleScriptTimeout as exc:
        print("Browser did not respond: %s" % exc, file=sys.stderr)
        print("The app accepted the request but never answered -- usually it is "
              "busy or still waking from sleep. Retrying normally works.",
              file=sys.stderr)
        return 1
    except browsers.AppleScriptError as exc:
        print("AppleScript error: %s" % exc, file=sys.stderr)
        if "-1743" in str(exc) or "not allowed" in str(exc):
            print("Grant permission under System Settings > Privacy & Security > "
                  "Automation.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

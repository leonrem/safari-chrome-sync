#!/usr/bin/env python3
"""Sync open tabs (and optionally bookmarks) between Safari and Chrome."""

import argparse
import sys

import browsers
import tabs

ALIASES = {
    "safari": browsers.SAFARI,
    "chrome": browsers.CHROME,
    "both": "both",
}


def cmd_snapshot(args):
    payload, captured = tabs.snapshot()
    if not captured:
        print("No browser running; snapshot left unchanged.")
        return 0
    for app, session in captured.items():
        print("%-14s captured %d tabs" % (app, len(session["tabs"])))
    skipped = [a for a in tabs.BROWSERS if a not in captured]
    for app in skipped:
        stored = payload["sessions"].get(app, {}).get("tabs", [])
        print("%-14s not running; kept %d stored tabs" % (app, len(stored)))
    return 0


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


def cmd_bookmarks(args):
    import bookmarks

    try:
        result = bookmarks.safari_to_chrome(dry_run=args.dry_run)
    except bookmarks.BookmarkError as exc:
        print("Error: %s" % exc, file=sys.stderr)
        return 1

    verb = "Would import" if args.dry_run else "Imported"
    print("%s %d Safari bookmarks into Chrome's \"%s\" folder."
          % (verb, result["count"], bookmarks.IMPORT_FOLDER))
    if result.get("backup"):
        print("Chrome bookmarks backed up to %s" % result["backup"])
    return 0


def main():
    parser = argparse.ArgumentParser(prog="sync.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("snapshot", help="capture open tabs to data/tabs.json").set_defaults(
        func=cmd_snapshot
    )

    restore = sub.add_parser("restore", help="open snapshot tabs that are missing")
    restore.add_argument("target", choices=["safari", "chrome"])
    restore.add_argument("--source", choices=["safari", "chrome", "both"], default="both")
    restore.add_argument("--limit", type=int, default=50)
    restore.add_argument("--dry-run", action="store_true")
    restore.set_defaults(func=cmd_restore)

    sub.add_parser("status", help="show what is stored and what is live").set_defaults(
        func=cmd_status
    )

    bookmarks_cmd = sub.add_parser("bookmarks", help="import Safari bookmarks into Chrome")
    bookmarks_cmd.add_argument("--dry-run", action="store_true")
    bookmarks_cmd.set_defaults(func=cmd_bookmarks)

    args = parser.parse_args()
    try:
        return args.func(args)
    except browsers.AppleScriptError as exc:
        print("AppleScript error: %s" % exc, file=sys.stderr)
        print("Grant your terminal permission under System Settings > Privacy & "
              "Security > Automation.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

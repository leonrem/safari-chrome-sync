# safari-chrome-sync

Keep the tabs you are working on available in both Safari and Chrome on macOS.

A background job snapshots your open tabs from both browsers every 30 minutes
into `data/tabs.json`. One command reopens that session in whichever browser
you are in, in a window of its own, skipping anything already open.

Bookmarks can be imported one-way from Safari into Chrome. Passwords are
intentionally out of scope — see [docs/passwords.md](docs/passwords.md).

## Requirements

- macOS 11 or later
- System Python (`/usr/bin/python3`) — ships with the Xcode Command Line Tools
- No third-party packages

## Install

```bash
git clone <your-fork-url> safari-chrome-sync
cd safari-chrome-sync
./install.sh
```

The first run triggers a macOS prompt asking to let your terminal control
Safari and Chrome. Approve it, or snapshots come back empty.

## Usage

```bash
python3 src/sync.py snapshot            # capture open tabs from both browsers
python3 src/sync.py status              # what is stored, and what is live now
python3 src/sync.py restore safari      # reopen the session in Safari
python3 src/sync.py restore chrome      # reopen the session in Chrome
```

Useful flags:

```bash
python3 src/sync.py restore safari --dry-run          # list, open nothing
python3 src/sync.py restore safari --source chrome    # only Chrome's tabs
python3 src/sync.py restore chrome --limit 10         # cap how many open
```

## Behaviour worth knowing

**Nothing is ever closed.** Restore only opens URLs that are not already open
in the target browser, so a restore can never lose work in progress.

**Restored tabs land in a new window,** keeping them separate from whatever you
already had open.

**A closed browser is not treated as an empty one.** If Safari is shut when the
snapshot runs, its stored session is kept as-is rather than overwritten with
zero tabs — quitting a browser never erases its saved session.

**Private windows are skipped.** Chrome incognito windows are filtered out, and
Safari private windows are not scriptable by macOS in the first place.

**Duplicates collapse.** URLs are compared ignoring trailing slashes, case, and
`#fragments`, so the same page open twice is stored once.

**There is a `--limit` (default 50)** so a large snapshot cannot flood you with
hundreds of tabs by accident.

## Bookmarks (Safari → Chrome, one-way)

```bash
python3 src/sync.py bookmarks --dry-run   # count what would be imported
python3 src/sync.py bookmarks             # import (Chrome must be quit)
```

Safari bookmarks are imported into a single **"Safari"** folder inside Chrome's
*Other bookmarks*. That folder is replaced on each run, so re-running updates
rather than duplicates, and your Chrome bookmarks are never modified. The
existing Chrome bookmarks file is backed up next to itself before any write.

Two constraints, both unavoidable:

- **Reading Safari bookmarks needs Full Disk Access.** macOS protects
  `~/Library/Safari`. Grant it to your terminal under *System Settings >
  Privacy & Security > Full Disk Access* and restart the terminal.
- **Chrome must be quit.** Chrome holds bookmarks in memory and rewrites the
  file on exit, so it would discard an import performed while running.

The sync is one-way by design. Safari's AppleScript interface has no API for
creating bookmarks, and writing `Bookmarks.plist` directly gets overwritten by
Safari on quit — so Chrome → Safari cannot be done reliably and is not
attempted here.

## Uninstall

```bash
./uninstall.sh
```

Removes the background job. Your snapshots in `data/` are left alone.

## Privacy

`data/` is gitignored. `data/tabs.json` is a record of your real browsing
session — keep it local.

# safari-chrome-sync

Keep the tabs you are working on available in both Safari and Chrome on macOS.

A background job snapshots your open tabs from both browsers every 30 minutes
into `data/tabs.json`. One command reopens that session in whichever browser
you are in, in a window of its own, skipping anything already open. The same
job keeps the imported bookmark folders current whenever it finds Chrome
closed.

Safari Tab Groups can be listed and opened in Chrome, and bookmarks imported
one-way from Safari into Chrome. Passwords and history are intentionally out of
scope — see [docs/passwords.md](docs/passwords.md) and *History* below for what
to use instead.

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

## Safari Tab Groups → Chrome

```bash
python3 src/sync.py groups              # list your tab groups
python3 src/sync.py groups -v           # ...and every tab in them
python3 src/sync.py open-group Numerai         # open it in Chrome (default)
python3 src/sync.py open-group Numerai safari  # or back into Safari
python3 src/sync.py open-group "Blog building" --dry-run
```

The group name is matched loosely — `numerai` finds `Numerai`. If a fragment
matches more than one group you get told which, rather than a guess.

Tab groups are read **live** from Safari, not from the snapshot, so they are
always current. They also need **Full Disk Access** (same grant as bookmarks).

Why this reads a database instead of using AppleScript: Safari exposes no
scripting interface for Tab Groups at all — the term does not parse. The data
comes from `SafariTabs.db` inside Safari's sandbox container. Note that the
`LastSession.plist` and `CloudTabs.db` files in `~/Library/Safari` look like
the right source but are stale leftovers; the live store is the container copy.
It is opened read-only, and this project never writes to it.

## Bookmarks (Safari → Chrome, one-way)

```bash
python3 src/sync.py bookmarks --dry-run   # count what would be imported
python3 src/sync.py bookmarks             # import (Chrome must be quit)
python3 src/sync.py bookmarks --groups    # also import tab groups as folders
```

`--groups` adds a second folder, **Other bookmarks → Safari Tab Groups**, with
one subfolder per tab group and every tab as a clickable bookmark.

**These folders keep themselves up to date.** The background job refreshes them
automatically whenever it runs and finds Chrome closed — which is the only
moment Chrome will not overwrite the file on its way out. In practice that
means overnight, or any time you quit Chrome for a while. Run the command by
hand when you want the update immediately.

Two things stop that from becoming disruptive: the job compares what it would
write against what is already there and does nothing at all when they match, so
an idle overnight does not rewrite your bookmarks 16 times; and backups are
pruned to the 5 most recent.

Safari bookmarks are imported into a single **"Safari"** folder inside Chrome's
*Other bookmarks* — note that this is not the bookmarks bar, so look under
*Other bookmarks* (or `chrome://bookmarks`) rather than along the top of the
window. That folder is replaced on each run, so re-running updates rather than
duplicates, and your Chrome bookmarks are never modified. The existing Chrome
bookmarks file is backed up next to itself before any write.

Two constraints, both unavoidable:

- **Reading Safari bookmarks needs Full Disk Access.** macOS protects
  `~/Library/Safari`. Grant it under *System Settings > Privacy & Security >
  Full Disk Access* to the app that actually runs the command — Terminal,
  iTerm, or an editor with an embedded terminal — then fully quit and reopen
  that app. Granting it to the wrong app is the usual reason this keeps
  failing.
- **Chrome must be quit.** Chrome holds bookmarks in memory and rewrites the
  file on exit, so it would discard an import performed while running.

The sync is one-way by design. Safari's AppleScript interface has no API for
creating bookmarks, and writing `Bookmarks.plist` directly gets overwritten by
Safari on quit — so Chrome → Safari cannot be done reliably and is not
attempted here.

## History: use Chrome's own importer

History is deliberately not handled by this project. Chrome already ships an
importer that reads Safari's history directly, and it writes Chrome's history
database correctly by construction:

**Chrome > File > Import Bookmarks and Settings… > Safari > tick Browsing
History > Import**

Two things to know:

- **Untick "Favorites/Bookmarks"** if you already ran `sync.py bookmarks`, or
  you will end up with two copies of the same bookmarks.
- **Chrome needs Full Disk Access too.** If Safari is missing from the dropdown
  or the import comes back empty, grant it under *System Settings > Privacy &
  Security > Full Disk Access* and restart Chrome. This is the same permission
  wall as the rest of this project, just applied to Chrome instead.

A scripted version was considered and rejected. Chrome's `History` file is a
live SQLite database with linked `urls` and `visits` tables plus autocomplete
ranking data. Unlike the bookmarks file — a single JSON blob whose checksum can
be verified exactly — a malformed history write fails quietly, degrading
omnibox suggestions or prompting Chrome to rebuild the file. The built-in
importer is not worth replacing.

## Uninstall

```bash
./uninstall.sh
```

Removes the background job. Your snapshots in `data/` are left alone.

## Privacy

`data/` is gitignored. `data/tabs.json` is a record of your real browsing
session — keep it local.

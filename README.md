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

Then grant two macOS permissions. Both are hard walls — nothing here can work
around either of them.

**1. Automation.** The first run raises a prompt asking to let the app control
Safari and Chrome. Approve it, or every snapshot comes back empty.

**2. Full Disk Access**, needed for tab groups and bookmarks. *System Settings
> Privacy & Security > Full Disk Access*, then fully quit and reopen the app.

> Grant it to **whichever app actually runs the command** — Terminal, iTerm, or
> an editor with a built-in terminal. Granting it to the wrong app is the most
> common reason this appears broken: everything keeps reporting a permission
> error even though a permission was clearly granted.

Finally, seed the Chrome import once, with **Chrome quit**:

```bash
python3 src/sync.py bookmarks --groups
```

## How it works day to day

**Automatic, every 30 minutes, nothing to run:**

- Open tabs are captured from both browsers into `data/tabs.json`.
- The imported bookmark folders in Chrome are refreshed — but only when the
  job finds Chrome closed, and only if something actually changed. Chrome
  rewrites its bookmarks file on exit, so that is the one safe moment.

**On demand, when you want something:**

| Command | Use it when |
|---|---|
| `restore chrome` / `restore safari` | You want your session in that browser. Opens a new window, skips anything already open, never closes a tab. |
| `groups` | You want to see your Safari tab groups. |
| `open-group "Blog building"` | You want one specific group open in Chrome. |
| `status` | You want to know what is stored, what is live, and when it last ran. |
| `bookmarks --groups` | You want the Chrome bookmark folders updated right now rather than waiting for Chrome to be closed. |

Add `--dry-run` to `restore` or `open-group` to see what would open without
opening anything.

**Nothing in this project ever closes a tab or deletes a bookmark.** Restores
only add what is missing, and the Chrome bookmarks file is backed up before
every write.

## What this deliberately does not do

- **macOS only**, Safari and Chrome only.
- **Bookmarks go one way**, Safari → Chrome. Safari exposes no AppleScript API
  for creating bookmarks and rewrites its own file on quit, so the reverse
  cannot be done reliably. This is a Safari limitation, not a shortcut.
- **History is not synced.** Chrome ships an importer that already does this
  correctly — see *History* below.
- **Passwords are not synced.** Doing it would mean writing every credential to
  disk as plaintext on a schedule. See [docs/passwords.md](docs/passwords.md).

## Command reference

```bash
python3 src/sync.py snapshot                          # capture open tabs now
python3 src/sync.py snapshot --auto-bookmarks         # ...and refresh bookmarks
                                                      #    if Chrome is closed
python3 src/sync.py status                            # stored vs live
python3 src/sync.py restore safari                    # reopen session in Safari
python3 src/sync.py restore chrome                    # reopen session in Chrome
python3 src/sync.py groups [-v]                       # list tab groups
python3 src/sync.py open-group NAME [safari|chrome]   # open one tab group
python3 src/sync.py bookmarks [--groups]              # import into Chrome
```

Useful flags:

```bash
python3 src/sync.py restore safari --dry-run          # list, open nothing
python3 src/sync.py restore safari --source chrome    # only Chrome's tabs
python3 src/sync.py restore chrome --limit 10         # cap how many open
python3 src/sync.py open-group Numerai --dry-run      # preview a group
```

## Behaviour worth knowing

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

## Troubleshooting

Check what the background job is actually doing first — every run is
timestamped:

```bash
tail -20 data/sync.log
launchctl print gui/$UID/com.safari-chrome-sync | grep -E "runs|last exit"
```

**Snapshots are empty, or every browser reads as not running.** Automation
permission was never approved. Re-approve under *System Settings > Privacy &
Security > Automation*.

**"Cannot read Safari's bookmarks" or tab groups fail, even though Full Disk
Access is granted.** It is almost certainly granted to the wrong app. It must
be the app that runs the command, and that app must be fully quit and reopened
afterwards.

**"Quit Google Chrome first."** Working as intended. Chrome would overwrite the
import on exit. Quit Chrome, or wait for the background job to do it for you.

**"Browser did not respond … busy or waking from sleep."** A browser resuming
from sleep can accept an Apple Event and never answer it. The job retries once
and keeps whatever the other browser returned; the next run normally succeeds.
This is not a permission problem, and granting more permissions will not fix
it.

**The snapshot looks old.** Compare the timestamp in `data/sync.log` against
`status`. The job only runs while you are logged in, so a machine that was
asleep simply has fewer runs.

## Uninstall

```bash
./uninstall.sh
```

Removes the background job. Your snapshots in `data/` are left alone.

## Privacy

`data/` is gitignored. `data/tabs.json` is a record of your real browsing
session — keep it local.

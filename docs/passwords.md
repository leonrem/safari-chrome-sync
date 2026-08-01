# Password sync: use a manager, not a script

**This project does not automate password syncing, and that is deliberate.**

## Why there is no script here

Safari keeps passwords in the macOS Keychain and Chrome keeps them in a
Chrome-managed store, both encrypted at rest with keys tied to your login
session. Any script that moved credentials between them would have to decrypt
both stores and hold your entire password set as plaintext on disk, however
briefly. A daily background job doing that unattended is a bad trade: it turns
a routine convenience into a single file that compromises every account you
own.

The remaining honest option is a one-time manual export/import, which you
should do yourself rather than hand to an automated job.

## The recommended setup: one vault, two extensions

Instead of syncing Safari's store to Chrome's store, stop using either as the
source of truth. Put passwords in a dedicated manager and install its extension
in both browsers. Both then read from the same vault, so they are always in
sync with no copying at all.

Good options: **Bitwarden** (free tier covers this, open source),
**1Password**, or **iCloud Keychain + the iCloud Passwords Chrome extension**
if you want to stay in Apple's ecosystem.

The iCloud route is the least work if you are already all-in on Safari: Apple
ships an official Chrome extension that exposes Keychain passwords to Chrome
directly, no export step at all.

## If you do a one-time migration

Do these steps yourself, in the browser UI. Do not script them.

1. Export from the source browser (Safari: Settings > Passwords > the "..."
   menu > Export; Chrome: Settings > Autofill > Password Manager > Settings >
   Export). Both require authenticating.
2. Import the resulting file into your password manager.
3. **Delete the exported file immediately, and empty the Trash.** The export is
   an unencrypted CSV. Until it is gone, it is the least secure file on your
   machine.
4. Turn off password saving in the browsers themselves so the vault stays the
   single source of truth.

## What is in `.gitignore` and why

`data/` is excluded from git because tab snapshots are real browsing history.
No credential ever passes through this project, but be aware the snapshot does
record which sites you had open — treat `data/tabs.json` as private, and do not
commit it or paste it anywhere.

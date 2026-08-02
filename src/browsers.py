"""AppleScript-backed reads and writes for Safari and Chrome tabs."""

import subprocess
import time

UNIT = "\x1f"
RECORD = "\x1e"

SAFARI = "Safari"
CHROME = "Google Chrome"

# Safari exposes tab titles as `name`, Chrome as `title`.
_TITLE_PROPERTY = {SAFARI: "name", CHROME: "title"}

# A browser that is still resuming from sleep can accept an Apple Event and
# then not answer it. The default Apple Event timeout is around two minutes,
# which would stall a scheduled run, so a shorter one is set explicitly.
SCRIPT_TIMEOUT = 20


class AppleScriptError(RuntimeError):
    pass


class AppleScriptTimeout(AppleScriptError):
    """The app accepted the event but did not answer -- usually busy, not denied."""


def _run(script, timeout=SCRIPT_TIMEOUT):
    wrapped = "with timeout of %d seconds\n%s\nend timeout" % (timeout, script)
    try:
        result = subprocess.run(
            ["osascript", "-e", wrapped],
            capture_output=True,
            text=True,
            timeout=timeout + 10,
        )
    except subprocess.TimeoutExpired:
        raise AppleScriptTimeout("osascript did not return within %ds" % (timeout + 10))

    if result.returncode != 0:
        stderr = result.stderr.strip() or "osascript failed"
        # -1712 is errAETimeout: delivered but unanswered. Distinct from -1743
        # (not authorised), which is the one that actually needs a permission fix.
        if "-1712" in stderr or "timed out" in stderr:
            raise AppleScriptTimeout(stderr)
        raise AppleScriptError(stderr)
    return result.stdout


def _run_with_retry(script, attempts=2, delay=3):
    """Retry once on timeout: a browser waking from sleep usually settles quickly."""
    for attempt in range(1, attempts + 1):
        try:
            return _run(script)
        except AppleScriptTimeout:
            if attempt == attempts:
                raise
            time.sleep(delay)


def is_running(app):
    out = _run('if application "%s" is running then return "yes"\nreturn "no"' % app).strip()
    return out == "yes"


def _read_script(app):
    title_prop = _TITLE_PROPERTY[app]
    # Chrome marks private windows with mode "incognito"; those are never captured.
    skip_incognito = (
        '            set windowMode to "normal"\n'
        "            try\n"
        "                set windowMode to mode of window w\n"
        "            end try\n"
        '            if windowMode is not "normal" then set skipWindow to true\n'
        if app == CHROME
        else ""
    )
    return """
if application "{app}" is not running then return ""
tell application "{app}"
    set unitSep to (ASCII character 31)
    set recSep to (ASCII character 30)
    set out to ""
    repeat with w from 1 to (count of windows)
        set skipWindow to false
{skip_incognito}        if not skipWindow then
            set tabCount to 0
            try
                set tabCount to count of tabs of window w
            end try
            repeat with t from 1 to tabCount
                set tabURL to ""
                set tabTitle to ""
                try
                    set tabURL to URL of tab t of window w
                end try
                try
                    set tabTitle to {title_prop} of tab t of window w
                end try
                if tabURL is not "" then
                    set out to out & (w as text) & unitSep & tabURL & unitSep & tabTitle & recSep
                end if
            end repeat
        end if
    end repeat
    return out
end tell
""".format(app=app, title_prop=title_prop, skip_incognito=skip_incognito)


def read_tabs(app):
    """Return [{window, url, title}] for the app, or [] when it is not running."""
    raw = _run_with_retry(_read_script(app))
    tabs = []
    for record in raw.split(RECORD):
        record = record.strip("\n")
        if not record:
            continue
        parts = record.split(UNIT)
        if len(parts) != 3:
            continue
        window, url, title = parts
        if not url.startswith(("http://", "https://")):
            continue
        tabs.append({"window": int(window), "url": url, "title": title})
    return tabs


def _applescript_string(value):
    return '"%s"' % value.replace("\\", "\\\\").replace('"', '\\"')


def open_tabs(app, urls, new_window=True):
    """Open URLs, by default grouped into a fresh window of their own.

    The first URL claims the window's initial tab so the restored session does
    not start with a blank page.
    """
    if not urls:
        return 0

    first = _applescript_string(urls[0])
    if app == SAFARI:
        if new_window:
            # A new Safari window does not become `front window` while Safari is
            # in the background, so identify it by diffing window ids instead.
            opening = (
                "    set priorIDs to {}\n"
                "    try\n"
                "        set priorIDs to id of every window\n"
                "    end try\n"
                "    make new document with properties {URL:%s}\n"
                "    set targetWindow to missing value\n"
                "    repeat with w in windows\n"
                "        if priorIDs does not contain (id of w) then\n"
                "            set targetWindow to w\n"
                "            exit repeat\n"
                "        end if\n"
                "    end repeat\n"
                "    if targetWindow is missing value then set targetWindow to front window"
            ) % first
        else:
            opening = "    if (count of windows) is 0 then make new document\n"
            opening += "    set targetWindow to front window\n"
            opening += "    tell targetWindow to make new tab with properties {URL:%s}" % first
    else:
        if new_window:
            opening = "    set targetWindow to make new window\n"
            opening += "    set URL of active tab of targetWindow to %s" % first
        else:
            opening = "    if (count of windows) is 0 then make new window\n"
            opening += "    set targetWindow to front window\n"
            opening += "    tell targetWindow to make new tab with properties {URL:%s}" % first

    rest = "\n".join(
        "    tell targetWindow to make new tab with properties {URL:%s}" % _applescript_string(u)
        for u in urls[1:]
    )

    script = 'tell application "{app}"\n{opening}\n{rest}\nend tell'.format(
        app=app, opening=opening, rest=rest
    )
    _run(script)
    return len(urls)

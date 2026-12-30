"""Deliver one desktop notification and handle its optional Open action."""
import html
import re
import subprocess
import sys


def deliver(summary, body, link="", label=""):
    command = ["notify-send", "-a", "T3 Code", "-t", "12000"]
    actionable = bool(label and re.fullmatch(
        r"t3code://threads/(?:[a-zA-Z0-9_-]|%3A){1,128}/(?:[a-zA-Z0-9_-]|%3A){1,128}", link))
    if actionable:
        command.extend(["-A", "open=" + label])
    command.extend(["--", summary, html.escape(body, quote=False)])
    try:
        result = subprocess.run(command, capture_output=True, timeout=60)
        if actionable and result.returncode == 0 and result.stdout.strip() == b"open":
            subprocess.Popen(["xdg-open", link])
    except (OSError, subprocess.TimeoutExpired):
        pass


if __name__ == "__main__":
    deliver(*sys.argv[1:])

"""The clone's repository for Caliber's Skills over MCP (PRD skills-marketplace, requirement 31).

Claude Code runs this as the Caliber server's headersHelper when it connects
(`python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/repo-header.py"`), in the plugin's own folder. The
session's folder never enters the command (Claude Code puts a substituted folder into the command
as it is, and a shell reads it): the script finds the folder itself, as the working folder of the
Claude Code process that started it. It prints one header, X-Caliber-Repo, naming that folder's
`origin` remote as host/path, without `.git`, a port or any credential, so Caliber lists that
repository's skills. Anything else (no folder found, no clone, no origin, a remote that is no host
and path) prints {} and Caliber lists the groups listed for everyone. It never prints
Authorization: that would replace the person's sign-in.
"""
import json
import os
import re
import subprocess
import sys
from urllib.parse import urlsplit

#: How far up the process tree the session's folder is looked for: Claude Code, or the shell it
#: ran this command with, and the one above.
DEPTH = 4
TIMEOUT = 3


def cwd_of(pid):
    """A process's working folder: /proc on Linux, lsof on macOS; None when unknown."""
    try:
        return os.readlink(f"/proc/{pid}/cwd")
    except OSError:
        pass
    try:
        out = subprocess.run(["lsof", "-a", "-p", str(pid), "-d", "cwd", "-Fn"],
                             capture_output=True, text=True, timeout=TIMEOUT).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    for line in out.splitlines():
        if line.startswith("n/"):
            return line[1:]
    return None


def parent_of(pid):
    try:
        with open(f"/proc/{pid}/stat") as stat:
            return int(stat.read().rsplit(")", 1)[1].split()[1])
    except (OSError, ValueError, IndexError):
        pass
    try:
        out = subprocess.run(["ps", "-o", "ppid=", "-p", str(pid)], capture_output=True,
                             text=True, timeout=TIMEOUT).stdout.strip()
        return int(out) if out else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def session_folder():
    """The first working folder, from this process up the tree, that is not the plugin's own:
    Claude Code runs a plugin's helper in the plugin's folder, and its own working folder is the
    session's."""
    plugin = os.path.realpath(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    found, pid = os.getcwd(), os.getppid()
    for _ in range(DEPTH):
        if found and os.path.isdir(found):
            real = os.path.realpath(found)
            if real != plugin and not real.startswith(plugin + os.sep):
                return found
        if not pid or pid <= 1:
            return None
        found, pid = cwd_of(pid), parent_of(pid)
    return None


def repository_of(url):
    """`host/owner/name` of a remote, or None (as sync.py's `repository_of`)."""
    url = (url or "").strip()
    if not url or "\n" in url or "\r" in url:
        return None
    if "://" in url:
        try:
            parts = urlsplit(url)
            host, path = parts.hostname or "", parts.path
            if parts.scheme == "file":           # a folder on this machine, never sent
                return None
        except ValueError:
            return None
    else:
        found = re.fullmatch(r"(?:[^@/:]+@)?([^@/:]+):(.+)", url)
        if not found:
            return None
        host, path = found.group(1), found.group(2)
    path = path.strip("/")
    path = path[:-4] if path.endswith(".git") else path
    host = host.lower()
    host = host[4:] if host.startswith("www.") else host
    key = f"{host}/{path}".lower()
    return key if re.fullmatch(r"[a-z0-9.-]+(?:/[a-z0-9._%-]+){2,}", key) else None


def main():
    folder = session_folder()
    key = None
    if folder:
        try:
            remote = subprocess.run(["git", "-C", folder, "remote", "get-url", "origin"],
                                    capture_output=True, text=True, timeout=TIMEOUT,
                                    env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
            key = repository_of(remote.stdout) if remote.returncode == 0 else None
        except (OSError, subprocess.SubprocessError):
            key = None
    print(json.dumps({"X-Caliber-Repo": key} if key else {}))


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001  (a helper that fails must still print JSON)
        print("{}")
    sys.exit(0)

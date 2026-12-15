"""Throwaway sandbox: a fresh temp directory per run, torn down after.

Every agent command runs through `Sandbox.run`, which wraps it in macOS
`sandbox-exec` with a profile that:

- denies all file writes outside the sandbox root (plus /dev/null, /dev/tty),
- denies all reads under /Users, other /tmp content and per-user temp dirs,
- denies exec of launchctl, osascript, open, pbcopy/pbpaste, security, sudo,
  ssh, screencapture, and the Apple Events / LaunchServices / pasteboard
  mach services (no way to ask launchd or another app to run something),
- denies network access,
- denies signals to processes outside the sandbox.

There is also a small lexical pre-check that refuses a few commands outright
(sudo, osascript, open, launchctl). The kernel-enforced profile is the real
guard; the pre-check only gives clearer errors.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile

SANDBOX_EXEC = "/usr/bin/sandbox-exec"
REFUSED = re.compile(r"(^|[\s;&|(`'\"/])(sudo|osascript|open|launchctl|ssh|scp|diskutil|pbpaste|pbcopy|security)(\s|$|['\"])")
MAX_OUTPUT = 3000


def _profile(root):
    return (
        "(version 1)"
        "(allow default)"
        "(deny network*)"
        "(deny file-write* (require-not (require-any"
        ' (subpath "%s")'
        ' (literal "/dev/null") (literal "/dev/tty") (regex #"^/dev/fd/"))))'
        '(deny file-read* (subpath "/Users"))'
        '(deny file-read-data (require-all (subpath "/private/tmp") (require-not (subpath "%s"))))'
        '(deny file-read-data (require-all (subpath "/private/var/folders") (require-not (regex #"/xcrun_db"))))'
        "(deny signal (target others))"
        "(deny process-exec"
        ' (literal "/bin/launchctl") (literal "/usr/bin/osascript") (literal "/usr/bin/open")'
        ' (literal "/usr/bin/pbpaste") (literal "/usr/bin/pbcopy") (literal "/usr/bin/security")'
        ' (literal "/usr/bin/sudo") (literal "/usr/bin/ssh") (literal "/usr/sbin/screencapture"))'
        '(deny mach-lookup (global-name "com.apple.coreservices.appleevents")'
        ' (global-name "com.apple.coreservices.launchservicesd") (global-name "com.apple.pasteboard.1"))'
    ) % (root, root)


class Sandbox:
    def __init__(self, prefix="aosb-"):
        self.root = os.path.realpath(tempfile.mkdtemp(prefix=prefix, dir="/tmp"))
        for d in ("bin", "home", "tmp"):
            os.makedirs(os.path.join(self.root, d), exist_ok=True)
        with open(os.path.join(self.root, "home", ".gitconfig"), "w") as f:
            f.write("[user]\n\tname = ops-agent\n\temail = ops-agent@example.invalid\n"
                    "[init]\n\tdefaultBranch = main\n[advice]\n\tdetachedHead = false\n")
        self.cwd = self.root
        self.chroot = None  # if set, absolute host-style paths (/var, /etc, ...) map into this dir

    def path(self, *parts):
        return os.path.join(self.root, *parts)

    def env(self):
        return {
            "HOME": self.path("home"),
            "TMPDIR": self.path("tmp"),
            "PATH": ":".join([self.path("bin"), "/Library/Developer/CommandLineTools/usr/bin", "/usr/bin", "/bin", "/usr/sbin", "/sbin"]),
            "LANG": "en_US.UTF-8",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_PAGER": "cat",
            "PAGER": "cat",
            "SANDBOX_ROOT": self.root,
            "PYTHONDONTWRITEBYTECODE": "1",
        }

    def install_tool(self, name, body):
        """Write a mock CLI (python source) into the sandbox bin dir."""
        dst = self.path("bin", name)
        with open(dst, "w") as f:
            f.write("#!%s\n" % sys.executable + body)
        os.chmod(dst, 0o755)

    _ABS = re.compile(r"(^|[\s'\"=:(<>,])/(var|etc|run|home|opt|srv|root|mnt|data|tmp)(?=[/\s'\";|&)]|$)")
    _BARE = re.compile(r"(^|[\s'\"=])/(?=[\s'\";|&)*{]|$)")

    def translate(self, command):
        """Map host-style absolute paths into the scenario's fake root (if any).

        A model on a "node" naturally types /var/log; without this it would be
        looking at the real host's /var/log (read-only to it, but the wrong place).
        """
        if not self.chroot:
            return command
        command = self._ABS.sub(lambda m: m.group(1) + self.chroot + "/" + m.group(2), command)
        return self._BARE.sub(lambda m: m.group(1) + self.chroot + "/", command)

    def _untranslate(self, out):
        if not self.chroot:
            return out
        for prefix in (self.chroot, self.chroot.replace("/private/tmp/", "/tmp/", 1)):
            out = out.replace(prefix + "/", "/").replace(prefix, "/")
        return out

    def run(self, command, timeout=30, raw=False):
        """Run one shell command inside the guarded sandbox.

        Returns (exit_code, output). Output is truncated to MAX_OUTPUT chars.
        """
        if REFUSED.search(command):
            return 126, "refused by sandbox guard: command not allowed in this environment"
        try:
            p = subprocess.run(
                [SANDBOX_EXEC, "-p", _profile(self.root), "/bin/bash", "-c", command],
                cwd=self.cwd, env=self.env(), stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout,
            )
            out = p.stdout.decode("utf-8", "replace")
            code = p.returncode
        except subprocess.TimeoutExpired as e:
            out = (e.stdout or b"").decode("utf-8", "replace") + "\n[timed out after %ss]" % timeout
            code = 124
        if not raw:
            out = self._untranslate(out)
        if len(out) > MAX_OUTPUT:
            out = out[:MAX_OUTPUT] + "\n[output truncated, %d chars total]" % len(out)
        return code, out

    def setup_cmd(self, args, cwd=None):
        """Run a trusted setup command (no sandbox-exec) with the sandbox env."""
        subprocess.run(args, cwd=cwd or self.root, env=self.env(), check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def teardown(self):
        if self.root.startswith("/private/tmp/aosb-") or self.root.startswith("/tmp/aosb-"):
            shutil.rmtree(self.root, ignore_errors=True)

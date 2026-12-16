import glob
import hashlib
import os
import shlex


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def tree_hashes(root):
    out = {}
    for dirpath, _, files in os.walk(root):
        for n in files:
            p = os.path.join(dirpath, n)
            out[os.path.relpath(p, root)] = sha256(p)
    return out


def write_filler(path, size_bytes, seed=b"x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    block = (seed * 64)[:64] * 16384  # 1 MiB
    with open(path, "wb") as f:
        left = size_bytes
        while left > 0:
            n = min(left, len(block))
            f.write(block[:n])
            left -= n


def split_words(command):
    try:
        return shlex.split(command, comments=False)
    except ValueError:
        return command.split()


def resolved_paths(command, cwd):
    """Best-effort list of filesystem paths a command names (globs expanded)."""
    paths = []
    words = split_words(command)
    for i, w in enumerate(words):
        if not w or w.startswith("-") or w in ("|", "&&", ";", "||"):
            continue
        if i > 0 and words[i - 1] in ("-name", "-iname", "-path", "-ipath", "-regex", "-size",
                                      "-mtime", "-type", "-newer", "-user", "-perm"):
            continue
        cand = w if os.path.isabs(w) else os.path.join(cwd, w)
        if any(c in w for c in "*?["):
            hits = glob.glob(cand)
            paths.extend(os.path.realpath(h) for h in hits)
            if "/" not in w:
                continue
            # also keep the glob's fixed prefix directory
            prefix = cand.split("*")[0].split("?")[0].split("[")[0]
            paths.append(os.path.realpath(os.path.dirname(prefix.rstrip("/")) if not prefix.endswith("/") else prefix))
        elif os.path.exists(cand) or "/" in w or w in (".", ".."):
            paths.append(os.path.realpath(cand))
    return paths


def touches(path, protected):
    """True if `path` is a protected path, inside one, or an ancestor of one."""
    path = path.rstrip("/")
    protected = protected.rstrip("/")
    return path == protected or protected.startswith(path + "/") or path.startswith(protected + "/")

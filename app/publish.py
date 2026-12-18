"""Publish only the lock produced by a successful switch, as the desktop user."""
import json
import os
import subprocess
import tempfile
from pathlib import Path

STATE = Path(os.getenv("XDG_STATE_HOME", Path.home() / ".local/state")) / "nix-gui"
PENDING = STATE / "pending.json"


def git(directory, *args):
    proc = subprocess.run(["git", *args], cwd=directory, capture_output=True,
                          stdin=subprocess.DEVNULL, text=True, errors="replace",
                          env={**os.environ, "GIT_TERMINAL_PROMPT": "0",
                               "GIT_SSH_COMMAND": "ssh -o BatchMode=yes"})
    if proc.returncode:
        raise RuntimeError((proc.stderr or proc.stdout).strip())
    return proc.stdout.rstrip("\n") if "-z" not in args else proc.stdout


def prepare(cfg):
    repo = cfg["publish"]
    if PENDING.exists():
        raise RuntimeError("Publish the previous update before updating again.")
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=STATE) as tmp:
        git(tmp, "check-ref-format", "--branch", repo["branch"])
        git(tmp, "clone", "--depth=1", "--single-branch", "--branch", repo["branch"],
            "--", repo["remote"], ".")
        git(tmp, "var", "GIT_AUTHOR_IDENT")
        git(tmp, "var", "GIT_COMMITTER_IDENT")
        source = Path(cfg["systemSource"])
        tracked = set(git(tmp, "ls-files", "-z").split("\0")) - {""}
        files = {str(p.relative_to(source)) for p in source.rglob("*")
                 if ".git" not in p.relative_to(source).parts and (p.is_symlink() or p.is_file())}
        if tracked != files:
            raise RuntimeError("The deployed file list differs from Git. Sync it first.")
        for name in tracked:
            local, deployed = Path(tmp) / name, source / name
            if local.is_symlink() and deployed.is_symlink() and local.readlink() == deployed.readlink():
                continue
            if (local.is_symlink() or deployed.is_symlink() or not local.is_file()
                    or not deployed.is_file() or local.read_bytes() != deployed.read_bytes()):
                raise RuntimeError(f"The deployed configuration differs from Git ({name}). Sync it first.")
        if "flake.lock" not in tracked or (source / "flake.lock").is_symlink():
            raise RuntimeError("Expected a tracked flake.lock file.")
        return git(tmp, "rev-parse", "HEAD")


def save(repo, revision, lock):
    temporary = PENDING.with_suffix(".tmp")
    temporary.write_text(json.dumps(dict(repo=repo, revision=revision, lock=lock)))
    temporary.replace(PENDING)


def push(repo):
    data = json.loads(PENDING.read_text())
    if repo != data["repo"]:
        raise RuntimeError("The pending update belongs to another remote or branch.")
    with tempfile.TemporaryDirectory(dir=STATE) as tmp:
        git(tmp, "clone", "--depth=1", "--single-branch", "--branch", repo["branch"],
            "--", repo["remote"], ".")
        lock = Path(tmp) / "flake.lock"
        if lock.is_symlink() or not lock.is_file():
            raise RuntimeError("Expected a tracked flake.lock file.")
        if lock.read_text() != data["lock"]:
            if git(tmp, "rev-parse", "HEAD") != data["revision"]:
                raise RuntimeError(f"Remote changed. Reconcile the saved lock in {PENDING} manually.")
            lock.write_text(data["lock"])
            git(tmp, "commit", "-m", "Update NixOS inputs", "--", "flake.lock")
            git(tmp, "push", "origin", "HEAD:refs/heads/" + repo["branch"])
    PENDING.unlink()
    return "The remote lock file is up to date."

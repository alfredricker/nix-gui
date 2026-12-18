import base64
import json
import os
import re
import subprocess
from pathlib import Path

import publish

HOME = Path.home()
PROFILE = HOME / ".local/state/nix/profiles/nix-gui"
SETTINGS = Path(os.getenv("XDG_CONFIG_HOME", HOME / ".config")) / "nix-gui/settings.json"
POWER = {
    "suspend": ("Sleep", "media-playback-pause-symbolic", "Pause this session until you wake your computer."),
    "reboot": ("Restart", "system-reboot-symbolic", "Save your work first. All apps will close."),
    "poweroff": ("Shut Down", "system-shutdown-symbolic", "Save your work first. Your computer will turn off."),
}


def settings():
    cfg = dict(displayName=os.getenv("USER", ""), accent="#793562",
               channel="github:NixOS/nixpkgs/nixos-26.11",
               favorites=["vlc", "krita", "blender", "obs-studio", "inkscape", "libreoffice-fresh"],
               powerActions=list(POWER), systemHelper=None)
    if SETTINGS.exists():
        cfg.update(json.loads(SETTINGS.read_text()))
    return cfg


def command(cfg, action, value=""):
    if action in POWER and action in cfg["powerActions"]:
        return ["systemctl", action]
    if action in ("rebuild", "update") and cfg["systemHelper"]:
        return ["/run/wrappers/bin/pkexec", cfg["systemHelper"], action]
    if action == "search":
        if len(value.strip()) < 2:
            raise ValueError("Enter at least two characters.")
        return ["nix", "search", "--json", cfg["channel"], "--",
                re.sub(r'([.^$*+?{}\[\]\\|()])', r'\\\1', value.strip())]
    base = ["nix", "profile", action, "--profile", str(PROFILE)]
    if action == "upgrade":
        return base + ["--refresh", "--all"]
    if action in ("add", "remove") and re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.+-]*", value):
        return base + ([cfg["channel"] + "#" + value] if action == "add" else [value])
    raise ValueError("This action or package is unavailable.")


def installed():
    manifest = PROFILE / "manifest.json"
    if not manifest.exists():
        return {}
    elements = json.loads(manifest.read_text())["elements"]
    return {entry.get("attrPath", "").split(".", 2)[-1] or name: name
            for name, entry in elements.items()}


def results(data, query):
    items = {}
    for path, details in json.loads(data).items():
        name = path.split(".", 2)[-1]
        if re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.+-]*", name):
            items[name] = details.get("description") or details.get("version", "")
    q = query.strip().lower()
    return sorted(items.items(), key=lambda pair: (
        pair[0].lower() != q, not pair[0].lower().startswith(q), len(pair[0]), pair[0]))


def execute(cfg, action, value):
    repo = cfg.get("publish")
    if repo and action == "push":
        return publish.push(repo)
    args = command(cfg, action, value)
    if action == "update" and repo:
        revision = publish.prepare(cfg)
    if action == "add":
        PROFILE.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(args, capture_output=True, text=True, errors="replace",
                          stdin=subprocess.DEVNULL)
    if proc.returncode:
        raise RuntimeError((proc.stderr or proc.stdout or "Operation cancelled.").strip()[-4000:])
    if action == "search":
        return results(proc.stdout, value)
    if action in ("rebuild", "update"):
        if action == "update" and repo:
            try:
                lock = base64.b64decode(proc.stdout.rsplit("NIX_GUI_LOCK=", 1)[1].strip(), validate=True).decode()
                json.loads(lock)
                publish.save(repo, revision, lock)
                return publish.push(repo)
            except Exception as err:
                raise RuntimeError(f"System updated, but publishing failed. {err}") from err
        return "System configuration applied."
    return (proc.stdout + proc.stderr).strip()[-4000:]

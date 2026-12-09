#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow>=10.1", "resvg-py>=0.5"]
# ///
"""Runs fetch_illustrations.py of BashCut's Online Resources plugin (bashcut.resources), the one copy the app's Online resources
sheet uses too: same flags (`--help`), same output. Imported (`import fetch_illustrations`), it is that module.

Only a copy BashCut itself would run is used (its plugin trust rule): a copy in a project's `.bashcut/plugins` runs
only when the user trusted that installation in BashCut, turned it on, and its files still match what was trusted.
A project folder, or any folder above the working directory, can never supply code on its own."""
import hashlib
import importlib.util
import json
import os
import runpy
import stat
import sys
from pathlib import Path

# The block below is the same in every fetch_*.py wrapper (tests/test_fetch_wrappers.py checks it).
# --- plugin lookup ---
PLUGIN = "bashcut.resources"
SUPPORT = Path.home() / "Library/Application Support/BashCut"


def canonical(path):
    """Foundation's resolvingSymlinksInPath, which BashCut keys installations by: the real path, without a leading
    /private when the path without it exists."""
    real = os.path.realpath(path)
    if real.startswith("/private/") and os.path.exists(real[len("/private"):]):
        real = real[len("/private"):]
    return real


def tree_digest(root):
    """BashCut's PluginTree.digest: SHA-256 over every entry's relative path and mode, with each file's SHA-256 and
    each link's target. A link that leaves the folder or a special file makes the copy unusable."""
    lines = []

    def visit(relative):
        path = os.path.join(root, relative) if relative else root
        info = os.lstat(path)
        if stat.S_ISLNK(info.st_mode):
            target = canonical(path)
            if not target.startswith(root + "/") or not os.path.exists(target):
                raise ValueError(f"link leaves the plugin folder: {relative}")
            lines.append(f"{relative}\0link\0{os.readlink(path)}")
        elif stat.S_ISREG(info.st_mode):
            lines.append(f"{relative}\0{info.st_mode}\0{hashlib.sha256(Path(path).read_bytes()).hexdigest()}")
        elif stat.S_ISDIR(info.st_mode):
            lines.append(f"{relative}\0directory\0{info.st_mode}")
            for name in sorted(os.listdir(path)):
                if name != ".DS_Store":
                    visit(f"{relative}/{name}" if relative else name)
        else:
            raise ValueError(f"unsupported file in plugin: {relative}")

    visit("")
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def trusted(root):
    """Whether BashCut would run this copy. Grants in plugin-trust.json are keyed by plugin ID and the SHA-256 of
    the installation's canonical path. The user plugins folder is trusted as it is (Trust plugins automatically,
    BashCut's default) unless turned off; any other copy needs a grant that is on and pins these exact files."""
    try:
        grants = json.loads((SUPPORT / "plugin-trust.json").read_text()).get("grants", {})
    except (OSError, ValueError, AttributeError):
        grants = {}
    path = canonical(root)
    grant = grants.get(PLUGIN + "@" + hashlib.sha256(path.encode()).hexdigest())
    if isinstance(grant, dict) and grant.get("enabled") is False:
        return False
    if path.startswith(canonical(SUPPORT / "Plugins") + "/"):
        return True
    pinned = ((grant or {}).get("fingerprint") or {}).get("treeSHA256") if isinstance(grant, dict) else None
    try:
        return bool(pinned) and tree_digest(path) == pinned
    except (OSError, ValueError):
        return False


def plugin_script(name):
    """BASHCUT_RESOURCES_DIR (set by the user), a trusted copy in a project's .bashcut/plugins (the working folder or
    one above it), then the user's plugins folder."""
    here = Path.cwd()
    explicit = os.environ.get("BASHCUT_RESOURCES_DIR")
    if explicit and (Path(explicit) / "scripts" / name).is_file():
        return Path(explicit) / "scripts" / name
    roots = [*(p / ".bashcut/plugins" / PLUGIN for p in (here, *here.parents)), SUPPORT / "Plugins" / PLUGIN]
    for root in roots:
        if not (root / "scripts" / name).is_file():
            continue
        if trusted(root):
            return Path(canonical(root)) / "scripts" / name
        print(f"{name}: skipped {root}: BashCut does not trust this copy (Plugins › Online Resources › Trust)",
              file=sys.stderr)
    sys.exit(json.dumps({"error": f"{name} needs the Online Resources plugin, installed and trusted in BashCut: "
                                  f"bashcut plugins install {PLUGIN}"}))
# --- end plugin lookup ---


# Bytecode written into the plugin folder would change it, and BashCut would ask to trust the plugin again.
sys.dont_write_bytecode = True
SCRIPT = plugin_script("fetch_illustrations.py")
sys.path.insert(0, str(SCRIPT.parent))
if __name__ == "__main__":
    runpy.run_path(str(SCRIPT), run_name="__main__")
else:
    _spec = importlib.util.spec_from_file_location(__name__, SCRIPT)
    _module = importlib.util.module_from_spec(_spec)
    sys.modules[__name__] = _module
    _spec.loader.exec_module(_module)

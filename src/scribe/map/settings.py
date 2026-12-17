"""The map's part of scribe's config: a `map:` block, every key optional.

    map:
      store: null                      # default: map.json in scribe's cache folder
      "resolution": 1.0,               // Louvain resolution for communities
      "broadcaster": {"auto": true, "sd": 3.0, "floor": 20, "ratio": 10},
      "broadcasters": [],              // globs: always treat these units as broadcasters
      "not_broadcasters": [],          // globs: never, even when the automatic rule fires
      "ignore": [],                    // globs: folders or files that are neither units nor edge ends
      "tool_dirs": [],                 // folders whose scripts are all tools (such as ~/bin), roots or not
      "resources": [],                 // globs: units that are data (corpora, archives), whatever the judge says
      "resources_from": [],            // scribe registries whose entries' `paths` name corpus folders (corpus)
      "same_line": {"emit": false, "min_margin": 2},   // sibling dated studies judged one effort: sameLineAs edges
      "capture_runs": true,            // record script runs from Claude Code transcripts (metadata only)
      "runs_store": null               // default: runs.jsonl in scribe's cache folder
    }

A broadcaster is a unit that cites nearly everything and is cited by almost nothing (an eval folder whose test
cases point all over, an index note). The automatic rule finds them from link counts alone, so nothing is
named in code; the two lists override it. sieve's own outputs need no entry: they are never indexed, so never graphed.
"""
import fnmatch, os

from sieve import core

DEFAULTS = {
    "store": None,
    "resolution": 1.0,
    "broadcaster": {"auto": True, "sd": 3.0, "floor": 20, "ratio": 10},
    "broadcasters": [],
    "not_broadcasters": [],
    "ignore": [],
    "tool_dirs": [],
    "resources": [],
    "resources_from": [],
    "claims": None,
    "same_line": {"emit": False, "min_margin": 2},
    "capture_runs": True,
    "runs_store": None,
}


_USER, _CACHE, _CFG = {}, None, None


def configure(user, cache_dir, cfg=None):
    """Called by scribe before any map command: its `map:` block, its cache folder (where the graph and runs live)
    and, for `resources_from`, the scribe config whose registries to read."""
    global _USER, _CACHE, _CFG
    _USER, _CACHE, _CFG = dict(user or {}), str(cache_dir) if cache_dir else None, cfg


def resource_paths(st):
    """Local folders named in the `paths` of the registries listed in map.resources_from (remote ones dropped).
    A registry that can't be read is reported and skipped: the build goes on without its corpora."""
    out = []
    if not st.get("resources_from") or _CFG is None:
        return out
    from .. import registry as RG
    for name in st["resources_from"]:
        try:
            rows = RG.entries(_CFG, name)
        except RG.RegistryError as e:
            print(f"map: resources_from {name!r} skipped: {e}")
            continue
        for e in rows:
            for p in e.get("paths") or [] if isinstance(e, dict) else []:
                if isinstance(p, str) and not p.startswith("remote:"):
                    out.append((os.path.normpath(os.path.expanduser(p)), f"{name}:{e.get('id')}"))
    return out


def get():
    user = _USER
    out = {**DEFAULTS, **user}
    if _CACHE:
        out["store"] = out["store"] or os.path.join(_CACHE, "map.json")
        out["runs_store"] = out["runs_store"] or os.path.join(_CACHE, "runs.jsonl")
    out["broadcaster"] = {**DEFAULTS["broadcaster"], **(user.get("broadcaster") or {})}
    out["same_line"] = {**DEFAULTS["same_line"], **(user.get("same_line") or {})}
    for k in ("broadcasters", "not_broadcasters", "ignore", "resources"):
        out[k] = [os.path.normpath(os.path.expanduser(g)) for g in out[k]]
    return out


class Globs:
    """Does a path, or any folder above it, match one of these globs? Cached per folder."""

    def __init__(self, globs):
        self.globs = list(globs)
        self.cache = {}

    def __bool__(self):
        return bool(self.globs)

    def __call__(self, path):
        if not self.globs:
            return False
        p = os.path.normpath(path)
        if any(fnmatch.fnmatch(p, g) for g in self.globs):
            return True
        d = os.path.dirname(p)
        if d not in self.cache:
            self.cache[d] = d != p and d != os.path.dirname(d) and self(d)
        return self.cache[d]

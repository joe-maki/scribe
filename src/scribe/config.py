"""Config: the whole vocabulary lives here, none in the engine.

A config file is YAML. It may name profiles to build on with `extends:` (a built-in profile name such as
`research`, or a path). Profiles merge first, in order, then the file itself. Mappings merge key by key, so a
user config can add one rule, switch one off (`enabled: false`) or change one field; lists and scalars replace.
Kinds, rules, trackers and views are all mappings keyed by id for that reason.

Where the config comes from, first match wins: `--config`, `$SCRIBE_CONFIG`, a `scribe.yaml` in the working
folder or any folder above it, `~/.config/scribe/config.yaml`.
"""
import copy
import os
from pathlib import Path

import yaml

from .kinds import KindSpec

PROFILE_DIR = Path(__file__).resolve().parent / "profiles"
USER_CONFIG = Path("~/.config/scribe/config.yaml").expanduser()

DEFAULTS = {
    "storage": {"records": "records", "pages": "pages", "review": "review", "cache": "~/.cache/scribe"},
    "common_fields": {},
    "kinds": {},
    "rules": {},
    "checks": {},          # severity overrides for built-in checks, e.g. {field-unknown: info}; "off" disables
    "trackers": {},
    "views": {},
    "interpretation": {},  # which fields hold interpretive text, and the certainty scale (units.py)
    "review": {},          # review packets and the verdict log (review.py)
    "tombstone": {"field": "status", "value": "removed"},
    "page_mark": {"scribe": "page"},
}


class ConfigError(Exception):
    pass


def merge(base, over):
    """Deep-merge mappings; anything else in `over` replaces."""
    if isinstance(base, dict) and isinstance(over, dict):
        out = dict(base)
        for k, v in over.items():
            out[k] = merge(base[k], v) if k in base else copy.deepcopy(v)
        return out
    return copy.deepcopy(over)


def _read(path):
    try:
        data = yaml.safe_load(Path(path).read_text()) or {}
    except yaml.YAMLError as e:
        raise ConfigError(f"{path}: not valid YAML: {e}")
    if not isinstance(data, dict):
        raise ConfigError(f"{path}: the top level must be a mapping")
    return data


def _profile_path(name, rel_to):
    if name.endswith((".yaml", ".yml")) or "/" in name:
        p = Path(os.path.expanduser(name))
        return p if p.is_absolute() else (rel_to / p)
    p = PROFILE_DIR / f"{name}.yaml"
    if not p.exists():
        known = ", ".join(sorted(x.stem for x in PROFILE_DIR.glob("*.yaml")))
        raise ConfigError(f"unknown profile '{name}' (built in: {known})")
    return p


def _load_raw(path, seen=()):
    path = Path(path).resolve()
    if path in seen:
        raise ConfigError(f"profile cycle at {path}")
    data = _read(path)
    ext = data.pop("extends", None) or []
    if isinstance(ext, str):
        ext = [ext]
    merged = {}
    for name in ext:
        merged = merge(merged, _load_raw(_profile_path(name, path.parent), seen + (path,)))
    return merge(merged, data)


def find_config(explicit=None, cwd=None):
    if explicit:
        return Path(explicit).expanduser()
    if os.environ.get("SCRIBE_CONFIG"):
        return Path(os.environ["SCRIBE_CONFIG"]).expanduser()
    here = Path(cwd or os.getcwd()).resolve()
    for d in (here, *here.parents):
        if (d / "scribe.yaml").exists():
            return d / "scribe.yaml"
    if USER_CONFIG.exists():
        return USER_CONFIG
    return None


def _path(value, base):
    p = Path(os.path.expanduser(str(value)))
    return (p if p.is_absolute() else base / p).resolve()


class Config:
    """The resolved config: kinds as KindSpec objects, storage as absolute paths, everything else as data."""

    def __init__(self, data, source=None):
        self.source = Path(source).resolve() if source else None
        self.base = self.source.parent if self.source else Path.cwd()
        self.data = merge(DEFAULTS, data)
        d = self.data
        st = d["storage"]
        if "base" in st:
            self.base = _path(st["base"], self.base)
        self.storage = {k: _path(v, self.base) for k, v in st.items() if k != "base"}
        self.common_fields = d["common_fields"] or {}
        self.kinds = {}
        prefixes = {}
        for kid, spec in (d["kinds"] or {}).items():
            if spec is None or spec.get("enabled", True) is False:
                continue
            k = KindSpec.from_config(kid, spec, self.common_fields)
            if k.id_prefix in prefixes:
                raise ConfigError(f"kinds '{prefixes[k.id_prefix]}' and '{kid}' share id_prefix '{k.id_prefix}'")
            prefixes[k.id_prefix] = kid
            self.kinds[kid] = k
        for k in self.kinds.values():
            for f in k.fields.values():
                for target in f.kinds or ():
                    if target not in self.kinds and target not in (d.get("registries") or {}):
                        raise ConfigError(f"kind '{k.id}' field '{f.name}' points at unknown kind or registry '{target}'")
        self.rules = {rid: r for rid, r in (d["rules"] or {}).items() if r and r.get("enabled", True) is not False}
        self.checks = d["checks"] or {}
        self.trackers = {tid: t for tid, t in (d["trackers"] or {}).items() if t and t.get("enabled", True) is not False}
        self.views = {vid: v for vid, v in (d["views"] or {}).items() if v and v.get("enabled", True) is not False}
        self.tombstone = d["tombstone"]
        self.page_mark = d["page_mark"]

    def kind_for_id(self, rid):
        pre = str(rid).rsplit("-", 1)[0]
        for k in self.kinds.values():
            if k.id_prefix == pre:
                return k
        return None

    def path(self, value):
        """A path from config (tracker roots and the like): ~ expanded, relative to the config's base."""
        return _path(value, self.base)


def load(explicit=None, cwd=None):
    src = find_config(explicit, cwd)
    if src is None:
        raise ConfigError("no config found: pass --config, set SCRIBE_CONFIG, add a scribe.yaml, "
                          "or run `scribe init`")
    if not Path(src).exists():
        raise ConfigError(f"{src}: no such config file")
    return Config(_load_raw(src), src)


def load_data(data, source=None):
    """Build a Config from a mapping (tests, and profiles checked on their own). `extends` is honoured."""
    data = dict(data)
    ext = data.pop("extends", None) or []
    if isinstance(ext, str):
        ext = [ext]
    merged = {}
    for name in ext:
        merged = merge(merged, _load_raw(_profile_path(name, Path.cwd())))
    return Config(merge(merged, data), source)

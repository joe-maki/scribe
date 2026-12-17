"""Registries: lists kept elsewhere (detectors, corpora, tools) read in place as read-only records, never copied.

A registry's entries come in as records with the id `NAME:ENTRY` (e.g. `corpus:drafts`), so a record can point at one in a
ref field, `check` reports a pointer to an entry that doesn't exist, and the graph flags what rests on an entry when the
registry changes it (its fields are hashed like any record's). Scribe never writes to a registry.

    registries:
      corpus:                                   # the namespace, and the entries' kind
        doc: one sheet per corpus
        frontmatter: ~/notes/corpora/sheets/*.md    # each file's YAML front matter is an entry
        id: id                                  # the field holding the entry's id (default: id)
        headline: "{name}"
        fields: [name, role, status]            # what to keep (default: every scalar or list field)
      detector:
        command: [python3, -c, "import json, render; print(json.dumps(render.entries()))"]
        cwd: ~/notes/detectors                  # a command prints a JSON list of mappings: the registry's own loader
        depends_on: [inventory/*.yaml, patches.yaml]   # re-run only when one of these changed (relative to cwd)
        path: ~/notes/detectors/REGISTRY.md     # where a reader goes for the entry (default: the source file)
        id: id
      tool:
        file: ~/notes/tools.yaml                # a YAML or JSON list of mappings (or {id: mapping})

The command's output is cached under `storage.cache`, keyed by the `depends_on` files' modification times.
"""
import glob
import hashlib
import json
import os
import subprocess
from pathlib import Path

import yaml

from .blocks import Record

RESERVED = {"doc", "data"}           # graph node prefixes for documents and data files


class RegistryError(Exception):
    pass


def specs(cfg):
    out = (cfg.data.get("registries") or {}) if hasattr(cfg, "data") else {}
    for name, spec in out.items():
        if name in RESERVED or not str(name).replace("-", "").replace("_", "").isalnum() or not str(name).islower():
            raise RegistryError(f"registry '{name}': a name is lower-case letters, digits, - or _, and not {sorted(RESERVED)}")
        if sum(1 for k in ("frontmatter", "command", "file") if spec.get(k)) != 1:
            raise RegistryError(f"registry '{name}': give exactly one of `frontmatter`, `command`, `file`")
    return out


def _front(path):
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return None
    if not text.startswith("---"):
        return None
    end = text.find("\n---", 3)
    if end < 0:
        return None
    try:
        d = yaml.safe_load(text[3:end])
    except yaml.YAMLError:
        d = None
    if isinstance(d, dict):
        return d
    # not YAML (an unquoted ": " inside a value): read it line by line, `key: value`, as such sheets are written
    out = {}
    for ln in text[3:end].splitlines():
        k, sep, v = ln.partition(":")
        if sep and k.strip() and not k.startswith((" ", "\t", "-")):
            out[k.strip()] = v.strip()
    return out or None


def _as_list(data):
    if isinstance(data, dict):
        return [dict(v, id=v.get("id", k)) if isinstance(v, dict) else {"id": k, "value": v} for k, v in data.items()]
    return [d for d in data or [] if isinstance(d, dict)]


def _cached_command(cfg, name, spec):
    cwd = os.path.expanduser(str(spec.get("cwd") or "."))
    ins = []
    for g in spec.get("depends_on") or []:
        ins += sorted(glob.glob(os.path.join(cwd, os.path.expanduser(g))))
    stamp = hashlib.sha256(json.dumps([spec["command"], [(p, os.path.getmtime(p)) for p in ins]]).encode()).hexdigest()[:16]
    cache = Path(cfg.storage.get("cache") or Path.home() / ".cache/scribe") / "registries"
    f = cache / f"{name}-{stamp}.json"
    if ins and f.exists():
        return json.loads(f.read_text())
    try:
        res = subprocess.run(spec["command"], cwd=cwd, capture_output=True, text=True, timeout=int(spec.get("timeout", 60)))
    except (OSError, subprocess.TimeoutExpired) as e:
        raise RegistryError(f"registry '{name}': command failed: {e}")
    if res.returncode != 0:
        raise RegistryError(f"registry '{name}': command exited {res.returncode}: {res.stderr.strip()[-300:]}")
    try:
        data = json.loads(res.stdout)
    except ValueError as e:
        raise RegistryError(f"registry '{name}': command output is not JSON: {e}")
    if ins:
        cache.mkdir(parents=True, exist_ok=True)
        for old in cache.glob(f"{name}-*.json"):
            old.unlink()
        f.write_text(json.dumps(data, default=str))
    return data


def _keep(entry, fields):
    if fields:
        return {k: entry[k] for k in fields if k in entry}
    return {k: v for k, v in entry.items() if not str(k).startswith("_")
            and (isinstance(v, (str, int, float, bool)) or (isinstance(v, list) and all(isinstance(x, (str, int, float)) for x in v)))}


def _headline(tpl, fields, fallback):
    if not tpl:
        return fallback
    try:
        return str(tpl).format_map({k: ("" if v is None else v) for k, v in fields.items()}) or fallback
    except (KeyError, ValueError, IndexError):
        return fallback


def _rows(cfg, name, spec):
    """[(entry, source path)]: one registry's raw entries, every field kept."""
    rows = []
    if spec.get("frontmatter"):
        for p in sorted(glob.glob(os.path.expanduser(spec["frontmatter"]))):
            fm = _front(p)
            if fm is not None:
                rows.append((fm, p))
    elif spec.get("file"):
        p = os.path.expanduser(spec["file"])
        try:
            text = Path(p).read_text(encoding="utf-8")
            data = json.loads(text) if p.endswith(".json") else yaml.safe_load(text)
        except (OSError, ValueError, yaml.YAMLError) as e:
            raise RegistryError(f"registry '{name}': can't read {p}: {e}")
        rows = [(e, p) for e in _as_list(data)]
    else:
        rows = [(e, spec.get("path") or "") for e in _as_list(_cached_command(cfg, name, spec))]
    return rows


def entries(cfg, name):
    """One registry's raw entries (dicts, every field, not only the record fields): for readers such as the map,
    which takes corpus folders from the corpus registry's `paths`. An unknown name gives []."""
    spec = specs(cfg).get(name)
    return [e for e, _ in _rows(cfg, name, spec)] if spec else []


def load(cfg):
    """{`name:id`: Record} for every registry entry. A registry that can't be read raises RegistryError."""
    out = {}
    for name, spec in specs(cfg).items():
        idf = spec.get("id") or "id"
        rows = _rows(cfg, name, spec)
        for entry, src in rows:
            eid = entry.get(idf)
            if eid in (None, ""):
                continue
            rid = f"{name}:{eid}"
            fields = _keep(entry, spec.get("fields"))
            out[rid] = Record(id=rid, kind=name, headline=_headline(spec.get("headline"), entry, str(eid)), fields=fields,
                              cites=[], body="", path=os.path.expanduser(str(spec.get("path") or src)), line=0)
    return out

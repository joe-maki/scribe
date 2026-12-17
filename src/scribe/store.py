"""The record store: every block in every markdown file under `storage.records`. Nothing is cached; files win."""
from pathlib import Path

from . import blocks


class Store:
    def __init__(self, cfg):
        self.cfg = cfg
        self.records = []
        self.by_id = {}
        self.duplicates = []     # (later record, first record)
        self.orphans = []        # (path, line, reason)
        self.files = []
        self.external = {}       # registry entries (registry.py): read-only, in by_id but not in records
        self.registry_errors = []

    def load(self, texts=None):
        """Read every records file; `texts` ({path: text}) stands in for files on disk (the gate's candidate)."""
        root = self.cfg.storage["records"]
        over = {Path(k).resolve(): (Path(k), v) for k, v in (texts or {}).items()}
        paths = sorted(root.rglob("*.md")) if root.exists() else []
        seen = {p.resolve() for p in paths}
        paths += sorted(k for r, (k, _) in over.items() if r not in seen)     # new files the candidate adds
        for p in paths:
            text = over.get(p.resolve(), (None, None))[1]
            parsed = blocks.parse(text if text is not None else p.read_text(encoding="utf-8"), str(p))
            self.files.append(p)
            self.orphans += [(str(p), ln, why) for ln, why in parsed.orphans]
            for r in parsed.records:
                kind = self.cfg.kinds.get(r.kind)
                if not r.headline and kind and not r.error:
                    r.headline = kind.headline_for(r.fields)
                self.records.append(r)
                if r.id in self.by_id:
                    self.duplicates.append((r, self.by_id[r.id]))
                else:
                    self.by_id[r.id] = r
        from . import registry
        try:
            self.external = registry.load(self.cfg)
        except registry.RegistryError as e:
            self.registry_errors.append(str(e))
        for rid, r in self.external.items():
            self.by_id.setdefault(rid, r)
        return self

    def is_tombstone(self, rec):
        t = self.cfg.tombstone or {}
        return bool(t.get("field")) and rec.fields.get(t["field"]) == t.get("value")

    def of_kind(self, kind):
        return [r for r in self.records if r.kind == kind]

    def next_id(self, kind_spec):
        """The next id for a kind: one past the highest number its prefix has used, tombstones included."""
        pre = kind_spec.id_prefix + "-"
        nums = [int(r.id[len(pre):]) for r in self.records if r.id.startswith(pre) and r.id[len(pre):].isdigit()]
        return f"{kind_spec.id_prefix}-{(max(nums) + 1 if nums else 1):03d}"

    def default_file(self, kind_spec):
        return Path(self.cfg.storage["records"]) / f"{kind_spec.id}.md"

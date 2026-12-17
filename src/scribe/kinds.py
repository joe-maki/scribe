"""Kind descriptors: one record shape each, declared in config.

A kind is `id_prefix`, `fields`, `cite` (required | optional | none), an optional `headline` template
(`str.format` over the fields; a missing field renders empty) and an optional `doc`. Each field is
`{type, required, values, kinds, doc}`. Field types:

    string   one line of text            text    any text
    int      whole number                number  int or float
    bool     true / false                date    YYYY-MM-DD (a YAML date or a string)
    enum     one of `values`             list    a list of anything
    ref      an id of a record of one of `kinds` (any kind when `kinds` is absent)
    refs     a list of such ids
    map      a mapping                   any     anything
    steps    a list of mappings, each with a `ref` (an id, as for ref) plus any other keys
    claims   a list of sentences, each `{say: text, refs: [ids]}`: interpretive text that names the records it rests on
    group    a mapping of declared sub-fields (`fields:`, each typed like a field): a structured value whose parts are
             checked, compared and shown one by one, where one line of prose would mix several things

A list may give `values`: then every item must be one of them (a multi-choice field).

An enum may give `labels: {value: wording}`: pages print the wording, so a level is always said the same way.

Fields shared by every kind go under `common_fields`; a kind's own field of the same name wins.
"""
import datetime as dt
import re
import string
from dataclasses import dataclass, field

TYPES = {"string", "text", "int", "number", "bool", "date", "enum", "list", "ref", "refs", "map", "any", "steps",
         "claims", "group"}
CLAIM_KEYS = {"say", "refs"}
FIELD_KEYS = ("type", "required", "values", "kinds", "doc", "labels", "fields")
CITE_MODES = {"required", "optional", "none"}
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
PREFIX_RE = re.compile(r"^[A-Z][A-Z0-9]{0,7}$")


@dataclass
class FieldSpec:
    name: str
    type: str = "string"
    required: bool = False
    values: tuple = ()
    kinds: tuple = ()
    doc: str = ""
    labels: dict = field(default_factory=dict)
    sub: dict = field(default_factory=dict)        # a group's sub-fields, name → FieldSpec

    @classmethod
    def from_config(cls, kind_id, name, spec):
        from .config import ConfigError
        if isinstance(spec, str):
            spec = {"type": spec}
        spec = spec or {}
        odd_keys = [k for k in spec if k not in FIELD_KEYS]
        if odd_keys:
            raise ConfigError(f"kind '{kind_id}' field '{name}': unknown key(s) {odd_keys} (known: {', '.join(FIELD_KEYS)})"
                              f"; a `doc` with a comma inside {{…}} must be quoted")
        t = spec.get("type", "string")
        if t not in TYPES:
            raise ConfigError(f"kind '{kind_id}' field '{name}': unknown type '{t}' (one of {sorted(TYPES)})")
        values = tuple(spec.get("values") or ())
        if t == "enum" and not values:
            raise ConfigError(f"kind '{kind_id}' field '{name}': an enum needs `values`")
        if values and t not in ("enum", "list"):
            raise ConfigError(f"kind '{kind_id}' field '{name}': `values` is for enum and list fields")
        sub = {}
        if t == "group":
            raw = spec.get("fields") or {}
            if not isinstance(raw, dict) or not raw:
                raise ConfigError(f"kind '{kind_id}' field '{name}': a group needs `fields`")
            for sn, ss in raw.items():
                fs = cls.from_config(kind_id, f"{name}.{sn}", ss)
                if fs.type in ("group", "steps", "claims"):
                    raise ConfigError(f"kind '{kind_id}' field '{name}.{sn}': a group's parts are plain fields")
                fs.name = sn
                sub[sn] = fs
        odd = [v for v in values if v is None or isinstance(v, bool)]
        if odd:
            raise ConfigError(f"kind '{kind_id}' field '{name}': YAML read {odd} as true/false/null "
                              f"(yes, no, on, off, null, ~); quote those values or pick other words")
        kinds = spec.get("kinds") or ()
        if isinstance(kinds, str):
            kinds = (kinds,)
        labels = spec.get("labels") or {}
        if labels and (t != "enum" or not isinstance(labels, dict) or set(labels) - set(values)):
            raise ConfigError(f"kind '{kind_id}' field '{name}': `labels` maps an enum's values to wording")
        return cls(name, t, bool(spec.get("required", False)), values, tuple(kinds), spec.get("doc", ""),
                   {k: str(v) for k, v in labels.items()}, sub)

    def check(self, value, id_re):
        """None when `value` fits the type, else a short reason."""
        t = self.type
        if value is None:
            return None
        scalar = (str, int, float, dt.date)     # YAML reads 2026-12-14 as a date: still fine as text
        if t == "string":
            if not isinstance(value, scalar):
                return "must be a single value, not a list or mapping"
            return None if "\n" not in str(value) else "must be one line"
        if t == "text":
            return None if isinstance(value, scalar) else "must be text"
        if t == "int":
            return None if isinstance(value, int) and not isinstance(value, bool) else "must be a whole number"
        if t == "number":
            return None if isinstance(value, (int, float)) and not isinstance(value, bool) else "must be a number"
        if t == "bool":
            return None if isinstance(value, bool) else "must be true or false"
        if t == "date":
            if isinstance(value, (dt.date, dt.datetime)) or (isinstance(value, str) and DATE_RE.match(value)):
                return None
            return "must be a date YYYY-MM-DD"
        if t == "enum":
            return None if value in self.values else f"must be one of {', '.join(map(str, self.values))}"
        if t == "list":
            if not isinstance(value, list):
                return "must be a list"
            bad = [v for v in value if self.values and v not in self.values]
            return None if not bad else f"{', '.join(map(str, bad))}: each item must be one of {', '.join(map(str, self.values))}"
        if t == "group":
            if not isinstance(value, dict):
                return "must be a mapping of " + ", ".join(self.sub)
            extra = [k for k in value if k not in self.sub]
            if extra:
                return f"unknown part(s) {', '.join(map(str, extra))} (parts: {', '.join(self.sub)})"
            for sn, fs in self.sub.items():
                if fs.required and value.get(sn) in (None, "", []):
                    return f"`{sn}` is required"
                why = fs.check(value.get(sn), id_re)
                if why:
                    return f"`{sn}` {why}"
            return None
        if t == "map":
            return None if isinstance(value, dict) else "must be a mapping"
        if t == "ref":
            return None if isinstance(value, str) and id_re.match(value) else "must be a record id (or registry:entry)"
        if t == "refs":
            if not isinstance(value, list) or not all(isinstance(v, str) and id_re.match(v) for v in value):
                return "must be a list of record ids"
            return None
        if t == "steps":
            if not isinstance(value, list) or not all(isinstance(s, dict) and isinstance(s.get("ref"), str)
                                                      for s in value):
                return "must be a list of mappings, each with a `ref`"
            return None
        if t == "claims":
            if not isinstance(value, list):
                return "must be a list of {say, refs}"
            for i, c in enumerate(value, 1):
                if not isinstance(c, dict) or not isinstance(c.get("say"), str) or not c["say"].strip():
                    return f"item {i} needs `say` (the sentence)"
                extra = set(c) - CLAIM_KEYS
                if extra:
                    return f"item {i} has unknown keys {sorted(extra)} (only say, refs)"
                r = c.get("refs")
                if r is not None and (not isinstance(r, list) or not all(isinstance(x, str) and id_re.match(x) for x in r)):
                    return f"item {i}: `refs` must be a list of record ids"
            return None
        return None

    def label(self, value):
        """The wording a page prints for an enum value (the value itself when no label is set)."""
        return self.labels.get(value, value) if isinstance(value, str) else value

    def refs_in(self, value):
        """The ids this field's value points at."""
        if value is None:
            return []
        if self.type == "ref":
            return [value] if isinstance(value, str) else []
        if self.type == "refs":
            return [v for v in value if isinstance(v, str)] if isinstance(value, list) else []
        if self.type == "steps":
            return [s["ref"] for s in value if isinstance(s, dict) and isinstance(s.get("ref"), str)] \
                if isinstance(value, list) else []
        if self.type == "group":
            out = []
            for sn, fs in self.sub.items():
                out += [x for x in fs.refs_in((value or {}).get(sn) if isinstance(value, dict) else None) if x not in out]
            return out
        if self.type == "claims":
            out = []
            for c in value if isinstance(value, list) else []:
                if isinstance(c, dict) and isinstance(c.get("refs"), list):
                    out += [x for x in c["refs"] if isinstance(x, str) and x not in out]
            return out
        return []


class _Blank(dict):
    def __missing__(self, key):
        return ""


@dataclass
class KindSpec:
    id: str
    id_prefix: str
    fields: dict = field(default_factory=dict)
    cite: str = "optional"
    headline: str = ""
    doc: str = ""

    @classmethod
    def from_config(cls, kind_id, spec, common_fields=None):
        from .config import ConfigError
        prefix = str(spec.get("id_prefix") or "")
        if not PREFIX_RE.match(prefix):
            raise ConfigError(f"kind '{kind_id}': id_prefix must be 1–8 capitals/digits starting with a capital")
        cite = spec.get("cite", "optional")
        if cite not in CITE_MODES:
            raise ConfigError(f"kind '{kind_id}': cite must be one of {sorted(CITE_MODES)}")
        fields = {}
        for name, fs in {**(common_fields or {}), **(spec.get("fields") or {})}.items():
            if name in ("kind", "cite", "data"):
                raise ConfigError(f"kind '{kind_id}': '{name}' is reserved")
            fields[name] = FieldSpec.from_config(kind_id, name, fs)
        return cls(kind_id, prefix, fields, cite, spec.get("headline", ""), spec.get("doc", ""))

    def headline_for(self, fields):
        if not self.headline:
            return ""
        vals = _Blank({k: ("" if v is None else v) for k, v in (fields or {}).items()})
        return string.Formatter().vformat(self.headline, (), vals).strip()

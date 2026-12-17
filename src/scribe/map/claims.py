"""Structural claims on the map: scribe `structure` records ("this study builds on that one", cited) applied to the
graph the map guessed from links.

Which kind, and which of its fields, come from the config (`map.claims`, set in the research profile): the engine
names none of them. A claim labels the map's own edge from → to when there is one (`override`, `override_by` on the
edge), and adds an edge with provenance RECORDED when there isn't. It never moves a folder: a `folder` claim (part-of
in the research profile) also labels the `from` node,
beside its role_why, and the judge's role stands. Edges are matched at the top level (rolled-up projects and studies)
when the two ends sit in different top units, and at the folder level inside one. Added edges are made after
communities, hub roles and bridges are computed, so they never change those.

A claim is refused, and listed in the graph's metadata, when it is retracted or removed, when a cite doesn't check
clean (the rule: a correction without a sound cite does not override the map), when its record-id target has no
cite, or when either end is outside the map.
"""
import os

from . import settings

VOCABULARY = {"buildsOn": "prov:wasInfluencedBy", "continues": "prov:wasRevisionOf", "partOf": "dcterms:isPartOf",
              "sameLineAs": "skos:closeMatch"}


def spec():
    """The `map.claims` block (profile research.yaml): kind, fields {from, to, claim}, drop, relations, folder."""
    return settings.get().get("claims") or {}


def load():
    """[{id, from, claim, to, refused}] from the configured scribe store; [] without one or without the kind."""
    cfg = getattr(settings, "_CFG", None)
    sp = spec()
    kind = sp.get("kind")
    if cfg is None or not kind or kind not in getattr(cfg, "kinds", {}):
        return []
    f = {"from": "from", "to": "to", "claim": "claim", **(sp.get("fields") or {})}
    drop = sp.get("drop") or {}
    from .. import cites
    from ..store import Store
    st = Store(cfg).load()
    out = []
    for r in st.of_kind(kind):
        if r.error or st.is_tombstone(r):
            continue
        why = None
        if drop.get("field") and r.get(drop["field"]) in (drop.get("in") or []):
            why = f"{drop['field']} {r.get(drop['field'])}"
        checks = [cites.verify(c, cfg.base) for c in r.cites]
        bad = [c for c in checks if c.state not in ("clean", "moved")]
        if not checks and not why:
            why = "no cite"
        elif bad and not why:
            why = f"cite {bad[0].state}: {bad[0].path}:{'-'.join(map(str, bad[0].lines))}" + \
                  (f" ({bad[0].note})" if bad[0].note else "")
        to = str(r.get(f["to"]) or "")
        if to.startswith(("/", "~")):
            t = os.path.normpath(os.path.expanduser(to))
        else:
            tr = st.by_id.get(to)
            t = os.path.dirname(str(cites.resolve(tr.cites[0]["path"], cfg.base))) if tr is not None and tr.cites \
                and isinstance(tr.cites[0], dict) else None
            if t is None and not why:
                why = f"to: {to} is not a record with a cite"
        out.append({"id": r.id, "from": os.path.normpath(os.path.expanduser(str(r.get(f["from"]) or ""))),
                    "claim": r.get(f["claim"]), "to": t, "refused": why})
    return out


def _label(md, claim, rid):
    if claim not in md.setdefault("override", []):
        md["override"].append(claim)
    if rid not in md.setdefault("override_by", []):
        md["override_by"].append(rid)


def apply(doc, claims, resolve):
    """Label or add edges in the assembled JGF document; record the outcome in graph.metadata.claims."""
    g = doc["graph"]
    nodes = g["nodes"]
    idx = {}
    for e in g["edges"]:
        if e["relation"] != "isPartOf":
            idx.setdefault((e["source"], e["target"], e["metadata"]["level"]), []).append(e)
    sp = spec()
    rels, folder = sp.get("relations") or {}, set(sp.get("folder") or [])
    summary = {"claims": len(claims), "labelled": 0, "added": 0, "nodes": 0, "refused": []}
    for c in claims:
        if c["refused"]:
            summary["refused"].append([c["id"], c["refused"]])
            continue
        fu, tu = resolve(c["from"]), resolve(c["to"]) if c["to"] else None
        if fu not in nodes or tu not in nodes:
            summary["refused"].append([c["id"], "an end is outside the map: " +
                                       (c["from"] if fu not in nodes else str(c["to"]))])
            continue
        if fu == tu:
            summary["refused"].append([c["id"], f"both ends are one unit ({fu})"])
            continue
        if c["claim"] in folder:
            md = nodes[fu]["metadata"]
            _label(md, f"part-of {tu}", c["id"])
            summary["nodes"] += 1
        ft, tt = nodes[fu]["metadata"]["top"], nodes[tu]["metadata"]["top"]
        level, a, b = ("top", ft, tt) if ft != tt else ("unit", fu, tu)
        es = idx.get((a, b, level))
        if es:
            for e in es:
                _label(e["metadata"], c["claim"], c["id"])
            summary["labelled"] += 1
            continue
        rel = rels.get(c["claim"]) or str(c["claim"])
        e = {"source": a, "target": b, "relation": rel, "directed": True, "metadata": {
            "level": level, "weight": 1.0, "docs": 0, "links": 0, "first": None, "last": None,
            "provenance": "RECORDED", "evidence": []}}
        _label(e["metadata"], c["claim"], c["id"])
        g["edges"].append(e)
        idx[(a, b, level)] = [e]
        summary["added"] += 1
    g["metadata"]["claims"] = summary
    g["metadata"].setdefault("vocabulary", {}).update(VOCABULARY)
    return summary

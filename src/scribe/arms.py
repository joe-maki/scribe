"""Arms: the readers that answer triage packets, each one a command named in config. scribe never calls a model.

An arm is any program that reads a packet on stdin and prints its answer on stdout. Which model it asks, through which
service, and under what guard (a filter on outgoing text, a budget, a sign-in) is the arm's own business and lives in
the user's config and scripts, never in the engine. Config:

    triage:
      arms:
        A:
          cmd: [my-arm-a, --system, "{system}"]   # "{system}" becomes the reader's instructions; also in $SCRIBE_SYSTEM
          output: text                           # text: stdout is the answer
          timeout: 300
        B:
          cmd: [~/bin/my-arm-b]
          output: json                           # json: stdout is {"answer": "...", "meta": {...}}

With `output: json` the arm reports its own `meta` (cost, tokens, model, or `error` when it declined to send). A
non-zero exit, a timeout or an empty answer comes back as an error, never as a verdict. Two arms from different model
families should answer each packet: their errors correlate less than one family's do.

    raw, meta = ask(cfg, "A", text)      # raw is None when meta["error"] says why
"""
import json
import os
import subprocess
import time

SYSTEM = "You answer locate questions about text files. Output only the JSON object asked for."


class ArmError(Exception):
    pass


def configured(cfg):
    """{name: spec} for the arms in config, in config order."""
    arms = ((cfg.data.get("triage") or {}).get("arms") or {})
    return {n: s for n, s in arms.items() if s and s.get("enabled", True) is not False}


def _argv(spec, system):
    cmd = spec.get("cmd")
    if isinstance(cmd, str):
        cmd = [cmd]
    if not cmd or not all(isinstance(x, str) for x in cmd):
        raise ArmError("an arm needs `cmd`: a list of strings")
    return [os.path.expanduser(x).replace("{system}", system) for x in cmd]


def ask(cfg, name, text, system=SYSTEM):
    """Run arm `name` on `text`: (answer, meta). The answer is None when meta["error"] says why."""
    arms = configured(cfg)
    if name not in arms:
        known = ", ".join(arms) or "none configured (triage.arms)"
        raise ArmError(f"no arm '{name}' (arms: {known})")
    spec = arms[name]
    out_mode = spec.get("output", "text")
    if out_mode not in ("text", "json"):
        raise ArmError(f"arm '{name}': output must be text or json, not {out_mode!r}")
    argv = _argv(spec, system)
    env = dict(os.environ, SCRIBE_SYSTEM=system, SCRIBE_ARM=name)
    t0 = time.time()
    try:
        p = subprocess.run(argv, input=text, capture_output=True, text=True, env=env,
                           timeout=spec.get("timeout", 300))
    except FileNotFoundError:
        return None, {"error": f"command not found: {argv[0]}", "secs": 0.0}
    except subprocess.TimeoutExpired:
        return None, {"error": f"timed out after {spec.get('timeout', 300)} s", "secs": round(time.time() - t0, 2)}
    secs = round(time.time() - t0, 2)
    if p.returncode != 0:
        return None, {"error": f"exit {p.returncode}: {(p.stderr or p.stdout).strip()[:300]}", "secs": secs}
    if out_mode == "text":
        raw, meta = p.stdout, {}
    else:
        try:
            j = json.loads(p.stdout)
        except ValueError:
            return None, {"error": f"not JSON: {p.stdout.strip()[:300]}", "secs": secs}
        if not isinstance(j, dict):
            return None, {"error": "the JSON must be an object with `answer`", "secs": secs}
        raw, meta = j.get("answer"), dict(j.get("meta") or {})
    meta.setdefault("secs", secs)
    if meta.get("error"):
        return None, meta
    if not (raw or "").strip():
        meta["error"] = "empty answer"
        return None, meta
    return raw, meta

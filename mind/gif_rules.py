"""Pure GIF scoring and diagnostic keywords adapted from gifkit/decision.py and cli.py.

MIT License

Copyright (c) 2026 Graphics Intelligence Foundation contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

--------------------------------------------------------------------------------
Documentation and original structured knowledge in knowledge/, governance/,
docs/, skills/ and the Markdown/JSON prose of sources/ are licensed under
Creative Commons Attribution 4.0 International (CC BY 4.0):
https://creativecommons.org/licenses/by/4.0/

Third-party names, papers, standards, source code and trademarks belong to
their respective owners. This repository does not redistribute restricted
source code or restricted materials; see governance/license-policy.md.
"""

FP_KEYWORDS = {
    "acne": ["FP-02"], "peter": ["FP-02"], "leak": ["FP-02", "FP-11"], "shadow": ["FP-02", "FP-06"], "阴": ["FP-02"],
    "鬼影": ["FP-08"], "ghost": ["FP-08"], "taa": ["FP-08"], "闪烁": ["FP-08", "FP-10"], "flicker": ["FP-08", "FP-10"],
    "moir": ["FP-10"], "摩尔": ["FP-10"], "aliasing": ["FP-10"], "alias": ["FP-10", "FP-08"], "texture": ["FP-10"],
    "nan": ["FP-01"], "precision": ["FP-01"], "jitter": ["FP-01", "FP-08"], "黑块": ["FP-01"],
    "energy": ["FP-03"], "过暗": ["FP-03"], "发灰": ["FP-03"], "brdf": ["FP-03", "FP-04"], "高光": ["FP-04", "FP-03"],
    "flip": ["FP-07"], "上下": ["FP-07"], "颠倒": ["FP-07"], "ndc": ["FP-07"], "mirror": ["FP-07"], "坐标": ["FP-07"],
    "透明": ["FP-11"], "排序": ["FP-11"], "transparent": ["FP-11"], "blend": ["FP-11"], "fringe": ["FP-11"],
    "卡顿": ["FP-12"], "hitch": ["FP-12"], "stutter": ["FP-12"], "spike": ["FP-12"], "性能": ["FP-12"],
    "色偏": ["FP-09"], "tonemap": ["FP-09"], "tone": ["FP-09"], "偏色": ["FP-09"], "过曝": ["FP-09", "FP-04"],
    "裂缝": ["FP-05"], "漏光": ["FP-05", "FP-02"], "crack": ["FP-05"], "watertight": ["FP-05"],
    "剔除": ["FP-06"], "cull": ["FP-06"], "消失": ["FP-06"], "z-fight": ["FP-06"], "zfight": ["FP-06"],
}


def _cmp(op, actual, expected):
    """Three-valued-safe comparison: an unknown/missing field (None) NEVER satisfies a constraint,
    including negative operators (ne/not_in/not_contains/none_in). Unknown capability/context must not
    be treated as supported or as passing a negative check. Use op "missing" only where absence is
    explicitly what the rule wants to test."""
    if op == "exists":
        return actual is not None
    if op == "missing":
        return actual is None
    if actual is None:
        return False
    if op == "eq":
        return actual == expected
    if op == "ne":
        return actual != expected
    if op == "in":
        return actual in expected
    if op == "not_in":
        return actual not in expected
    if op == "gte":
        return isinstance(actual, (int, float)) and not isinstance(actual, bool) and actual >= expected
    if op == "lte":
        return isinstance(actual, (int, float)) and not isinstance(actual, bool) and actual <= expected
    if op == "gt":
        return isinstance(actual, (int, float)) and not isinstance(actual, bool) and actual > expected
    if op == "lt":
        return isinstance(actual, (int, float)) and not isinstance(actual, bool) and actual < expected
    if op == "contains":
        # membership in an explicit collection; strings are not treated as containers of substrings
        return isinstance(actual, (list, tuple, set, frozenset)) and expected in actual
    if op == "not_contains":
        return isinstance(actual, (list, tuple, set, frozenset)) and expected not in actual
    if op == "any_in":
        return isinstance(actual, (list, tuple, set, frozenset)) and any(x in expected for x in actual)
    if op == "none_in":
        return isinstance(actual, (list, tuple, set, frozenset)) and not any(x in expected for x in actual)
    raise ValueError(f"unknown operator {op!r}")


def check_constraints(constraints, ctx):
    """Return (ok, failed_reason or None). Each constraint: {field, op, value, reason?}."""
    for c in constraints or []:
        field, op, value = c.get("field"), c.get("op"), c.get("value")
        actual = ctx.get(field)
        if not _cmp(op, actual, value):
            return False, c.get("reason") or f"{field}={actual!r} fails {op} {value!r}"
    return True, None


def evaluate_rule(rule, ctx):
    """Evaluate one decision rule against a context dict. Returns a trace dict."""
    # rule-level hard constraints are gating too: unknown/missing context fails them (never assumed satisfied)
    ok, reason = check_constraints((rule.get("hard_constraints") or []) + (rule.get("conditions") or []), ctx)
    out = {"rule_id": rule.get("id"), "title": rule.get("title"), "problem": rule.get("problem"),
           "applicable": ok, "reason": reason, "candidates": [], "excluded": [], "chosen": None,
           "fallbacks": [], "required_measurements": rule.get("required_measurements", []),
           "confidence": rule.get("confidence"), "evidence": rule.get("evidence", {})}
    if not ok:
        return out
    kept = []
    for cand in rule.get("candidates") or []:
        name = cand.get("name") or cand.get("id")
        # candidate-specific hard constraints (hardware capabilities must be stated explicitly)
        c_ok, c_reason = check_constraints(cand.get("requires") or [], ctx)
        if not c_ok:
            out["excluded"].append({"candidate": name, "reason": c_reason, "stage": "hard_constraint"})
            continue
        # candidate-level unsupported constraints (e.g., API not supported)
        c_ok2, c_reason2 = check_constraints(cand.get("when") or [], ctx)
        if not c_ok2:
            out["excluded"].append({"candidate": name, "reason": c_reason2, "stage": "condition"})
            continue
        kept.append(cand)
    ev = rule.get("evaluation") or {}
    weights = ev.get("weights") or {}
    lower_better = set(ev.get("lower_is_better") or [])
    metrics = list(weights.keys())
    # gather raw values
    raw = {}
    for m in metrics:
        vals = []
        for c in kept:
            v = (c.get("scores") or {}).get(m)
            if v is not None:
                vals.append(float(v))
        raw[m] = vals
    norm_bounds = {}
    for m in metrics:
        vals = raw[m]
        if vals:
            lo, hi = min(vals), max(vals)
            norm_bounds[m] = (lo, hi)
    ranked = []
    for c in kept:
        score = 0.0
        parts = {}
        for m in metrics:
            v = (c.get("scores") or {}).get(m)
            if v is None:
                parts[m] = None
                continue
            lo, hi = norm_bounds[m]
            if hi - lo < 1e-12:
                n = 1.0
            else:
                n = (float(v) - lo) / (hi - lo)
                if m in lower_better:
                    n = 1.0 - n
            parts[m] = round(float(v), 6)
            score += float(weights[m]) * n
        ranked.append({"candidate": c.get("name") or c.get("id"), "id": c.get("id"), "score": round(score, 6),
                       "raw": parts, "rationale": c.get("rationale", "")})
    ranked.sort(key=lambda x: (-x["score"], str(x["candidate"])))
    out["candidates"] = ranked
    if ranked:
        out["chosen"] = ranked[0]["candidate"]
        # generic fallbacks + conditional fallback candidates
        for fb in rule.get("fallbacks") or []:
            if isinstance(fb, str):
                out["fallbacks"].append({"name": fb, "when": "always"})
            else:
                when = fb.get("when")
                if when in (None, "always", []):
                    out["fallbacks"].append({"name": fb.get("name"), "when": "always"})
                elif isinstance(when, list):
                    fok, _ = check_constraints(when, ctx)
                    if fok:
                        out["fallbacks"].append({"name": fb.get("name"), "when": when})
                # malformed `when` (e.g. arbitrary string) is never treated as satisfied -> fallback omitted
    return out

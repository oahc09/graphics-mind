"""Rank symptom matches, keeping independent sources and unresolved evidence visible."""
import json
import re

from .index import record
from .gif_rules import FP_KEYWORDS
from migration.sources import HOME, check, digest, packed


def apply_references(src, manifest):
    """Keep upstream gaps visible, and bind local alternatives to independent review and replay."""
    from . import runner
    folder = HOME / "knowledge/diagnostics"
    if not folder.exists():
        return
    raw = (folder / "references.json").read_bytes()
    approval = json.loads((folder / "review.json").read_bytes())
    check(approval["sha256"] == digest(raw) and approval["decision"] == "approved"
          and approval["reviewer"].strip() and approval["scope"].strip(), "诊断对照已变更或未审核")
    refs = json.loads(raw)
    upstream = list(manifest["unresolved"])
    baseline = json.loads((src.root / runner.EXT_REPORT).read_bytes())["experiments"]
    for rule, ref in refs.items():
        missing = dict(source="gkd", rule=rule, missing=ref["upstream_missing"])
        check(missing in manifest["unresolved"], f"上游已变化，请复核诊断对照 {rule}")
        origin, doc = src.docs[rule]
        check(origin["record_sha256"] == ref["rule_sha256"], f"诊断规则已变化 {rule}")
        run = runner.read_run(ref["run_id"], "extension")
        key = ref["experiment"]
        check(run["source"] == "gkd" and run["status"] == "passed" and run["key"] == key
              and run["result_equal"] and run["artifacts_equal"] and digest(packed(run)) == ref["record_sha256"]
              and run["metrics"] == runner.extension_metrics(baseline[key]), f"诊断实验依据变化 {key}")
        matches = [c for c in doc["causes"] if c.get("unresolved_experience") == missing["missing"]]
        check(matches, f"诊断引用已变化 {rule}")
        for cause in matches:
            cause["upstream_missing"] = cause.pop("unresolved_experience")
            cause["local_reference"] = ref
        origin.update(body_sha256=digest(packed(doc)), local_reference=ref["id"])
        manifest["unresolved"].remove(missing)
    manifest["diagnostic_references"] = dict(upstream_missing=upstream, records=refs, review=approval)


ALIASES = {"FP-02": ["shadow acne", "peter panning", "light bleeding", "阴影条纹"],
           "FP-08": ["taa ghosting", "ghosting", "重影", "残影"]}


def normalize(text):
    return " ".join(re.sub(r"[-_/]", " ", text.casefold()).split())


def score(query, rule):
    labels = rule["symptoms"] + ALIASES.get(rule["id"], [])
    if query == normalize(rule["id"]):
        return 100
    best = 0
    for label in labels:
        term = normalize(label)
        if term == query:
            return 90
        if term and re.search(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", query):
            best = max(best, 40 + min(len(term), 30))
    if "title" in rule:
        haystack = normalize(" ".join([rule["title"], *labels, *rule["root_causes"]]))
        keywords = re.findall(r"[a-z0-9]{3,}|[一-鿿]{2,}", query)
        best = max(best, 10 * sum(k in haystack for k in set(keywords)))
    return best


def gif_score(text, rule):
    if normalize(text) == normalize(rule["id"]):
        return 100
    text = text.lower()
    words = re.findall(r"[a-z0-9一-鿿]+", text)
    fields = [rule["title"], rule["summary"], *rule["symptoms"], *rule["root_causes"], *rule["trigger_conditions"]]
    haystack = " ".join(fields).lower()
    bonus = any(term in text and rule["id"] in ids for term, ids in FP_KEYWORDS.items())
    return sum(w in haystack for w in words) + 3 * bonus


def diagnose(db, manifest, text, source=None, exact=False):
    query = normalize(text)
    check(query, "请提供症状")
    check("unresolved" in manifest, "旧索引缺少诊断数据，请先执行 index rebuild")
    ranked = []
    for row in manifest["items"]:
        if row["kind"] not in ("failure-pattern", "diagnosis"):
            continue
        if source and source != row["source"] or exact and query != normalize(row["record_id"]):
            continue
        obj = record(db, row["record_id"], row["source"])["data"]
        points = gif_score(text, obj) if source == "gif" else score(query, obj)
        if not points:
            continue
        missing = {w["missing"] for w in manifest["unresolved"] if w["rule"] == row["record_id"]}
        if row["source"] == "gif":
            causes = [dict(causes=obj["root_causes"], checks=obj["diagnostic_steps"],
                           fixes=obj["candidate_solutions"], tradeoffs=obj["tradeoffs"],
                           evidence=obj["source_evidence"], algorithms=obj["affected_algorithms"])]
        else:
            causes = obj["causes"]
            for cause in causes:
                if cause.get("experience") in missing:
                    cause["unresolved_experience"] = cause.pop("experience")
        ranked.append(dict(origin=row, symptoms=obj["symptoms"], candidates=causes,
                           unresolved=sorted(missing), match_score=points))
        if row["source"] == "gif":
            ranked[-1]["pattern"] = obj
    ranked.sort(key=lambda r: (-r["match_score"], r["origin"]["record_id"]))
    return dict(query=text, matched=len(ranked), diagnoses=ranked[:3],
                note="按症状匹配，需依次排查，缺失引用不作依据。" if ranked else "未匹配，请提供更具体的症状。")

"""Evidence contracts for new revisions. Historical promotions retain their original proof."""
import json
import math
import re

from migration.sources import check


# Each metric compares different methods during a single run, or checks a physical invariant.
# A candidate can tighten the limit but cannot replace the reference with a historical value.
REFERENCES = {
    ("GKU-GEO-0001", "LAB-09"): ("de_casteljau", "Bernstein", "de_casteljau_vs_bernstein_max_dev", 1e-9),
    ("GKU-GI-0001", "LAB-06"): ("SH9", "Monte Carlo", "mean_relative_irradiance_error", 0.15),
    ("GKU-SIM-0003", "LAB-14"): ("impulse", "momentum conservation", "collision_test.momentum_error", 1e-9),
}


def require(obj, *fields):
    for field in fields:
        check(isinstance(obj.get(field), str) and obj[field].strip(), f"缺少验证字段 {field}")


def finite(value):
    return type(value) is int or (type(value) is float and math.isfinite(value))


def validate(c, records):
    spec = c.get("verification")
    check(isinstance(spec, dict), "需要 verification 验证方案")
    kind = spec.get("type")
    content = c["content"]
    if c["kind"] == "experience":
        check(kind == "experience", "经验提案必须使用经验验证")
        require(content, "scene", "symptom", "reproduction", "exclusions", "scope", "failure_conditions", "fix")
        check(isinstance(content.get("gkus"), list) and content["gkus"], "经验必须关联真实知识")
        check(spec.get("scope") == "cpu_reference", "当前实验仅支持 CPU 参考和模型估算")
        text = json.dumps([c["title"], content], ensure_ascii=False)
        check(not re.search(r"实测|真机|on[- ]device|measured", text, re.I), "CPU 复现不得宣称设备实测")
        for key in re.findall(r"EXP-\d+", text.upper()):
            check(key in records and records[key][0]["kind"] == "experience", f"缺失经验 {key}")
        return
    check(kind in ("theory", "algorithm"), "知识提案需选择理论或算法验证")
    target = c["target_gku_id"]
    if kind == "theory":
        if target in records:
            check(set(content) <= {"question", "principle", "derivation", "assumptions", "failure_boundaries",
                                   "prerequisites", "parameters"}, "理论复核不能替代实现验证")
        require(spec, "basis", "locator", "symbols", "assumptions", "derivation", "boundary")
        basis = records.get(spec["basis"])
        check(basis and basis[0]["kind"] == "gku" and basis[0]["relative_path"] in c["evidence"],
              "理论证据必须包含所引知识正文")
        check(basis[1]["domain"] == c["domain"], "理论依据与修订领域不符")
        citations = {(s["source_id"], s["locator"]) for s in basis[1]["sources"]}
        check(len(c["source_ids"]) == 1 and (c["source_ids"][0], spec["locator"]) in citations,
              "来源与正文定位不符")
        merged = {**(records[target][1] if target in records else {}), **content}
        require(merged, "principle", "derivation")
        check(isinstance(merged.get("assumptions"), list) and merged["assumptions"]
              and all(isinstance(x, str) and x.strip() for x in merged["assumptions"]),
              "理论正文缺少成立条件")
        return
    require(spec, "variant", "lab", "reference", "metric")
    check("implementation" not in content and "verification" not in content,
          "参考实验不能更改实现绑定或声明验证等级")
    rule = REFERENCES.get((target, spec["lab"]))
    check(rule and (spec["variant"], spec["reference"], spec["metric"]) == rule[:3],
          "需要与目标、实现变体匹配的独立数值对照")
    limit = spec.get("max_error")
    check(finite(limit) and 0 <= limit <= rule[3], "需预先指定有效误差上限")
    check(f"reports/labs/{spec['lab'].lower()}.json" in c["evidence"], "缺少指定数值实验")


def compare(spec, run):
    value = run["metrics"]
    for field in spec["metric"].split("."):
        value = value[field]
    check(finite(value) and 0 <= value <= spec["max_error"], "独立数值对照超出提案误差上限")
    return dict(observed_error=value, **spec)

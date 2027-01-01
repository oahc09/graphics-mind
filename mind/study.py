"""Source-bound reading exercises. Self-assessment never changes graded progress."""
from contextlib import closing
import json

from migration.sources import check
from . import domains, index, review

PROMPTS = {
    "concept": ("说明结论及其成立条件，再举一个不适用的例子。", "question summary reasoning limitations source_ids"),
    "course": ("这门课研究哪些问题？选一讲，规划一次能检验理解的练习。", "direction lecture_count homework_count"),
    "lecture": ("用自己的话解释本讲的一个核心概念，并给一个图形学例子。", "topics domains"),
    "homework": ("把作业拆成最小实现和验证步骤。怎样判断结果正确？", "required deliverable verification"),
    "gku": ("复述核心原理。它依赖哪些前提，什么时候会失效？", "principle assumptions failure_boundaries"),
    "algorithm": ("给出输入、核心步骤与一个不适用的场景。", "summary complexity limitations"),
    "theory": ("选一个定义，说明关键假设和边界条件。", "definitions assumptions boundary_conditions"),
    "case": ("根据场景约束选一个方案。哪些条件改变时需要重新选型？", "context outcome empirical"),
    "lab": ("先预测结果，再看指标。哪些结论还需要新的对照？", "question metrics checks"),
    "diagnosis": ("提出两种可能成因，如何用一次对照区分？", "symptom causes steps fixes"),
    "shader": ("说明着色器的职责，如何验证它的输出？", "summary inputs outputs verification"),
    "source": ("这份来源能支持什么？引用或复用前要核对哪些限制？", "author url license usage_scope"),
    "paper": ("说明论文的研究方向，区分书目信息和已核对的论文结论。", "authors year venue gku"),
}


def title(data, key):
    return str(data.get("title") or data.get("description") or data.get("name") or key)[:160]


def checked(db):
    manifest = index.meta(db, "manifest")
    check(not domains.ACTIVE.exists() or domains.saved() == domains.anchor(manifest), "活动版本有变化，请核对索引")
    check(not review.blocked(manifest), "存在隔离领域，暂停资料自测")
    return manifest


def deck(db, manifest):
    rows = []
    for source, key, raw, body in db.execute("SELECT source,id,row,data FROM docs ORDER BY source,id"):
        data = json.loads(body)
        kind = json.loads(raw)["kind"]
        rows.append([source + ":" + key, title(data, key), kind,
                     data.get("course", "") if kind in ("lecture", "homework") else ""])
    rows.extend([r["record_id"], r["title"], "lab", ""] for r in manifest["items"] if r["kind"] == "lab")
    order = {"course": 0, "lecture": 1, "homework": 2, "gku": 3, "algorithm": 4, "lab": 5}
    rows.sort(key=lambda r: (order.get(r[2], 6), r[3], r[0]))
    return rows


def card(db, m, key):
    linked = []
    if key.startswith("LAB-"):
        lab = next((r for r in m["items"] if r["kind"] == "lab" and r["record_id"] == key), None)
        row = db.execute("SELECT results FROM labs WHERE id=?", (key,)).fetchone()
        check(lab and row, "实验记录缺失")
        kind, name, data = "lab", lab["title"], json.loads(row[0])
    else:
        source, _, ident = key.partition(":")
        check(source in ("gif", "gkd", "mind") and ident, "请用来源前缀，如 gkd:GAMES202")
        entry = index.record(db, ident, source)
        data, kind = entry["data"], entry["origin"]["kind"]
        name = title(data, ident)
        if kind == "concept" and source == "mind":
            for ref in data["source_ids"] + data["prerequisites"] + data["courses"]:
                scope = "mind" if ref.startswith("GM-") else "gkd"
                unit = index.record(db, ref, scope)["data"]
                linked.append(dict(id=scope + ":" + ref, title=title(unit, ref),
                                   principle=unit.get("principle", unit.get("summary", ""))))
        if kind in ("lecture", "homework") or entry["origin"].get("relative_path") == "intake/events.jsonl":
            for ref in data.get("gku_ids", []):
                unit = index.record(db, ref, "gkd")["data"]
                linked.append(dict(id="gkd:" + ref, title=title(unit, ref), principle=unit.get("principle", "")))
    prompt, fields = PROMPTS.get(kind, ("这条记录解决什么问题？举例说明依据与适用范围。",
                                       "summary principle statement description conditions tradeoffs"))
    if key.startswith("gkd:REF-"):
        fields = "summary locator license " + fields
    keys = [k for k in fields.split() if data.get(k)]
    if not keys:
        keys = [k for k in data if k not in ("id", "title", "name", "kind") and data[k]][:4]
    notes = {}
    for field in keys:
        value = data[field]
        text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
        notes[field] = text if len(text) <= 600 else text[:600] + "…（详见原文）"
    return dict(record=key, title=name, kind=kind, prompt=prompt, linked=linked,
                hint="先看 " + "、".join(keys[:2]) + "，用一句话概括，再举一个例子。",
                notes=notes, version=m["version"], scope="self-check")


def read(key):
    with closing(index.snapshot()) as db:
        return card(db, checked(db), key)

"""Native, independently reviewed sources and concepts, without a legacy GKU schema."""
from migration.sources import HOME, Source, check, digest, packed
from . import relations

FIELDS = {
    "source": dict(authors="", locator="", license="", excerpt=""),
    "concept": dict(domain="", question="", reasoning="", limitations="", source_ids=[],
                    prerequisites=[], courses=[]),
}


def references(data):
    if data["kind"] == "source":
        return [data["locator"]] if data["locator"].startswith("REF-") else []
    return [x for field in ("source_ids", "prerequisites", "courses")
            for x in relations.identifiers(data[field], field)]


def validate(data, docs):
    from .intake import text, valid_locator
    kind = data["kind"]
    for key in ("title", "summary", "proposed_by", *FIELDS[kind]):
        if isinstance(FIELDS[kind].get(key, ""), str):
            check(text(data.get(key)), f"缺少 {key}")
    if kind == "source":
        key = data["locator"]
        if key.startswith("REF-"):
            check(key in docs and docs[key][0]["kind"] == "paper", "引用的论文不存在")
        else:
            valid_locator(key, {})
        return
    references(data)
    check(data["source_ids"], "原生知识至少需要一个已登记来源")
    for field, allowed in (("source_ids", ("source",)), ("prerequisites", ("concept", "gku")),
                           ("courses", ("course",))):
        for key in data[field]:
            check(key in docs and docs[key][0]["kind"] in allowed, f"无效关联 {field}: {key}")
            row, body = docs[key]
            check(row.get("review_status") not in ("rejected", "revoked"), f"引用已隔离 {key}")
            if field == "source_ids":
                check(row["source"] == "mind" or body.get("sha256"), f"请先登记可核对的来源 {key}")


def apply(sources, manifest, event):
    data, key = event["data"], event["id"]
    kind = data["kind"]
    if "mind" not in sources:
        src = sources["mind"] = Source("mind", HOME)
        src.labs = {}
        manifest["counts"]["mind"] = dict(knowledge=0, labs=0, edges=0, algorithms=0, library={"source": 0})
    src = sources["mind"]
    counts = manifest["counts"]["mind"]
    docs = {**sources["gkd"].docs, **src.docs}
    validate(data, docs)
    check(key not in docs, f"原生编号重复 {key}")
    pins = {k: digest(packed(docs[k])) for k in references(data)}
    check(pins == event["pins"], f"原生条目引用已变化，请先撤回或修订 {key}")
    body = dict(data, id=key)
    if kind == "source":
        locator = data["locator"]
        url = docs[locator][1]["locator"] if locator.startswith("REF-") else locator
        body.update(url="https://doi.org/" + url if url.startswith("10.") else url,
                    type="registered", author=data["authors"], sha256=digest(data["excerpt"].encode()))
        counts["library"]["source"] += 1
        links = [("cites", k) for k in references(data)]
    else:
        counts["knowledge"] += 1
        links = [(rel, k) for field, rel in (("source_ids", "cites"), ("prerequisites", "requires"),
                                             ("courses", "applied_in")) for k in data[field]]
    status = "promoted" if kind == "concept" else "reference"
    row = dict(source="mind", record_id=key, kind=kind, relative_path="knowledge/intake/events.jsonl"
               if kind == "concept" else "intake/events.jsonl", sha256=digest(packed(event)),
               body_sha256=digest(packed(body)), disposition=status, review_status=status,
               reviewed_by=event["review"]["actor"])
    src.docs[key] = row, body
    manifest["items"].append(row)
    for rel, target in links:
        relations.edge(src, manifest, row, rel, target if target in src.docs else "gkd:" + target)

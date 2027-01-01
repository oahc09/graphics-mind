"""Reviewed supplemental records. Only published events are portable."""
from datetime import datetime, timezone
import json
import re
from urllib.parse import urlsplit

from migration.sources import HOME, check, digest, packed
from . import evidence, native

ROOT = HOME / "knowledge/intake"
LOG = ROOT / "events.jsonl"
KINDS = (*native.FIELDS, "paper", "course", "experiment", "resource")


def now():
    return datetime.now(timezone.utc).isoformat()


def text(value):
    return isinstance(value, str) and bool(value.strip())


def valid_locator(value, docs):
    url = urlsplit(value)
    if url.scheme:
        check(url.scheme in ("http", "https") and url.hostname and not url.username and not url.password,
              "来源网址无效")
    else:
        check(re.fullmatch(r"10\.\d{4,9}/\S+", value) or
              (value in docs and docs[value][0]["kind"] == "source"),
              "locator 需要论文 DOI、公开网址或已登记的来源 ID")


def validate(data, docs):
    if data["kind"] in native.FIELDS:
        return native.validate(data, docs)
    kind = data["kind"]
    check(kind in KINDS, "资料类型无效")
    for field in ("title", "summary", "proposed_by", "license", "locator"):
        check(text(data.get(field)), f"缺少 {field}")
    valid_locator(data["locator"], docs)
    ids = data["gku_ids"]
    check(isinstance(ids, list) and ids and all(text(k) and k in docs and docs[k][0]["kind"] == "gku"
          for k in ids) and len(set(ids)) == len(ids), "请关联有效且不重复的知识 ID")
    if kind == "paper":
        check(text(data.get("authors")) and type(data.get("year")) is int
              and 1000 <= data["year"] <= 9999, "论文需要作者和四位年份")
    if kind == "course":
        check(isinstance(data.get("lectures"), list) and data["lectures"]
              and all(text(t) for t in data["lectures"]), "需要非空讲次标题列表")
    if kind == "experiment":
        raw = evidence.record_bytes(data["run_id"])
        run = json.loads(raw)
        check(run["status"] in ("passed", "measured") and digest(raw) == data["run_sha256"]
              and run["run_id"] == data["run_id"], "实验失败或凭据已变更")
        for item in run["artifacts"]:
            evidence.artifact(run, item["path"])
    if kind == "resource":
        check(re.fullmatch("[a-f0-9]{64}", data["sha256"]) and data["format"] in ("png", "webp"),
              "图片摘要或格式无效")


def history(*, withdrawn=None):
    check(not ROOT.is_symlink() and ROOT.resolve().is_relative_to(HOME.resolve()) and not LOG.is_symlink(),
          "摄入目录异常")
    raw = LOG.read_bytes() if LOG.exists() else b""
    active, used, parent = {}, set(), None
    for line in raw.splitlines(keepends=True):
        event = json.loads(line)
        check(line == packed(event) + b"\n" and event["parent"] == parent, "资料历史不完整")
        parent = digest(line)
        key = event["id"]
        check(text(event["actor"]) and text(event["comment"]), "缺少发布或回退依据")
        if event["action"] == "rollback":
            check(key in active, "回退目标未发布")
            if withdrawn is not None:
                withdrawn[key] = dict(active[key], status="ROLLED_BACK", rollback=event)
            del active[key]
            continue
        data = event["data"]
        check(event["action"] == "publish" and key == identifier(data) and key not in used
              and event["review"]["approved"] is True and text(event["review"]["comment"])
              and text(event["review"]["actor"]) and all(actor.strip().casefold() != data["proposed_by"].strip().casefold()
              for actor in (event["actor"], event["review"]["actor"])), "资料审核记录异常")
        used.add(key)
        active[key] = event
    return raw, parent, active, used


def identifier(data):
    prefix = {"source": "GM-SRC-", "concept": "GM-K-"}.get(data["kind"], "REF-")
    return prefix + digest(packed(data))[:20].upper()


def apply(sources, manifest):
    src = sources["gkd"]
    raw, head, active, _ = history()
    if not raw:
        return
    manifest["intake"] = dict(head=head, count=raw.count(b"\n"), active=len(active))
    counts = manifest["counts"]["gkd"]
    for key, event in active.items():
        data = event["data"]
        if data["kind"] in native.FIELDS:
            native.apply(sources, manifest, event)
            continue
        docs = {**src.docs, **sources["mind"].docs} if "mind" in sources else src.docs
        validate(data, docs)
        kind = data["kind"]
        if kind == "experiment":
            check(evidence.archived_digest(data["run_id"]) == data["run_sha256"], "未归档实验")
        if kind == "resource":
            check(data["sha256"] in evidence.archive()[1], "图片未归档")
        check(key not in src.docs, f"资料编号重复 {key}")
        row = dict(source="gkd", record_id=key, kind=kind, relative_path="intake/events.jsonl",
                   sha256=digest(packed(event)), disposition="reference", review_status="reference",
                   reviewed_by=event["review"]["actor"])
        body = dict(data, id=key)
        pins = event["pins"]
        row["changed_references"] = [k for k, sha in pins.items() if k not in docs
                                     or digest(packed(docs[k])) != sha]
        if kind == "course":
            for number, title in enumerate(data["lectures"], 1):
                unit = f"{key}-L{number:02d}"
                check(unit not in src.docs, f"讲次编号重复 {unit}")
                lecture = dict(id=unit, kind="lecture", course=key, title=title, topics=[title], gku_ids=[],
                               locator=data["locator"], license=data["license"])
                origin = dict(row, record_id=unit, kind="lecture", course=key,
                              body_sha256=digest(packed(lecture)))
                src.docs[unit] = origin, lecture
                manifest["items"].append(origin)
                counts["library"]["lecture"] += 1
            body.update(direction=data["summary"], lecture_count=len(data["lectures"]), homework_count=0)
        src.docs[key] = row, body
        manifest["items"].append(row)
        counts["library"][kind] = counts["library"].get(kind, 0) + 1
        for target in data["gku_ids"]:
            link = key, "references", target
            edge = dict(row, kind="edge", record_id=packed(link).decode(), record_sha256=digest(packed(link)))
            src.edges[link] = edge
            manifest["items"].append(edge)
            counts["edges"] += 1

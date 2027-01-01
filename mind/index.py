"""Build in isolation and publish a complete SQLite snapshot in one rename."""
from contextlib import closing, contextmanager
import json
import os
from pathlib import Path
import sqlite3
import tempfile

from migration import datasets
from migration.sources import HOME, check, collect, digest, packed
from . import domains

DB = HOME / ".local/mind.sqlite"
REPORT = HOME / "reports/inventory.json"
MAP = HOME / "registry/shadows.json"
DOMAINS = HOME / "registry/domains.json"


@contextmanager
def replacement(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / path.name
        yield staged
        os.replace(staged, path)


def diff(old, new):
    def rows(manifest):
        result = {}
        for r in manifest["items"]:
            key = r["source"] + ":" + r["record_id"]
            if r["kind"] == "lab":
                result[key] = digest(packed(r))
            elif r["kind"] == "edge":
                result[key] = (r["record_sha256"], r.get("explicit", {}).get("record_sha256"))
            else:
                result[key] = (r["relative_path"], r.get("body_sha256", r.get("record_sha256", r["sha256"])))
        return result
    a, b = rows(old), rows(new)
    files = {s + ":" + p: sha for s, paths in old["inputs"].items() for p, sha in paths.items()}
    current = {s + ":" + p: sha for s, paths in new["inputs"].items() for p, sha in paths.items()}
    return dict(added=sorted(b.keys() - a.keys()), removed=sorted(a.keys() - b.keys()),
                changed=sorted(k for k in a.keys() & b.keys() if a[k] != b[k]),
                changed_files=sorted(k for k in files.keys() | current.keys() if files.get(k) != current.get(k)),
                mapping_changed=old["mapping"] != new["mapping"],
                domains_changed=old.get("domains", {}) != new.get("domains", {}),
                reviews_changed=old.get("reviews", {}) != new.get("reviews", {}))


def snapshot(path=DB):
    check(path.is_file(), "未找到索引，请先执行 python -m mind index rebuild")
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


def meta(db, name):
    return json.loads(db.execute("SELECT value FROM meta WHERE key=?", (name,)).fetchone()[0])


LESSONS = HOME / "registry/learning/lessons.jsonl"


def lesson_rows(raw):
    seen = set()
    for line in raw.splitlines():
        row = json.loads(line, object_pairs_hook=datasets.unique)
        key, group, body = row["id"], row["group"], row["body"]
        check(isinstance(key, str) and key and key not in seen and group in ("shadows", "topics")
              and isinstance(body, dict) and {"topic", "lab", "questions", "review", "basis", "sources"} <= body.keys(),
              f"教学目标重复或格式异常 {key}")
        seen.add(key)
        yield key, group, body
    check(seen, "缺少教学目标")


def check_lessons(db):
    row = db.execute("SELECT value FROM meta WHERE key='lessons'").fetchone()
    check(row and json.loads(row[0]) == digest(LESSONS.read_bytes()),
          "题库与索引不一致，请执行 python -B -m mind index rebuild")


def check_datasets(db):
    from . import intake
    check_lessons(db)
    check(intake.history()[1] == meta(db, "manifest").get("intake", {}).get("head"),
          "摄入记录与索引不一致，请先核对历史并重建")
    row = db.execute("SELECT value FROM meta WHERE key='datasets'").fetchone()
    check(row and json.loads(row[0]) == datasets.fingerprint(),
          "JSONL 数据集与索引不一致，请执行 python -B -m mind index rebuild")


def run_baseline(run):
    if DB.exists() and not (HOME / "evidence/baselines" / (run["index_version"] + ".json")).is_file():
        with closing(snapshot()) as db:
            return lab_baseline(db, run["index_version"], run["key"])
    return lab_baseline(None, run["index_version"], run["key"])


def lab_baseline(db, version, key):
    if db is not None and meta(db, "manifest")["version"] == version:
        row = db.execute("SELECT row,results FROM labs WHERE id=?", (key,)).fetchone()
        check(row, "历史实验缺失")
        return tuple(map(json.loads, row))
    check(len(version) == 64 and all(c in "0123456789abcdef" for c in version), "历史版本格式错误")
    path = HOME / "evidence/baselines" / (version + ".json")
    check(path.is_file(), "历史索引版本不一致，缺少对应基线")
    saved = json.loads(path.read_bytes())
    check(saved["version"] == version and saved["digest"] == digest(packed(saved["labs"])), "实验基线异常")
    return saved["labs"][key]


def archive_labs(db, version):
    rows = {k: [json.loads(row), json.loads(result)] for k, row, result in db.execute("SELECT * FROM labs")}
    data = packed(dict(version=version, labs=rows, digest=digest(packed(rows))))
    path = HOME / "evidence/baselines" / (version + ".json")
    if path.exists():
        check(path.read_bytes() == data, "同版本实验基线不一致")
    else:
        with replacement(path) as tmp:
            tmp.write_bytes(data)


def mappings():
    shadows = json.loads(MAP.read_bytes())
    domains = json.loads(DOMAINS.read_bytes())
    check(set(domains["shadows"]) == set(shadows) == {"PCF", "PCSS", "VSM"}, "阴影主题不完整")
    result = {}
    for domain, topics in domains.items():
        for name, config in topics.items():
            check(name not in result, f"重复主题 {name}")
            result[name] = {"variants": [], "domain": domain, **shadows.get(name, {}), **config}
    return result


def verified(roots, histories=None):
    sources, manifest = collect(roots)
    mapping = mappings()
    shaders = {r["alias"] for r in manifest["items"] if r["kind"] == "shader-source"}
    seen = set()
    for name, ids in mapping.items():
        check(set(ids["shaders"] + list(ids.get("partial", {}))) <= shaders, f"{name} 缺少实现")
        for s, source in sources.items():
            keys = [ids[s]] + (ids["variants"] if s == "gif" else [])
            for key in keys:
                check(key in source.docs and (s, key) not in seen, f"{name} 缺少或重复引用 {key}")
                seen.add((s, key))
            linked = set(ids["labs"]) & source.labs.keys()
            check(linked and all(ids[s] in source.labs[k][0]["links"] for k in linked),
                  f"{name} 缺少实验关联 {ids[s]}")
        check(set(ids["labs"]) <= sources["gif"].labs.keys() | sources["gkd"].labs.keys(),
              f"{name} 实验不存在")
    manifest["mapping"] = mapping
    domains.apply(sources, manifest, domains.state(DB) if histories is None else histories)
    from . import evolution, review
    review.apply(manifest, roots)
    from .diagnosis import apply_references
    apply_references(sources["gkd"], manifest)
    evolution.apply(sources["gkd"], manifest)
    from . import intake
    intake.apply(sources, manifest)
    from . import relations
    relations.project(sources["gkd"], manifest)
    parts = [manifest["inputs"], mapping, manifest["domains"]]
    if "intake" in manifest:
        parts.append(manifest["intake"])
    corrections = [r for r in manifest["items"] if r.get("local_relation") or r.get("upstream_relation")]
    if corrections or manifest["unresolved"]:
        parts.append([corrections, manifest["unresolved"], "quarantine-missing-experience-v1"])
    if manifest.get("diagnostic_references"):
        parts.append(manifest["diagnostic_references"])
    if manifest.get("reviews"):
        parts.append(manifest["reviews"])
    if manifest.get("evolution"):
        parts.append(manifest["evolution"])
    manifest["version"] = digest(packed(parts))
    return sources, manifest


@contextmanager
def publication(path, manifest):
    if path != DB:
        with replacement(path) as tmp:
            yield tmp
        return
    active = domains.ACTIVE
    old = active.read_bytes() if active.exists() else None
    data = domains.anchor(manifest)
    new = packed(dict(active=data, sha256=digest(packed(data))))
    switched = False
    try:
        with replacement(path) as tmp:
            yield tmp
            if old != new:
                with replacement(active) as staged:
                    staged.write_bytes(new)
                switched = True
    except BaseException:
        if switched:
            if old is None:
                active.unlink()
            else:
                with replacement(active) as staged:
                    staged.write_bytes(old)
        raise


def rebuild(roots, path=DB, histories=None, expected=None, recovery=None, *, intake_commit=None, evolving=False):
    before = domains.state(path)
    check(expected is None or before == expected, "领域版本已变化，请重新核对")
    sources, manifest = verified(roots, before if histories is None else histories)
    if path == DB and domains.ACTIVE.exists():
        saved = domains.saved()
        previous = saved.get("intake")
        current = manifest.get("intake")
        if intake_commit is not None:
            check(current and current["head"] == intake_commit and
                  current["count"] == (previous or {}).get("count", 0) + 1, "摄入提交与活动历史不符")
        else:
            check(previous == current, "摄入历史与活动清单不一致，禁止重建，请恢复完整事件文件")
        if not evolving:
            check(saved.get("evolution") == manifest.get("evolution"), "演进历史与活动清单不一致，禁止重建")
    if recovery is not None:
        check(domains.anchor(manifest) == recovery, "恢复结果与活动清单不一致")
    if path == DB and domains.ACTIVE.exists() and expected is None and histories is None:
        check(domains.saved()["reviews"] == manifest.get("reviews", {}), "审批链与活动清单不一致")
    for domain, history in manifest["domains"].items():
        if history != before.get(domain, []):
            check(not any(r.get("upstream_changed") for r in manifest["items"]
                          if r.get("domain_version") == history[-1]) or len(history) < len(before.get(domain, [])),
                  "激活期间来源已变化")
    result = dict(version=manifest["version"], counts=manifest["counts"], unresolved=manifest["unresolved"])
    if path.exists():
        with closing(snapshot(path)) as db:
            old = meta(db, "manifest")
            result["diff"] = diff(old, manifest)
            if old["version"] != manifest["version"] and db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='labs'").fetchone():
                check(len(old["version"]) == 64 and all(c in "0123456789abcdef" for c in old["version"]),
                      "旧版本格式错误")
                archive_labs(db, old["version"])
    with publication(path, manifest) as tmp:
        with closing(sqlite3.connect(tmp)) as db:
            db.executescript("""
                CREATE TABLE meta(key TEXT PRIMARY KEY, value BLOB);
                CREATE TABLE docs(source TEXT, id TEXT COLLATE NOCASE, row BLOB, data BLOB,
                                  PRIMARY KEY(source,id));
                CREATE INDEX docs_by_id ON docs(id);
                CREATE VIEW knowledge AS SELECT id,
                    json_extract(CAST(row AS TEXT),'$.kind') AS kind,
                    coalesce(json_extract(CAST(data AS TEXT),'$.title'),
                             json_extract(CAST(data AS TEXT),'$.name')) AS title,
                    json_extract(CAST(data AS TEXT),'$.domain') AS domain,
                    source, row AS origin, data AS body FROM docs
                    WHERE json_extract(CAST(row AS TEXT),'$.relative_path') LIKE 'knowledge/%';
                CREATE VIRTUAL TABLE search USING fts5(source UNINDEXED, id, title, body);
                CREATE TABLE edges(source TEXT, start TEXT, relation TEXT, end TEXT, row BLOB);
                CREATE TABLE lessons(id TEXT PRIMARY KEY, subject TEXT, body BLOB);
                CREATE TABLE labs(id TEXT PRIMARY KEY, row BLOB, results BLOB);
            """)
            raw = LESSONS.read_bytes()
            db.executemany("INSERT INTO lessons VALUES(?,?,?)",
                           ((key, group, packed(body)) for key, group, body in lesson_rows(raw)))
            db.execute("INSERT INTO meta VALUES('lessons',?)", (packed(digest(raw)),))
            db.execute("INSERT INTO meta VALUES('manifest',?)", (packed(manifest),))
            if all(isinstance(r, datasets.Dataset) for r in roots.values()):
                db.execute("INSERT INTO meta VALUES('datasets',?)", (packed(datasets.snapshot()[0]),))
            for s, src in sources.items():
                db.executemany("INSERT INTO labs VALUES(?,?,?)",
                               ((k, packed(r), packed(d)) for k, (r, d) in src.labs.items()))
                for key, (row, obj) in src.docs.items():
                    db.execute("INSERT INTO docs VALUES(?,?,?,?)", (s, key, packed(row), packed(obj)))
                    title = obj.get("title") or obj.get("name") or obj.get("label") or " / ".join(obj["symptoms"])
                    body = " ".join(str(obj[field]) for field in ("summary", "principle", "symptom", "intent",
                                    "pattern", "statement", "hypothesis", "gkus", "gku_ids", "gku", "topics",
                                    "example_request", "tags", "question") if field in obj)
                    db.execute("INSERT INTO search VALUES(?,?,?,?)", (s, key, title, body))
                db.executemany("INSERT INTO edges VALUES(?,?,?,?,?)",
                               ((s, *k, packed(v)) for k, v in src.edges.items()))
            db.commit()
            check(db.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "SQLite 完整性检查失败")
            for topic in manifest["mapping"]:
                lookup(db, manifest, topic)
        for s, src in sources.items():
            for rel, sha in src.files.items():
                check(digest((src.root / rel).read_bytes()) == sha, f"构建时来源变化 {s}:{rel}")
        if any(isinstance(r, datasets.Dataset) for r in roots.values()):
            datasets.unchanged()
        from . import intake
        check(intake.history()[1] == manifest.get("intake", {}).get("head"), "构建时摄入记录发生变化")
        check(mappings() == manifest["mapping"], "构建时映射已变化")
        check(domains.state(path) == before, "构建时活动版本已变化")
        for name, history in {**before, **manifest["domains"]}.items():
            domains.load(name, history[-1])
    return result


def record(db, key, source=None):
    if source is None:
        hits = db.execute("SELECT row,data FROM docs WHERE id=?", (key,)).fetchall()
    else:
        hits = db.execute("SELECT row,data FROM docs WHERE source=? AND id=?", (source, key)).fetchall()
    check(hits, f"未找到知识 {key}")
    check(len(hits) == 1, f"ID 重名，请指定来源 {[json.loads(r)['source'] + ':' + key for r, _ in hits]}")
    row, data = hits[0]
    return dict(origin=json.loads(row), data=json.loads(data))


def lookup(db, manifest, query):
    prefix, sep, key = query.partition(":")
    source, key = (prefix.lower(), key) if sep else (None, query)
    if source == "mind" and key.startswith("gkd:"):
        source, key = key.split(":", 1)
    if source == "gkd" and key.startswith("COURSE:"):
        key = key.removeprefix("COURSE:")
    # Course IDs such as GAMES202-Final have case-sensitive suffixes.
    if not source or not db.execute("SELECT 1 FROM docs WHERE source=? AND id=?", (source, key)).fetchone():
        key = key.upper()
    mappings = manifest["mapping"]
    topic = key.removeprefix("TOPIC-") if not source else None
    if topic in mappings:
        primary = record(db, mappings[topic]["gif"], "gif")
    else:
        primary = record(db, key, source)
        origin = primary["origin"]
        topic = next((t for t, ids in mappings.items()
                      if origin["record_id"] == ids.get(origin["source"]) or
                      (origin["source"] == "gif" and origin["record_id"] in ids["variants"])), None)
    if not topic:
        return dict(primary=primary, review=primary["origin"].get("review_status", "unreviewed"))
    ids = mappings[topic]
    algorithm = record(db, ids["gif"], "gif")["data"]
    unit = record(db, ids["gkd"], "gkd")["data"]
    labs = [r for r in manifest["items"] if r["kind"] == "lab" and r["record_id"] in ids["labs"]]
    shaders = {r["alias"]: r for r in manifest["items"] if r["kind"] == "shader-source"}
    implementations = [dict(shaders[k], coverage="参考源码，未复测") for k in ids["shaders"]]
    for item in implementations:
        code = manifest.get("shader_overrides", {}).get(item["alias"])
        if code:
            item.update(coverage="本地修订源码，独立审核待完成", code=code,
                        upstream_sha256=item["sha256"], sha256=digest(code.encode()))
    state = manifest.get("reviews", {}).get(ids["domain"], {}).get("status", "candidate")
    if state in ("rejected", "revoked"):
        return dict(topic="TOPIC-" + topic, review=state, withheld=True)
    variants = {"gif": "高度相关 Smith GGX", "gkd": "可分离 Schlick-GGX，直接光 k=(r+1)²/8"} if topic == "GGX" else {}
    return dict(topic="TOPIC-" + topic, implementation_variants=variants, primary=primary, members=ids, review=state,
                domain_version=manifest.get("domains", {}).get(ids["domain"], ["upstream"])[-1],
                partial_implementations=[dict(shaders[k], coverage=v) for k, v in ids.get("partial", {}).items()],
                summary=algorithm["summary"], complexity=algorithm["complexity"],
                constraints=unit["failure_boundaries"], cpu=unit["implementation"]["cpu"],
                implementations=implementations,
                levels={"gif.verification_status": algorithm["verification_status"],
                        "gkd.level": unit["level"], "gkd.verification.level": unit["verification"]["level"],
                        "gkd.status": unit["status"]},
                experiments=labs, performance="缺少目标设备实测。需补测设备、分辨率、API、场景和质量配置。")


def trace(db, query, depth=2, rel="", direction="both"):
    from collections import defaultdict, deque
    check(1 <= depth <= 32, "图谱深度应在 1 至 32 之间")
    prefix, sep, key = query.partition(":")
    source = prefix.lower() if sep and prefix.lower() in ("gif", "gkd", "mind") else None
    if not source:
        key = query
    matches = db.execute("""
        SELECT source,id FROM (
            SELECT source,id FROM docs UNION SELECT source,start FROM edges
            UNION SELECT source,end FROM edges WHERE NOT (source='mind' AND end LIKE 'gkd:%')
        ) WHERE id=? COLLATE NOCASE AND (? IS NULL OR source=?)
    """, (key, source, source)).fetchall()
    check(len(matches) == 1, f"图谱节点不存在或重名，请指定来源与完整 ID {query}")
    source, key = matches[0]
    relations = {r.strip().lower() for r in rel.split(",") if r.strip()}
    outgoing, incoming = defaultdict(list), defaultdict(list)
    edges = []
    for a, r, b, raw in db.execute("SELECT start,relation,end,row FROM edges WHERE source=? ORDER BY rowid",
                                   (source,)):
        if relations and r.lower() not in relations:
            continue
        if direction != "in":
            outgoing[a].append((r + " ->", b))
        if direction != "out":
            incoming[b].append((r + " <-", a))
        if (a == key and direction != "in") or (b == key and direction != "out"):
            edges.append(dict(start=a, relation=r, end=b, origin=json.loads(raw)))
    seen, paths, queue = {key}, [], deque([(key, [])])
    while queue:
        node, path = queue.popleft()
        for label, other in outgoing[node] + incoming[node]:
            if other in seen:
                continue
            seen.add(other)
            step = path + [[node, label, other]]
            paths.append(step)
            if len(step) < depth:
                queue.append((other, step))
    return dict(source=source, node=key, edges=edges, paths=paths)

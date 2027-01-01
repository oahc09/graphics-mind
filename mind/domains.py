"""Immutable domain candidates. Active pointers are mirrored to a recovery manifest."""
import json
import re
from contextlib import closing

from migration.sources import HOME, check, digest, packed

VERSIONS = HOME / "knowledge" / "versions"


ACTIVE = HOME / "knowledge/active.json"


def anchor(m):
    data = dict(version=m["version"], domains=m["domains"], reviews=m.get("reviews", {}))
    for name in ("intake", "evolution"):
        if name in m:
            data[name] = m[name]
    return data


def saved():
    raw = json.loads(ACTIVE.read_bytes())
    data = raw["active"]
    check(digest(packed(data)) == raw["sha256"], "活动版本清单损坏")
    return data


def state(path):
    from .index import snapshot, meta, DB
    active = saved() if path == DB and ACTIVE.exists() else None
    if not path.exists():
        return active["domains"] if active else {}
    with closing(snapshot(path)) as db:
        m = meta(db, "manifest")
        check(active is None or active == anchor(m), "索引与活动清单不一致，请核对后执行 workspace recover")
        return m["domains"]


def candidate(domain, sources, manifest):
    topics = {name: ids for name, ids in manifest["mapping"].items() if ids["domain"] == domain}
    check(topics, f"未知领域 {domain}")
    records = {}
    for name, ids in topics.items():
        for source in ("gif", "gkd"):
            src = sources[source]
            for key in [ids[source]] + (ids["variants"] if source == "gif" else []):
                row, body = src.docs[key]
                records[source + ":" + key] = dict(origin=row, body=body)
    lab_ids = {lab for ids in topics.values() for lab in ids["labs"]}
    shaders = {k for ids in topics.values() for k in ids["shaders"] + list(ids.get("partial", {}))}
    evidence = [r for r in manifest["items"] if (r["kind"] == "lab" and r["record_id"] in lab_ids)
                or (r["kind"] == "shader-source" and r["alias"] in shaders)]
    return dict(domain=domain, review="candidate", mapping=topics, records=records, evidence=evidence)


def location(domain, version):
    check(re.fullmatch("[a-z0-9-]+", domain) and re.fullmatch("[0-9a-f]{64}", version), "领域或版本格式无效")
    path = VERSIONS / domain / (version + ".json")
    check(path.resolve().is_relative_to(HOME), "版本路径越界")
    return path


def load(domain, version):
    path = location(domain, version)
    data = path.read_bytes()
    check(digest(data) == version, f"{domain} 本地版本已修改，保留现场并停止切换")
    obj = json.loads(data)
    check(obj["domain"] == domain and obj["review"] == "candidate", "候选归属异常")
    return obj


EDITABLE = {"title", "name", "summary", "problem", "principle", "derivation", "pseudocode", "algorithm", "required_measurements", "complexity", "numerical_analysis", "implementation", "verification"}


def changes(old, new):
    result = {}
    for key in sorted(old["records"].keys() | new["records"].keys()):
        a = old["records"].get(key, {}).get("body", {})
        b = new["records"].get(key, {}).get("body", {})
        fields = {f: dict(before=a.get(f), after=b.get(f)) for f in sorted(a.keys() | b.keys())
                  if f not in a or f not in b or a[f] != b[f]}
        if fields:
            result[key] = fields
    if old.get("shader_overrides") != new.get("shader_overrides"):
        result["shader_overrides"] = {k: dict(before=old.get("shader_overrides", {}).get(k),
                                              after=new.get("shader_overrides", {}).get(k))
                                      for k in old.get("shader_overrides", {}).keys() | new.get("shader_overrides", {}).keys()
                                      if old.get("shader_overrides", {}).get(k) != new.get("shader_overrides", {}).get(k)}
    return result


def revise(domain, parent, patch, upstream):
    from .review import ledger
    check(ledger(domain, parent)[1]["status"] in ("submitted", "rejected", "revoked", "promoted", "candidate"), "已批准版本请先完成晋升")
    obj = load(domain, parent)
    check(obj.get("upstream", parent) == digest(packed(upstream)), "上游已变化，请先核对差异")
    check(isinstance(patch, dict) and patch, "修订文件须为非空对象")
    for key, fields in patch.items():
        if key == "shader_overrides":
            aliases = {r["alias"] for r in obj["evidence"] if r["kind"] == "shader-source"}
            check(isinstance(fields, dict) and fields and fields.keys() <= aliases, "未知着色器")
            for alias, code in fields.items():
                check(isinstance(code, str) and code.startswith("#version ") and "void main(" in code,
                      "需要完整 GLSL 源码")
                check(obj.get(key, {}).get(alias) != code, "着色器没有变化")
                obj.setdefault(key, {})[alias] = code
            continue
        check(key in obj["records"] and isinstance(fields, dict) and fields, f"修订目标无效 {key}")
        body = obj["records"][key]["body"]
        for field, value in fields.items():
            old = body.get(field)
            valid = (isinstance(old, str) and isinstance(value, str) and value.strip()
                     or isinstance(old, list) and isinstance(value, list) and old and value
                     and all(type(x) is type(old[0]) for x in value) and len(value) == len(old)
                     and all(isinstance(x, str) and x.strip() or isinstance(x, dict) and x.keys() == y.keys()
                             and all(type(x[k]) is type(y[k]) for k in x) for x, y in zip(value, old))
                     or isinstance(old, dict) and isinstance(value, dict) and value.keys() == old.keys()
                     and all(isinstance(v, str) and v.strip() for v in value.values()))
            check(field in EDITABLE and valid, f"不能修订字段 {key}.{field}")
            if field == "verification":
                check(all(old[k] == value[k] for k in old if k != "description"), "不得修改验证等级或测试标识")
            check(body[field] != value, f"字段没有变化 {key}.{field}")
            body[field] = value
    obj.update(parent=parent, patch=patch, upstream=digest(packed(upstream)))
    return obj


def verify_candidate(domain, saved, upstream):
    expected = upstream
    if "parent" in saved:
        expected = revise(domain, saved["parent"], saved["patch"], upstream)
    check(expected == saved, "候选与当前来源不符，请重新生成并复核")


def apply(sources, manifest, histories):
    for domain, history in histories.items():
        version = history[-1]
        for pos, revision in enumerate(history):
            saved = load(domain, revision)
            if "parent" in saved:
                check(pos > 0 and history[pos-1] == saved["parent"], "修订基线与历史不一致")
        live = candidate(domain, sources, manifest)
        check(saved["mapping"] == live["mapping"] and saved["evidence"] == live["evidence"],
              f"{domain} 映射或证据已变化，需重新生成候选或回退")
        check(saved["records"].keys() == live["records"].keys(), "版本记录集合不一致")
        if saved.get("shader_overrides"):
            manifest.setdefault("shader_overrides", {}).update(saved["shader_overrides"])
        for name, item in saved["records"].items():
            source, key = name.split(":", 1)
            row, _ = sources[source].docs[key]
            check(item["body"]["id"] == key, f"候选 ID 不符 {key}")
            if "parent" in saved:
                row.update(revision_parent=saved["parent"], body_sha256=digest(packed(item["body"])))
            row.update(disposition="candidate", domain_version=version,
                       upstream_changed=item["origin"]["sha256"] != row["sha256"],
                       upstream_sha256=row["sha256"], sha256=item["origin"]["sha256"])
            sources[source].docs[key] = row, item["body"]
    manifest["domains"] = histories


def manage(action, domain, version, roots, patch=None):
    from . import index
    from .review import ledger
    check((patch is not None) == (action == "revise"), "仅 revise 需要 --patch 文件")
    histories = state(index.DB)
    if action == "status":
        return dict(domains=histories, review={name: ledger(name, history[-1])[1]["status"]
                                               for name, history in histories.items()})
    check(domain, "请指定领域")
    history = histories.get(domain, [])
    active = load(domain, history[-1]) if history else None
    promoted = history and ledger(domain, history[-1])[1]["status"] == "promoted"
    if action == "rollback":
        check(history, "当前领域没有可回退的版本")
        check(not promoted, "已晋升版本需先撤销晋升")
        new = history[:-1]
    else:
        sources, manifest = index.verified(roots, {})
        obj = candidate(domain, sources, manifest)
        if action == "diff":
            check(history, "当前领域尚未激活")
            target = load(domain, version) if version else obj
            return dict(domain=domain, base=history[-1], target=version or "upstream",
                        changes=changes(active, target), mapping_changed=active["mapping"] != target["mapping"],
                        evidence_changed=active["evidence"] != target["evidence"],
                        upstream_changed=active.get("upstream", history[-1]) != digest(packed(obj)))
        if action == "revise":
            check(history and version == history[-1], "请指定活动版本作为修订基线")
            obj = revise(domain, version, json.loads(patch.read_text(encoding="utf-8-sig")), obj)
        data = packed(obj)
        current = digest(data)
        if action in ("stage", "revise"):
            path = location(domain, current)
            if path.exists():
                load(domain, current)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("xb") as stream:
                    stream.write(data)
            return dict(domain=domain, version=current, path=path.relative_to(HOME).as_posix(),
                        topics=list(obj["mapping"]), records=len(obj["records"]), review="candidate",
                        changes=changes(active, obj) if active else {})
        check(version, "请指定候选版本")
        proposed = load(domain, version)
        if "parent" in proposed:
            check(history and proposed["parent"] == history[-1], "修订基线已变化")
        else:
            check(not promoted and not (active and "parent" in active), "禁止用上游版本覆盖本地接管记录")
        verify_candidate(domain, proposed, obj)
        new = history if history and history[-1] == version else history + [version]
    updated = dict(histories)
    if new:
        updated[domain] = new
    else:
        updated.pop(domain)
    result = index.rebuild(roots, histories=updated, expected=histories)
    return dict(action=action, domain=domain, current=new[-1] if new else "upstream",
                review=ledger(domain, new[-1])[1]["status"] if new else "upstream", version=result["version"])

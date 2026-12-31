"""Canonical records and lossless projections for historical evidence.

Only this adapter needs to know the old concept field names, edge layouts
and duplicated course registries. Keep JSON key order for signed input hashes.
"""
from collections import defaultdict
from copy import deepcopy

EDGE_FILES = {
    "graph/relationships.json": "relations",
    "graph/edges.json": "relations",
    "graph/explicit-relationships.json": "annotations",
}
UNITS = {"lectures": "lecture", "homeworks": "homework"}


def normalize(group, row, groups):
    path = row["path"]
    data = row.pop("data")
    if group == "concepts":
        keys = ("id", "kind", "title", "domain") if row["source"] == "gif" else ("id", "name", "domain")
        row["positions"] = [list(data).index(k) for k in keys]
        groups[group].append(dict(id=data["id"], kind=data.get("kind", "gku"),
                                  title=data.get("title", data.get("name")), domain=data["domain"],
                                  fields={k:v for k,v in data.items() if k not in keys}, origin=row))
        return
    if path in EDGE_FILES:
        edges = data.pop("edges") if isinstance(data, dict) else data
        for e in edges:
            record = {"source": row["source"], "from": e["source"],
                      "relation": e.get("rel", e.get("type")), "to": e["target"]}
            if "note" in e or "evidence" in e:
                record["evidence"] = e.get("note", e.get("evidence"))
            groups[EDGE_FILES[path]].append(record)
        data = data if isinstance(data, dict) else None
    if path == "registry/courses.json":
        groups["courses"].extend(data.pop("courses"))
    if group == "courses":
        filename = path.split("/")[-1]
        if filename == "mapping.json":
            data = list(data["gku_to_lectures"])
        elif filename == "manifest.json":
            data = [k for k in data if k not in UNITS]
        else:
            for unit in data:
                groups["lessons"].append(dict(kind=UNITS[filename[:-5]], fields=unit))
            data = None
        group = "course-layouts"
    if path in ("registry/lectures.json", "registry/homeworks.json"):
        data.pop(path.split("/")[1][:-5])
    groups[group].append(dict(row, data=data))


def concept_body(item):
    origin = item["origin"]
    values = {"id": item["id"], "domain": item["domain"]}
    if origin["source"] == "gif":
        values = {"id": item["id"], "kind": item["kind"], "title": item["title"], "domain": item["domain"]}
    else:
        if item["kind"] != "gku":
            raise ValueError(f"无效知识单元 {item['id']}")
        values = {"id": item["id"], "name": item["title"], "domain": item["domain"]}
    fields = list(item["fields"].items())
    if values.keys() & item["fields"].keys():
        raise ValueError("正文重复定义公共字段")
    for pos, pair in sorted(zip(origin["positions"], values.items(), strict=True)):
        fields.insert(pos, pair)
    return deepcopy(dict(fields))


def project(groups):
    for item in groups.pop("concepts"):
        yield "concepts", dict(item["origin"], data=concept_body(item))
    edges = defaultdict(list)
    for group in ("relations", "annotations"):
        for e in groups.pop(group):
            key = (group, e["source"])
            if e["source"] == "gif":
                edge = dict(source=e["from"], rel=e["relation"], target=e["to"])
                if "evidence" in e:
                    edge["note"] = e["evidence"]
            else:
                edge = dict(source=e["from"], target=e["to"], type=e["relation"], evidence=e["evidence"])
            edges[key].append(edge)

    courses = groups.pop("courses")
    by_id = {c["id"]: c for c in courses}
    units = defaultdict(list)
    for unit in groups.pop("lessons"):
        row = unit["fields"]
        if row["course"] not in by_id or unit["kind"] not in UNITS.values():
            raise ValueError(f"无效课程引用 {row['id']}")
        units[row["course"], unit["kind"]].append(row)
    for layout in groups.pop("course-layouts"):
        _, course, filename = layout["path"].split("/")
        data = layout["data"]
        if filename == "mapping.json":
            links = {kind+"_to_gku": {r["id"]:r["gku_ids"] for r in units[course,kind]}
                     for kind in UNITS.values()}
            inverse = dict((k, []) for k in data)
            for key, refs in links["lecture_to_gku"].items():
                for ref in refs:
                    inverse.setdefault(ref, []).append(key)
            data = dict(course=course, **links, gku_to_lectures=inverse)
        elif filename == "manifest.json":
            data = {k: by_id[course][k] for k in data}
            data.update({key: units[course,kind] for key,kind in UNITS.items()})
        else:
            data = units[course,UNITS[filename[:-5]]]
        yield "courses", dict(layout, data=data)
    for group, rows in groups.items():
        for row in rows:
            path, data = row["path"], row["data"]
            if path in EDGE_FILES:
                records = edges.pop((EDGE_FILES[path], row["source"]))
                data = dict(data, edges=records) if data is not None else records
            if path == "registry/courses.json":
                data = dict(data, courses=courses)
            for key,kind in UNITS.items():
                if path == "registry/" + key + ".json":
                    data = {**data, key:[r for c in courses for r in units[c["id"],kind]]}
            yield group, dict(row, data=data)
    if edges:
        raise ValueError("缺少关系来源定义")

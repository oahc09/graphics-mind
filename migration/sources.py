"""Read only structured files. Never import either project's runtime."""
import hashlib
import json
from pathlib import Path

from .datasets import Dataset, snapshot, ROOT, GROUPS
from .native import concept_body

HOME = Path(__file__).resolve().parents[1]
DEFAULTS = {s: Dataset(s) for s in ("gif", "gkd")}
RESTORE = "请恢复 knowledge/datasets 后执行 workspace init，或使用 --demo index rebuild"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def missing(roots):
    result = {}
    for name, root in roots.items():
        if isinstance(root, Dataset):
            absent = [key for key in sorted(GROUPS) if not (ROOT / (key + ".jsonl")).is_file()]
            if absent:
                result[name] = absent
            continue
        entry = root / "tools" / (name + ".py")
        paths = [] if entry.is_file() else [str(entry)]
        if not (root / "knowledge").is_dir():
            paths.append(str(root / "knowledge"))
        if paths:
            result[name] = paths
    return result


def digest(data):
    return hashlib.sha256(data).hexdigest()


def packed(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()


class Source:
    def __init__(self, name, root):
        self.name, self.root = name, root.resolve()
        self.files, self.docs, self.edges, self.items = {}, {}, {}, []
        self.path = ""

    def read(self, path, binary=False):
        self.path = str(path)
        f = (self.root / path).resolve()
        check(f.is_relative_to(self.root), f"越界引用 {path}")
        data = f.read_bytes()
        self.files[self.path] = digest(data)
        return data if binary else json.loads(data.decode("utf-8-sig"))

    def item(self, key, kind, pos=None, **extra):
        row = dict(source=self.name, relative_path=self.path, record_id=key,
                   kind=kind, sha256=self.files[self.path], disposition="reference", **extra)
        if pos is not None:
            row["position"] = pos
        self.items.append(row)
        return row

    def knowledge(self):
        if isinstance(self.root, Dataset):
            for item in snapshot()[1]["concepts"]:
                origin = item["origin"]
                if origin["source"] != self.name:
                    continue
                key = item["id"]
                check(key not in self.docs and item["title"] and key == Path(origin["path"]).stem,
                      f"重复 ID、缺少标题或路径不匹配 {key}")
                self.read(origin["path"], binary=True)
                self.docs[key] = (self.item(key, item["kind"]), concept_body(item))
            check(self.docs, "缺少知识记录")
            return
        gif = self.name == "gif"
        for f in sorted(self.root.glob("knowledge/**/*.json" if gif else "knowledge/D*/GKU-*.json")):
            rel = f.relative_to(self.root)
            if gif and set(rel.parts[:-1]) & {"index", "results", "__pycache__"}:
                continue
            raw = self.read(rel.as_posix())
            many = gif and isinstance(raw, list)
            for i, d in enumerate(raw if many else [raw]):
                key = d["id"]
                check(key not in self.docs, f"重复 ID {key}")
                check(many or key == f.stem, f"ID 与文件名不符 {key}")
                check(d["title" if gif else "name"], f"缺少标题 {key}")
                row = self.item(key, d["kind"] if gif else "gku", i if many else None)
                self.docs[key] = (row, d)
        check(self.docs, "knowledge 未发现正文")

    def graph(self):
        gif = self.name == "gif"
        if gif:
            reg = self.read("graph/id-registry.json")
            ids = set(reg["ids"])
            check(len(ids) == reg["count"], "注册表数量不符")
            for key, (row, _) in self.docs.items():
                check(reg["ids"][key]["path"] == row["relative_path"], f"路径不符 {key}")
            edges = self.read("graph/relationships.json")
        else:
            reg = self.read("registry/knowledge.json")
            units = {u["id"]: u["path"] for u in reg["units"]}
            check(len(units) == len(reg["units"]) == reg["count"], "注册表数量或唯一性异常")
            paths = {k: v[0]["relative_path"] for k, v in self.docs.items()}
            check(paths == units, f"注册表与正文不符 {sorted(paths.items() ^ units.items())[:4]}")
            nodes = self.read("graph/nodes.json")
            ids = {n["id"] for n in nodes["nodes"]}
            check(len(ids) == len(nodes["nodes"]) == nodes["count"], "节点数量或唯一性异常")
            graph = self.read("graph/edges.json")
            edges = graph["edges"]
            check(len(edges) == graph["count"], "关系数量不符")
        check(self.docs.keys() <= ids, "正文缺少节点")
        for i, e in enumerate(edges):
            key = (e["source"], e.get("rel", e.get("type")), e["target"])
            check(key[0] in ids and key[2] in ids, f"悬空引用 {key}")
            check(key not in self.edges, f"重复关系 {key}")
            row = self.item(packed(key).decode(), "edge", i, evidence=e.get("note" if gif else "evidence"),
                            record_sha256=digest(packed(e)))
            self.edges[key] = row
        if gif:
            for i, e in enumerate(self.read("graph/explicit-relationships.json")):
                key = e["source"], e["rel"], e["target"]
                row = self.edges[key]
                check("explicit" not in row, f"重复显式关系 {key}")
                row["explicit"] = dict(relative_path=self.path, position=i, evidence=e.get("note"),
                                       sha256=self.files[self.path], record_sha256=digest(packed(e)))

            # BRDF definitions precede the rendering equation, photometry precedes visual perception.
            for start, end in (("G06", "G05"), ("P04", "P14")):
                old = start, "REQUIRES", end
                if old not in self.edges or (end, "REQUIRES", start) not in self.edges:
                    continue
                doc, body = self.docs[start]
                check(end in body["prerequisites"], f"先修关系与正文不符 {start}")
                body["prerequisites"].remove(end)
                body.setdefault("further_reading", []).append(end)
                doc.update(body_sha256=digest(packed(body)), local_relation="further_reading")
                row = self.edges.pop(old)
                key = start, "FURTHER_READING", end
                check(key not in self.edges, f"重复延伸阅读 {key}")
                row.update(upstream_relation="REQUIRES", record_id=packed(key).decode(),
                           evidence="本地学习顺序，反向先修改为延伸阅读")
                self.edges[key] = row

    def experiments(self):
        gif = self.name == "gif"
        self.labs = {}
        pattern = "laboratory/experiments/*/experiment.json" if gif else "reports/labs/lab-*.json"
        for path in sorted(self.root.glob(pattern)):
            lab = self.read(path.relative_to(self.root).as_posix())
            key = lab["id" if gif else "lab_id"]
            check(key == (path.parent.name if gif else path.stem.upper()) and key not in self.labs,
                  f"实验 ID 异常 {key}")
            links = lab["algorithm_ids" if gif else "gku"]
            check(set(links) <= self.docs.keys(), f"实验引用异常 {key}")
            row = self.item(key, "lab", title=lab["title"], links=links, artifacts=[], historical=True)
            if gif:
                results = self.read(lab["results_path"])
                check(results.get("lab_id", key) == key, f"结果不属于 {key}")
                row.update(result_path=self.path, result_sha256=self.files[self.path],
                           status=results["status"], environment=results.get("scope", "CPU reference"))
                images = set(lab["artifacts"]) | set(results.get("artifacts", []))
            else:
                results = lab
                images = set(lab.get("evidence", [])) | set(lab.get("images", {}).values())
                row.update(status="passed" if lab["ok"] else "failed", environment="GKD reference")
            row["recorded_at"] = lab.get("executed_at") or lab.get("generated_at_utc")
            for img in sorted(images):
                self.read(img, binary=True)
                row["artifacts"].append(dict(path=img, sha256=self.files[img]))
            self.labs[key] = row, dict(metrics=results.get("metrics", {}), checks=results.get("checks", {}),
                                       question=lab.get("question") or lab.get("description"))
        check(self.labs, "实验目录为空")
        folder = "implementations" if gif else "shaders"
        for path in sorted((self.root / folder).glob("*/*")):
            if path.parent.name in ("glsl", "wgsl") and path.suffix in (".glsl", ".frag", ".vert", ".comp", ".wgsl"):
                shader = path.relative_to(self.root).as_posix()
                self.read(shader, binary=True)
                self.item(shader, "shader-source", alias=self.name + ":" + path.name)

    def diagnoses(self):
        self.unresolved = []
        if self.name == "gif":
            return
        for f in sorted(self.root.glob("experience/exp-*.json")):
            d = self.read(f.relative_to(self.root).as_posix())
            key = d["id"]
            check(key not in self.docs and key.lower() == f.stem, f"经验 ID 异常 {key}")
            self.docs[key] = (self.item(key, "experience"), d)
        data = self.read("diagnosis/rules.json")
        check(data["count"] == len(data["rules"]), "诊断数量不符")
        for i, rule in enumerate(data["rules"]):
            key = rule["id"]
            check(key not in self.docs and rule["symptoms"] and rule["causes"], f"诊断规则异常 {key}")
            for cause in rule["causes"]:
                check(set(cause.get("gku", [])) <= self.docs.keys(), f"诊断引用无效 {key}")
                exp = cause.get("experience")
                if exp and exp not in self.docs:
                    warning = dict(source=self.name, rule=key, missing=exp)
                    if warning not in self.unresolved:
                        self.unresolved.append(warning)
                    cause["unresolved_experience"] = cause.pop("experience")
            row = self.item(key, "diagnosis", i, record_sha256=digest(packed(rule)))
            self.docs[key] = (row, rule)

    def decisions(self):
        if self.name == "gif":
            for path in sorted(self.root.glob("decision/DEC-*.json")):
                d = self.read(path.relative_to(self.root).as_posix())
                key = d["id"]
                check(key == path.stem and key not in self.docs, f"决策 ID 异常 {key}")
                check(all(c["id"] in self.docs for c in d["candidates"]), f"算法引用缺失 {key}")
                self.docs[key] = self.item(key, "decision"), d
        else:
            data = self.read("decision/rules.json")
            check(data["count"] == len(data["rules"]), "选型规则数量不符")
            for i, rule in enumerate(data["rules"]):
                key = rule["id"]
                check(key not in self.docs and rule["intents"] and rule["candidates"], f"决策规则异常 {key}")
                for candidate in rule["candidates"]:
                    check(set(candidate["gku"]) <= self.docs.keys(), f"决策引用缺失 {key}")
                row = self.item(key, "decision", i, record_sha256=digest(packed(rule)))
                self.docs[key] = row, rule

    def load(self):
        from . import library
        try:
            self.knowledge()
            self.graph()
            self.knowledge_count = len(self.docs)
            self.diagnoses()
            self.decisions()
            self.experiments()
            library.load(self)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            raise ValueError(f"{self.name}:{self.path} {exc}") from exc


def collect(roots):
    from .coverage import compute
    absent = missing(roots)
    check(not absent, f"缺少来源 {absent}，{RESTORE}")
    sources = {s: Source(s, r) for s, r in roots.items()}
    for src in sources.values():
        src.load()
    coverage = compute(sources["gkd"])
    items = sorted((r for src in sources.values() for r in src.items),
                   key=lambda r: (r["source"], r["record_id"]))
    counts = {s: dict(knowledge=v.knowledge_count, edges=len(v.edges), labs=len(v.labs),
                      library=dict(v.library_counts),
                      decisions=sum(row["kind"] == "decision" for row, _ in v.docs.values()),
                      diagnoses=sum(row["kind"] in ("diagnosis", "failure-pattern") for row, _ in v.docs.values()))
              for s, v in sources.items()}
    counts["gkd"]["experience"] = sum(row["kind"] == "experience" for row, _ in sources["gkd"].docs.values())
    counts["gif"]["algorithms"] = sum(r["relative_path"].startswith("knowledge/algorithms/")
                                      for r, _ in sources["gif"].docs.values())
    inputs = {s: v.files for s, v in sources.items()}
    return sources, dict(counts=counts, inputs=inputs, items=items, version=digest(packed(inputs)),
                         unresolved=sources["gkd"].unresolved, coverage=coverage)

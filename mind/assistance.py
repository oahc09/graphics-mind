"""Route questions and score the original offline fixture against a staged snapshot."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from migration.sources import check, digest, packed
from . import adapters

ENTRIES = {"concept": "knowledge search", "derive": "knowledge get",
           "implement": "algorithm search", "debug": "diagnose", "select": "recommend",
           "optimize": "recommend", "compose": "knowledge dependencies",
           "migrate": "adapter", "evolve": "evolution propose / review (开发工作区)"}

SCRIPT = """
import json, os, sys
sys.path.insert(0, os.getcwd())
from gkd.assist import assist
from ranking import install
query = json.load(sys.stdin)
install(query.get("intent"))
if query:
    result = assist(**query)
    if result["intent"] == "compose":
        from gkd.registry import load_json
        for evidence, hit in zip(result["evidence"], result["matches"]):
            evidence["failure_boundaries"] = load_json(hit["path"])["failure_boundaries"]
else:
    from gkd import capability
    result = capability.run_capability_benchmark()
    routes = []
    for item in capability.load_testset()["items"]:
        answer = assist(item["question"])
        ids = [h["id"] for h in answer["matches"]]
        expected = item.get("expected_gku")
        routes.append(dict(id=item["id"], intent=answer["intent"], matches=ids,
                           hit=bool(set(ids).intersection(expected)) if expected else None))
    result["routing"] = routes
print(json.dumps(result))
"""


def execute(db, manifest, root, args=None):
    query = {}
    if args:
        query = dict(query=args.question, intent=args.intent,
                     device="unknown" if args.device == "unspecified" else args.device)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp).resolve()
        _, revision = adapters.prepare(work, db, root)
        ranking = Path(__file__).with_name("ranking.py").read_bytes()
        (work / "ranking.py").write_bytes(ranking)
        revision = digest(packed([revision, digest(ranking)]))
        if not args:
            from .workspace import read
            inputs = {}
            for name in adapters.ASSESSMENT:
                target = work / name
                target.parent.mkdir(exist_ok=True)
                data = read(root, name)
                inputs[name] = digest(data)
                target.write_bytes(data)
        proc = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", "-c", SCRIPT],
                              cwd=work, input=packed(query), capture_output=True, timeout=120)
        check(proc.returncode == 0, proc.stderr.decode("utf8", "replace")[-600:])
        result = json.loads(proc.stdout)
    result.update(version=manifest["version"], router_revision=revision)
    if not args:
        check(result["items"], "能力题库为空")
        hits = [r for r in result["routing"] if r["hit"] is not None]
        check(len(hits) == result["retrieval"]["eligible_items"] and len(hits) >= 22
              and sum(r["hit"] for r in hits) == result["retrieval"]["top3_hit"]
              and sum(r["hit"] for r in hits) / len(hits) >= 20 / 22, "检索结果不一致或低于 20/22 基线")
        result["inputs"] = inputs
        return result
    result["legacy"] = {k: result.pop(k) for k in ("entry", "workflow")}
    result["entry"] = ENTRIES[result["intent"]]
    for diagnosis in result.get("diagnosis", []):
        missing = {w["missing"] for w in manifest["unresolved"] if w["rule"] == diagnosis["rule_id"]}
        for cause in diagnosis["causes"]:
            if cause.get("experience") in missing:
                cause["unresolved_experience"] = cause.pop("experience")
    return result

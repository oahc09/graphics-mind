"""Local, evidence-bound audit trail for a domain snapshot. No identity provider."""
from datetime import datetime, timezone
import json
import re
from contextlib import closing

from migration.sources import HOME, check, digest, packed
from . import domains, index, runner

ROOT = HOME / "knowledge/reviews"
NEXT = {"submit": ("candidate", "submitted"), "approve": ("submitted", "approved"),
        "reject": ("submitted", "rejected"), "promote": ("approved", "promoted"),
        "revoke": ("promoted", "revoked")}


def evidence(snapshot, roots, signed=None):
    version = runner.current_runtime(roots)
    report = json.loads((HOME / "reports/cpu-acceptance.json").read_bytes())
    runs = {r["key"]: r for r in report["runs"] if r["kind"] == "lab"}
    proof = {}
    for r in snapshot["evidence"]:
        if r["kind"] != "lab":
            continue
        key = r["record_id"]
        check(key in runs, f"缺少复跑证据 {key}")
        item = runs[key]
        run = runner.read_run(item["run_id"], "lab")
        runner.verify_run(run, report, version, fresh=signed is None)
        path = runner.RUNS / item["run_id"] / "record.json"
        check(run["key"] == key and run["source"] == r["source"] and run["status"] == "passed"
              and not run.get("blockers") and digest(path.read_bytes()) == item["sha256"], f"复跑记录异常 {key}")
        comparison = runner.compare_lab(item["run_id"])
        check(comparison["checks_equal"] and not comparison["changed_metrics"]
              and not comparison["changed_artifacts"], f"复跑结果与历史不一致 {key}")
        baseline, _ = index.run_baseline(run)
        check(baseline == r, f"证据对应的实验版本不同 {key}")
        proof[key] = dict(run_id=item["run_id"], sha256=item["sha256"])
        if signed is not None and proof[key] != signed[key]:
            # A fresh rerun may replace the report, never the evidence signed by the reviewer.
            original = runner.read_run(signed[key]["run_id"], "lab")
            runner.verify_run(original, dict(runtime=version, index_version=original["index_version"]), version)
            check(digest(packed(original)) == signed[key]["sha256"]
                  and all(original.get(k) == run.get(k) for k in
                          ("key", "source", "runtime", "status", "checks", "metrics", "blockers"))
                  and index.run_baseline(original)[0] == r, f"已审核证据与复跑不匹配 {key}")
            prior = runner.compare_lab(original["run_id"])
            check(not prior["changed_artifacts"], f"已审核图像不匹配 {key}")
            proof[key] = signed[key]
    check(proof, "没有可用实验依据")
    return proof


def transition(state, event):
    action = event["action"]
    expected, status = NEXT[action]
    prior = state["status"]
    if action == "submit":
        check(prior in ("candidate", "revoked"), "不能重复提交")
        state = dict(proposer=event["actor"], proof=event["proof"])
    else:
        check(prior == expected, f"当前状态 {prior} 不允许 {action}")
        if action in ("approve", "reject", "promote"):
            check(event["actor"].casefold() != state["proposer"].casefold(), "提案者不能自行审核或晋升")
        if action == "approve":
            state["reviewer"] = event["actor"]
    return dict(state, status=status, last=digest(packed(event)))


def ledger(domain, version):
    domains.location(domain, version)
    folder = ROOT / domain / version
    check(folder.resolve().is_relative_to(HOME), "审核目录越界")
    state = dict(status="candidate", last=None)
    events = []
    for i, file in enumerate(sorted(folder.glob("*.json")), 1):
        raw = file.read_bytes()
        event = json.loads(raw)
        check(file.name == f"{i:06d}-{digest(raw)}.json" and raw == packed(event)
              and event["version"] == version and event["domain"] == domain
              and event["parent"] == state["last"], "审核记录已变化或缺失")
        state = transition(state, event)
        events.append(event)
    return folder, state, events


def statuses(manifest):
    return {d: manifest.get("reviews", {}).get(d, {}).get("status", "candidate")
            for d in sorted({m["domain"] for m in manifest["mapping"].values()})}


def blocked(manifest):
    return [k for k, v in statuses(manifest).items() if v in ("rejected", "revoked")]


def apply(manifest, roots):
    reviews = {}
    for domain, history in manifest["domains"].items():
        version = history[-1]
        _, state, events = ledger(domain, version)
        if not events:
            continue
        if state["status"] == "promoted":
            check(evidence(domains.load(domain, version), roots, state["proof"]) == state["proof"], "晋升依据发生变化")
        reviews[domain] = dict(status=state["status"], version=version, last=state["last"])
        for row in manifest["items"]:
            if row.get("domain_version") == version:
                row["review_status"] = state["status"]
                if state["status"] == "promoted":
                    row["disposition"] = "promoted"
    if reviews:
        manifest["reviews"] = reviews


def manage(args, roots):
    histories = domains.state(index.DB)
    domain = args.domain
    check(domain in histories, "领域尚未激活")
    version = histories[domain][-1]
    folder, state, events = ledger(domain, version)
    with closing(index.snapshot()) as db:
        current = index.meta(db, "manifest").get("reviews", {}).get(domain, {})
    check(current.get("last") == state["last"], "审核记录与活动索引不一致，请核对事件文件")
    if args.action == "status":
        return dict(domain=domain, version=version, state=state, events=events)
    check(args.version == version, "请指定当前完整领域版本")
    actor, note = args.actor.strip(), args.note.strip()
    check(actor and note, "审核操作需提供操作人和说明")
    snapshot = domains.load(domain, version)
    event = dict(action=args.action, domain=domain, version=version, actor=actor, note=note,
                 utc=datetime.now(timezone.utc).isoformat(), parent=state["last"])
    if args.action == "submit":
        event["proof"] = evidence(snapshot, roots)
    new = transition(state.copy(), event)
    if args.action in ("submit", "approve", "promote"):
        sources, manifest = index.verified(roots, {})
        domains.verify_candidate(domain, snapshot, domains.candidate(domain, sources, manifest))
        if args.action != "submit":
            check(evidence(snapshot, roots) == state["proof"], "提案证据发生变化")
    folder.mkdir(parents=True, exist_ok=True)
    lock = folder / "writing.lock"
    with lock.open("x"):
        pass
    try:
        check(ledger(domain, version)[1] == state, "审核状态已变化")
        path = folder / f"{len(events)+1:06d}-{new['last']}.json"
        with path.open("xb") as stream:
            stream.write(packed(event))
        try:
            index.rebuild(roots, expected=histories)
        except Exception:
            if path.read_bytes() == packed(event):
                path.unlink()
            raise
    finally:
        lock.unlink()
    return dict(domain=domain, version=version, status=new["status"], event=path.relative_to(HOME).as_posix())

"""Explicit GIF source refresh. Keep observations separate from the registration snapshot."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit

GROUPS = {"engines": "ENG", "standards": "STD", "papers": "PAP", "books": "BOOK",
          "hardware": "HW", "case-studies": "CASE"}


def select(records, only):
    if only is None:
        return records
    selected = {}
    for token in only.split(","):
        key = token.strip()
        prefix = GROUPS.get(key.lower())
        matches = {k: r for k, r in records.items() if
                   (k.startswith(f"SRC-{prefix}-") if prefix else k == key.upper())}
        if not matches:
            raise ValueError(f"未登记的 GIF 分组或来源 ID {key!r}")
        selected.update(matches)
    return selected


def github_head(verifier, repo, log, record):
    """Recover public metadata when the Git transport failed but the repository page loaded."""
    log["method"].append("repository default branch metadata")
    url = f"https://github.com/{repo}"
    status, final, data = verifier.http_get(url, limit=1_000_000)
    if status != 200 or final.rstrip("/").lower() != url.lower():
        return
    html = data.decode("utf8", "replace")
    branch = re.search(r'"defaultBranch":"([^"]+)"', html)
    ref = re.search(r'"refInfo":(\{[^{}]+\})', html)
    if not branch or not ref:
        return
    try:
        info = json.loads(ref.group(1))
    except ValueError:
        return
    revision = info.get("currentOid", "")
    if (info.get("refType") != "branch" or info.get("name") != branch.group(1)
            or not isinstance(revision, str) or not re.fullmatch("[0-9a-f]{40}", revision)):
        return
    record.update(revision=revision, default_branch=info["name"], license_name="unknown", license_status="unknown")
    log["archived"] = "This repository has been archived" in html or "has been archived by the owner" in html
    log["method"].append("raw license at revision")
    for filename in ("LICENSE", "LICENSE.md", "LICENSE.txt", "COPYING"):
        url = f"https://raw.githubusercontent.com/{repo}/{revision}/{filename}"
        status, _, data = verifier.http_get(url)
        if not status or status >= 500:
            status, _, data = verifier.http_get(url)
        log["license_http_status"] = status
        if status == 200 and data:
            name, family = verifier.classify_license(data.decode("utf8", "replace")[:6000])
            if name:
                record.update(license_name=name, license_status=family)
                log["license_file"] = filename
                log["license_sample_sha256"] = hashlib.sha256(data).hexdigest()
                break
        elif status != 404:
            break


def observe(verifier, pair):
    old, entry = pair
    repo = old["type"] in ("engine", "standard")
    result = verifier.verify_repo(entry) if repo else verifier.verify_url(entry, allow_403=False)
    log, record = result["log"], result["record"]
    http = log.get("http_status", log.get("repo_http_status", 0))
    if "git_error" in log:
        log["method"] = ["git ls-remote failed", "repository HTTP status"]
        if entry.get("repo") and http == 200 and entry.get("access") != "requires_account":
            github_head(verifier, entry["repo"], log, record)
    rev = record["revision"]
    if entry.get("access") == "requires_account" or http in (401, 403, 451):
        status = "restricted"
    elif http == 429:
        status = "rate_limited"
    elif repo and rev and record["license_status"] == "unknown":
        status = "revision_only"
    elif (repo and rev) or (not repo and 200 <= http < 300):
        status = "verified"
    else:
        status = "unavailable"
    item = dict(id=old["id"], url=old["url"], method=log["method"], http_status=http,
                result=status, previous=old["verification"], checked_at=datetime.now(timezone.utc).isoformat())
    if repo:
        item.update(revision=rev, previous_revision=old["revision"],
                    license_http_status=log.get("license_http_status"),
                    license_sample_sha256=log.get("license_sample_sha256"),
                    revision_changed=rev != old["revision"] if rev else None,
                    default_branch=record["default_branch"], archived=log.get("archived") if http == 200 else None,
                    license_file=log.get("license_file"), license_name=record["license_name"],
                    license_status=record["license_status"], previous_license_status=old["license_status"])
    return item


def classify(text, original):
    # GIF matches "mit" in "submitted" and "dual" in "individual".
    name, family = original(text)
    if (name == "MIT OR Apache-2.0" and not re.search(r"\bMIT\b", text, re.I)
            and re.match(r"\s*Apache License\s+Version 2\.0\b", text, re.I)):
        name = "Apache-2.0"
    return name, family


def worker():
    # Load only the staged verifier and catalog. Never call its registry-writing main().
    sys.path.insert(0, os.getcwd())
    import verify_sources as verifier
    original = verifier.classify_license
    verifier.classify_license = lambda text: classify(text, original)
    records = json.load(sys.stdin)
    catalog = {}
    for name, prefix in GROUPS.items():
        entries = getattr(verifier.cat, name.upper().replace("-", "_"))
        for i, entry in enumerate(entries, 1):
            catalog[f"SRC-{prefix}-{i:03d}"] = entry
    pairs = []
    for key, old in records.items():
        entry = catalog[key]
        url = entry.get("url") or (f"https://github.com/{entry['repo']}" if entry.get("repo") else entry["git_url"])
        target = entry.get("git_url") or (f"https://github.com/{entry['repo']}" if entry.get("repo") else url)
        parsed = urlsplit(url)
        if (old["url"] != url or target != url or parsed.scheme != "https" or not parsed.hostname
                or parsed.username is not None or (old["source_access"] == "requires_account"
                                                   and entry.get("access") != "requires_account")):
            raise ValueError(f"来源目录与登记不一致 {key}")
        pairs.append((old, entry))
    with ThreadPoolExecutor(max_workers=4) as pool:
        print(json.dumps(list(pool.map(lambda p: observe(verifier, p), pairs))))


def verify(root, only):
    from migration.sources import HOME, check, digest, packed
    from . import index, workspace

    # Release SQLite before waiting for public sites so Windows can replace the index.
    with closing(index.snapshot()) as db:
        manifest = index.meta(db, "manifest")
        records = {key: json.loads(raw) for key, raw in db.execute(
            "SELECT id,data FROM docs WHERE source='gif' AND json_extract(row,'$.kind')='source' ORDER BY id")}
    selected = select(records, only)
    check(selected, "缺少 GIF 来源登记")
    for name in ("sources/registry.json", "sources/verification-log.json"):
        check(digest(workspace.read(root, name)) == manifest["inputs"]["gif"][name],
              f"来源已变化，请重新建库 {name}")
    with tempfile.TemporaryDirectory() as tmp:
        inputs = {}
        for name in workspace.ONLINE:
            data = workspace.read(root, name)
            inputs[name] = digest(data)
            (Path(tmp) / Path(name).name).write_bytes(data)
        env = {k: v for k, v in os.environ.items() if k.upper() in
               ("PATH", "SYSTEMROOT", "TEMP", "TMP", "WINDIR", "PATHEXT", "COMSPEC")}
        env.update(HOME=tmp, USERPROFILE=tmp, CURL_HOME=tmp, GIT_CONFIG_NOSYSTEM="1",
                   GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0", GIT_ALLOW_PROTOCOL="https")
        proc = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(Path(__file__).resolve())],
                              cwd=tmp, env=env, input=packed(selected), capture_output=True,
                              timeout=360 * ((len(selected) + 3) // 4))
        check(proc.returncode == 0, proc.stderr.decode("utf8", "replace")[-500:])
        items = json.loads(proc.stdout)
    check([r["id"] for r in items] == sorted(selected), "在线验证结果与选定范围不一致")
    totals = Counter(r["result"] for r in items)
    report = dict(version=manifest["version"], checked_at=datetime.now(timezone.utc).isoformat(),
                  inputs=inputs, entries=len(items), by_result=dict(totals), items=items,
                  failed=len(items) - totals["verified"], scope="仅复核 GIF 登记来源，不更新登记或授予许可")
    body = packed(report)
    path = HOME / "reports/source-checks" / (digest(body) + ".json")
    with index.replacement(path) as staged:
        staged.write_bytes(body)
    return dict(report, report=path.relative_to(HOME).as_posix())


if __name__ == "__main__":
    worker()

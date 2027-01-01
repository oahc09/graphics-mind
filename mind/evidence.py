"""Immutable evidence batches. Archiving a failed run preserves its status."""
from collections import defaultdict
from contextlib import contextmanager
from functools import lru_cache
import json
from pathlib import Path, PurePosixPath
import re
import tempfile

from migration import objects
from migration.sources import HOME, check, digest, packed

LOCAL = HOME / ".local/runs"
LEGACY = HOME / "evidence/runs"
BATCHES = HOME / "evidence/records"
KINDS = ("lab", "benchmark", "research", "extension", "gpu")


def valid_run(run):
    check(isinstance(run, str) and re.fullmatch("[0-9a-f]{32}", run), "运行 ID 无效")


def local_file(root, run, name):
    valid_run(run)
    folder = (root / run).resolve()
    path = (folder / name).resolve()
    check(folder.is_relative_to(root.resolve()) and path.is_relative_to(folder), "运行路径越界")
    return path


def validate(record):
    valid_run(record["run_id"])
    check(record["kind"] in KINDS and record["status"] in ("passed", "measured", "failed"), "不可归档的运行")
    seen = set()
    for item in record["artifacts"]:
        name = item["path"]
        path = PurePosixPath(name)
        check(name not in seen and path.suffix in (".png", ".json") and not path.is_absolute()
              and "\\" not in name and ":" not in name and ".." not in path.parts
              and name == path.as_posix() and re.fullmatch("[0-9a-f]{64}", item["sha256"]),
              f"无效产物 {name}")
        seen.add(name)


@lru_cache(maxsize=1)
def archive():
    records = {}
    pool = objects.read(HOME / "knowledge/datasets/images.zip")
    for batch in sorted(BATCHES.glob("*")):
        if not batch.is_dir() or batch.name.startswith("."):
            continue
        check(not batch.is_symlink() and batch.resolve().is_relative_to(BATCHES.resolve()), "凭据路径越界")
        files = list(batch.iterdir())
        check(all(p.is_file() and not p.is_symlink() and (p.name == "images.zip" or p.suffix == ".jsonl")
                  for p in files), "凭据批次文件异常")
        check(batch.name == digest(packed({p.name: digest(p.read_bytes()) for p in files})),
              f"凭据批次摘要异常 {batch.name}")
        binary = batch / "images.zip"
        if binary.exists():
            pool.update(objects.read(binary))
        for file in sorted(batch.glob("*.jsonl")):
            check(not file.is_symlink() and file.stem in (*KINDS, "artifacts"), "未知凭据文件")
            for line in file.read_bytes().splitlines():
                entry = json.loads(line)
                check(packed(entry) == line, f"凭据编码异常 {file.name}")
                if file.stem == "artifacts":
                    raw = entry["text"].encode()
                    check(digest(raw) == entry["sha256"], "附属数据校验失败")
                    pool[entry["sha256"]] = raw
                else:
                    validate(entry)
                    key = entry["run_id"]
                    check(entry["kind"] == file.stem and key not in records, f"重复或错放的运行 {key}")
                    records[key] = line
    return records, pool


def archived_digest(run):
    raw = archive()[0].get(run)
    check(raw is not None, f"验收引用未归档 {run}")
    return digest(raw)


def record_bytes(run):
    valid_run(run)
    records, _ = archive()
    if run in records:
        return records[run]
    for root in (LOCAL, LEGACY):
        path = local_file(root, run, "record.json")
        if path.is_file():
            return path.read_bytes()
    raise ValueError(f"未找到运行记录 {run}")


def artifact(record, name):
    run = record["run_id"]
    item = next((a for a in record["artifacts"] if a["path"] == name), None)
    check(item, f"运行未登记产物 {name}")
    records, pool = archive()
    if run in records:
        data = pool.get(item["sha256"])
    else:
        root = LOCAL if local_file(LOCAL, run, "record.json").is_file() else LEGACY
        data = local_file(root, run, name).read_bytes()
    check(data is not None and digest(data) == item["sha256"], f"运行产物校验失败 {name}")
    return data


def web_assets():
    assets = json.loads((HOME / "web/assets.json").read_bytes())
    pool = archive()[1]
    check(set(assets) == {"hard.png", "pcf.png", "pcss.png", "studio.webp", "topics.webp"}
          and all(k in pool for k in assets.values()), "网页资源映射异常")
    proof = json.loads((HOME / "evidence/acceptance/m37.json").read_bytes())["pngSha256"]
    check(proof == {k[:-4]: v for k, v in assets.items() if k.endswith(".png")}, "阴影图与测量凭据不符")
    return {"/" + name: pool[key] for name, key in assets.items()}


def verify():
    records, pool = archive()
    for raw in records.values():
        row = json.loads(raw)
        for item in row["artifacts"]:
            artifact(row, item["path"])
    return dict(archived_runs=len(records), objects=len(pool))


@contextmanager
def publishing(ids=(), assets=None):
    """Only undo the batch created by this writer, never a shared existing batch."""
    with tempfile.TemporaryDirectory(dir=HOME / ".local", prefix="intake-") as tmp:
        result = publish(ids, assets)
        try:
            yield
        except BaseException:
            if result.get("batch"):
                (BATCHES / result["batch"]).rename(Path(tmp) / "uncommitted")
                archive.cache_clear()
            raise


def publish(ids, assets=None):
    """Publish one complete directory by rename. Do not rewrite earlier batches."""
    records, pool = archive()
    lines, binary, texts = defaultdict(list), {}, {}
    for key, data in (assets or {}).items():
        if key not in pool:
            binary[key] = data
    for run in sorted(set(ids)):
        raw = record_bytes(run)
        record = json.loads(raw)
        validate(record)
        check(record["run_id"] == run and packed(record) == raw, f"运行记录格式异常 {run}")
        for item in record["artifacts"]:
            data = artifact(record, item["path"])
            key = item["sha256"]
            if key in pool:
                continue
            if item["path"].endswith(".json"):
                texts[key] = packed(dict(sha256=key, text=data.decode()))
            else:
                binary[key] = data
        if run not in records:
            lines[record["kind"]].append(raw)
    count = sum(map(len, lines.values()))
    if not count and not binary:
        return dict(added=0)
    if texts:
        lines["artifacts"] = [texts[k] for k in sorted(texts)]
    BATCHES.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BATCHES, prefix=".writing-") as tmp:
        folder = Path(tmp) / "batch"
        folder.mkdir()
        for name, rows in lines.items():
            (folder / (name + ".jsonl")).write_bytes(b"\n".join(rows) + b"\n")
        if binary:
            objects.write(folder / "images.zip", binary)
            check(objects.read(folder / "images.zip") == binary, "资源回读失败")
        stamp = digest(packed({p.name: digest(p.read_bytes()) for p in folder.iterdir()}))
        folder.rename(BATCHES / stamp)
    archive.cache_clear()
    return dict(added=count, batch=stamp)

"""Graphics Mind datasets. Provenance paths are logical keys, never extraction targets."""
from . import objects
from collections import defaultdict
from functools import lru_cache
import json
import hashlib
from pathlib import Path, PurePosixPath
import re

from .native import normalize, project

ROOT = Path(__file__).resolve().parents[1] / "knowledge/datasets"


def category(path):
    folder = path.parts[0]
    if path.suffix == ".png":
        return "images"
    if folder == "knowledge":
        return "concepts"
    if folder in ("graph", "courses", "decision", "registry"):
        return folder
    if folder in ("laboratory", "benchmark", "reports"):
        return "experiments"
    if path.suffix == ".json":
        return "references"
    return "implementations"


def encode(source, path, raw):
    row = dict(source=source, path=path)
    if path.endswith(".png"):
        return dict(row, encoding="sha256", data=hashlib.sha256(raw).hexdigest())
    text = raw.decode("utf8")
    if path.endswith(".json"):
        data = json.loads(text)
        for indent in (1, 2):
            candidate = dict(row, encoding="json", indent=indent, crlf="\r\n" in text,
                             newline=text.endswith("\n"), data=data)
            if decode(candidate) == raw:
                return candidate
    return dict(row, encoding="text", data=text)


def decode(row, pool=None):
    data = row["data"]
    if row["encoding"] == "sha256":
        if not row["path"].endswith(".png") or not pool or data not in pool:
            raise ValueError(f"缺少图片对象 {data}")
        return pool[data]
    if row["encoding"] == "json" and row["indent"] in (1, 2):
        text = json.dumps(data, ensure_ascii=False, indent=row["indent"], allow_nan=False)
        if row["newline"]:
            text += "\n"
        return (text.replace("\n", "\r\n") if row["crlf"] else text).encode()
    if row["encoding"] == "text":
        return data.encode()
    raise ValueError("未知数据编码")


def export(files, target):
    groups = defaultdict(list)
    pool = {}
    for name, raw in sorted(files.items()):
        source, path = name.split("/", 3)[2:]
        row = encode(source, path, raw)
        if row["encoding"] == "sha256":
            pool[row["data"]] = raw
        if decode(row, pool) != raw:
            raise ValueError(f"不能无损转换 {name}")
        normalize(category(PurePosixPath(path)), row, groups)
    target.mkdir(parents=True, exist_ok=False)
    objects.write(target / "images.zip", pool)
    for group, rows in groups.items():
        with (target / (group + ".jsonl")).open("x", encoding="utf8", newline="\n") as stream:
            for row in rows:
                stream.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("重复字段")
    return obj


GROUPS = frozenset("annotations concepts course-layouts courses decision experiments graph images "
                   "implementations lessons references registry relations".split())


def paths(root):
    files = sorted(root.glob("*.jsonl"))
    if root.is_symlink() or any(p.is_symlink() or not p.resolve().is_relative_to(root.resolve()) for p in files):
        raise ValueError("数据目录不允许外部链接")
    actual = {file.stem for file in files}
    if actual != GROUPS:
        raise ValueError(f"数据分组缺失或未知 {sorted(GROUPS ^ actual)}")
    return files


def records(root):
    groups = {}
    for file in paths(root):
        groups[file.stem] = []
        with file.open("rb") as stream:
            for number, line in enumerate(stream, 1):
                try:
                    row = json.loads(line, object_pairs_hook=unique)
                    if not isinstance(row, dict):
                        raise ValueError("必须是对象")
                    groups[file.stem].append(row)
                except (ValueError, TypeError, KeyError, AttributeError) as exc:
                    raise ValueError(f"{file.name}:{number} {exc}") from exc
    return groups


def compile_files(groups, root=ROOT):
    pool = objects.read(root / "images.zip")
    ids = {r["id"].casefold() for r in groups["concepts"]}
    if len(ids) != len(groups["concepts"]):
        raise ValueError("知识 ID 重复")
    files = {}
    for group, row in project(groups.copy()):
        name = row["path"]
        path = PurePosixPath(name)
        key = Dataset(row["source"]) / path
        if (row["source"] not in ("gif", "gkd") or not path.parts or path.is_absolute()
                or name != path.as_posix() or ".." in path.parts or "\\" in name or ":" in name
                or key in files or category(path) != group):
            raise ValueError(f"重复、越界或分组错误 {name}")
        files[key] = decode(row, pool)
    return files


def fingerprint():
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in [*paths(ROOT), ROOT / "images.zip"]}


def unchanged():
    if snapshot()[0] != fingerprint():
        raise ValueError("建库期间数据集已变化，请重试")


@lru_cache(maxsize=1)
def snapshot():
    if not ROOT.is_dir():
        return {}, {}, {}
    try:
        before = fingerprint()
        groups = records(ROOT)
        files = compile_files(groups)
        if before != fingerprint():
            raise ValueError("读取期间数据集已变化")
        return before, groups, files
    except (KeyError, TypeError, AttributeError, IndexError) as exc:
        raise ValueError(f"数据集缺失或格式错误 {exc}") from exc


def load():
    return snapshot()[2]


class Dataset(PurePosixPath):
    """Read-only view for legacy validators, labs and evidence hash checks."""

    def resolve(self):
        if ".." in self.parts or self.is_absolute():
            raise ValueError("引用越界")
        return self

    def read_bytes(self):
        try:
            return load()[self]
        except KeyError:
            raise FileNotFoundError(str(self)) from None

    def is_file(self):
        return self in load()

    def is_dir(self):
        return any(p != self and p.is_relative_to(self) for p in load())

    def glob(self, pattern):
        expr = re.escape(pattern).replace(r"\*\*/", "(?:[^/]+/)*").replace(r"\*", "[^/]*")
        match = re.compile(re.escape(str(self)) + "/" + expr).fullmatch
        return (p for p in load() if match(str(p)))
